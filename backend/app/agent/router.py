from __future__ import annotations

from typing import Any
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from app.agent.state import AgentState
from app.core.llm_gateway import get_model_gateway
from app.core.tracing import get_current_trace, trace_span
from app.prompts import ROUTER_SYSTEM_PROMPT
from app.schemas.chat import RouterOutput
from app.security.risk_detector import detect_pre_route_risk


async def intent_router_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """STEP 02: Structured intent recognition, coreference rewrite, and pre-tool sensitive risk triage."""
    emit = config.get("configurable", {}).get("emit")
    user_msg = state["user_message"]

    # 1. Fast deterministic high-risk & prompt-injection guard
    hit_risk, risk_reason = detect_pre_route_risk(user_msg)
    if hit_risk:
        async with trace_span("02.router.risk_intercept", model_used="security_rule_engine") as sp:
            sp.status = "warn"
            sp.detail = {"sensitive_risk": True, "reason": risk_reason}
            trace_ctx = get_current_trace()
            if trace_ctx:
                trace_ctx.intent = "sensitive_handoff"
                trace_ctx.route_track = "sensitive_handoff"

        step_item = {"step": "router", "summary": f"识别高风险诉求，触发前置转人工：{risk_reason}"}
        if emit:
            await emit("thought_step", step_item)
        return {
            "intent": "complaint_ticket",
            "rewritten_query": user_msg,
            "need_tools": False,
            "sensitive_risk": True,
            "risk_reason": risk_reason,
            "thought_steps": [*(state.get("thought_steps") or []), step_item],
        }

    # 2. Fast-tier LLM structured routing with sliding-window context
    history_lines = "\n".join(
        f"{item['role']}: {item['content'][:160]}"
        for item in (state.get("history_preview") or [])[-6:]
    )
    gw = get_model_gateway()
    async with trace_span("02.router.structured_intent") as sp:
        routed, meta = await gw.ainvoke_structured(
            [
                SystemMessage(content=ROUTER_SYSTEM_PROMPT),
                HumanMessage(
                    content=(
                        f"【近期对话上下文】:\n{history_lines or '（首轮提问）'}\n\n"
                        f"【用户最新消息】:\n{user_msg}"
                    )
                ),
            ],
            RouterOutput,
            tier="fast",
        )
        sp.model_used = meta.model_used
        sp.fallback_from = meta.fallback_from
        sp.tokens = meta.prompt_tokens + meta.completion_tokens

        # Safeguard heuristic: if user explicitly mentions order ID / refund action / my order, ensure tool track
        force_tool_keywords = ("我的订单", "查订单", "查一下订单", "ORD-", "TK-", "帮我退", "申请退款", "投诉", "建工单")
        need_tools = routed.need_tools or any(k in user_msg for k in force_tool_keywords)
        if need_tools and routed.intent == "knowledge_qa":
            routed.intent = "after_sales_refund" if ("退" in user_msg or "工单" in user_msg) else "order_inquiry"

        sp.detail = {
            "intent": routed.intent,
            "need_tools": need_tools,
            "sensitive_risk": routed.sensitive_risk,
            "rewritten_query": routed.rewritten_query or user_msg,
            "fallback_reason": meta.fallback_reason,
        }

        trace_ctx = get_current_trace()
        if trace_ctx:
            trace_ctx.intent = routed.intent
            trace_ctx.route_track = (
                "sensitive_handoff"
                if routed.sensitive_risk
                else ("react_tool" if need_tools else "fast_rag")
            )

    track_label = "人工接管通道" if routed.sensitive_risk else ("ReAct 工具通道" if need_tools else "混合 RAG 快车道")
    step_item = {
        "step": "router",
        "summary": f"意图识别：{routed.intent} → {track_label}",
        "model": meta.model_used,
    }
    if emit:
        await emit("thought_step", step_item)

    return {
        "intent": routed.intent,
        "rewritten_query": routed.rewritten_query or user_msg,
        "need_tools": need_tools,
        "sensitive_risk": routed.sensitive_risk,
        "risk_reason": routed.risk_reason,
        "model_used": meta.model_used,
        "thought_steps": [*(state.get("thought_steps") or []), step_item],
    }

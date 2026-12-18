from __future__ import annotations

from typing import Any
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from app.agent.state import AgentState
from app.core.llm_gateway import get_model_gateway
from app.core.tracing import get_current_trace, trace_span
from app.rag.reranker import run_hybrid_rag_pipeline
from app.security.pii_masker import mask_pii
from app.services.session import mark_session_handoff


async def fast_rag_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """STEP 04A: Fast Hybrid RAG track for knowledge/policy questions without tool overhead."""
    cfg = config.get("configurable", {})
    db = cfg["db"]
    emit = cfg.get("emit")
    intent = state.get("intent", "knowledge_qa")
    gw = get_model_gateway()
    thought_steps = list(state.get("thought_steps") or [])

    if intent == "general_chat":
        async with trace_span("07.response.general_chat") as sp:
            msg, meta = await gw.ainvoke_messages(
                [
                    SystemMessage(content=state.get("system_prompt", "")),
                    HumanMessage(content=state["user_message"]),
                ],
                tier="fast",
            )
            sp.model_used = meta.model_used
            sp.fallback_from = meta.fallback_from
            sp.tokens = meta.prompt_tokens + meta.completion_tokens
        return {
            "final_answer": mask_pii(str(msg.content).strip()),
            "model_used": meta.model_used,
            "rag_chunks": [],
            "rag_cutoff": False,
        }

    threshold = float(state.get("rag_threshold", 0.45))
    rag_res = await run_hybrid_rag_pipeline(
        db,
        state.get("rewritten_query") or state["user_message"],
        threshold=threshold,
        top_k=3,
        rewrite=True,
    )

    if not rag_res.passed_threshold:
        # Score below threshold -> DO NOT upload low-relevance chunks to LLM (zero-hallucination cutoff!)
        trace_ctx = get_current_trace()
        if trace_ctx:
            trace_ctx.route_track = "threshold_cutoff"

        step_item = {
            "step": "rag_cutoff",
            "summary": f"检索最高分 {rag_res.top_score:.2f} 低于阈值 {threshold:.2f}，已自动截断不上传模型（防幻觉）",
        }
        thought_steps.append(step_item)
        if emit:
            await emit("thought_step", step_item)

        refusal = (
            f"抱歉，我在当前企业知识库中暂未检索到与您问题直接对应的明确条款"
            f"（检索相关度 `{rag_res.top_score:.2f}` 低于安全阈值 `{threshold:.2f}`，为避免误导已拦截生成）。\n\n"
            "您可以换个具体产品/规则关键词重试，或直接告知我**“帮我创建人工咨询工单”**由专员为您解答。"
        )
        return {
            "final_answer": refusal,
            "rag_chunks": [],
            "rag_top_score": rag_res.top_score,
            "rag_cutoff": True,
            "model_used": "ThresholdGate (防幻觉截断)",
            "thought_steps": thought_steps,
        }

    step_item = {
        "step": "rag_hit",
        "summary": f"混合检索命中 {len(rag_res.chunks)} 篇片段（最高分 {rag_res.top_score:.2f} ≥ 阈值 {threshold:.2f}）",
    }
    thought_steps.append(step_item)
    if emit:
        await emit("thought_step", step_item)

    evidence_text = "\n\n---\n\n".join(
        f"[来源: {c['filename']} #分块{c['chunk_index']} | 综合分 {c['final_score']}]\n{c['content']}"
        for c in rag_res.chunks
    )
    memories = state.get("long_term_memories") or []
    mem_str = (
        "\n【客户长期记忆画像】:\n" + "\n".join(f"- {m['fact_text']}" for m in memories)
        if memories
        else ""
    )

    prompt_msgs: list[BaseMessage] = [
        SystemMessage(content=f"{state.get('system_prompt', '')}{mem_str}"),
    ]
    for item in (state.get("history_preview") or [])[-4:]:
        if item["role"] == "human":
            prompt_msgs.append(HumanMessage(content=item["content"]))
        elif item["role"] == "ai":
            prompt_msgs.append(AIMessage(content=item["content"]))

    prompt_msgs.append(
        HumanMessage(
            content=f"【检索到的权威参考依据】:\n{evidence_text}\n\n【客户提问】:\n{state['user_message']}"
        )
    )

    async with trace_span("07.response.rag_generate") as sp:
        ans_msg, meta = await gw.ainvoke_messages(prompt_msgs, tier="primary")
        sp.model_used = meta.model_used
        sp.fallback_from = meta.fallback_from
        sp.tokens = meta.prompt_tokens + meta.completion_tokens

    return {
        "final_answer": mask_pii(str(ans_msg.content).strip()),
        "rag_chunks": rag_res.chunks,
        "rag_top_score": rag_res.top_score,
        "rag_cutoff": False,
        "model_used": meta.model_used,
        "thought_steps": thought_steps,
    }


async def sensitive_handoff_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Immediate human takeover branch for sensitive / security-critical inquiries."""
    db = config["configurable"]["db"]
    reason = state.get("risk_reason") or "识别到高危敏感诉求，需人工安全专员介入"

    async with trace_span("07.response.sensitive_handoff", model_used="human_handoff_router") as sp:
        sp.status = "warn"
        sp.detail = {"handoff_reason": reason}
        await mark_session_handoff(db, state["session_id"], reason=reason, mode="human_takeover")
        trace_ctx = get_current_trace()
        if trace_ctx:
            trace_ctx.status = "handoff"

    reply = (
        "非常重视您反映的紧急情况！为保障您的账户与资金安全，系统已第一时间将当前对话**升级至人工安全坐席队列**，"
        "专员正在后台接入您的会话，请稍候（您可在下方切至【后台】视图直接扮演坐席接管回复）。"
    )
    card = {
        "card_type": "human_handoff",
        "reason": reason,
        "status": "human_takeover",
        "status_label": "已转接后台人工安全坐席",
    }
    return {
        "final_answer": reply,
        "structured_card": card,
        "model_used": "SecurityHandoffGuard",
    }


async def finalize_react_response_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """STEP 07: Package validated ReAct response & mark trace status."""
    trace_ctx = get_current_trace()
    if trace_ctx and state.get("hitl_suspended"):
        trace_ctx.status = "hitl_suspended"
    return {
        "final_answer": mask_pii(state.get("draft_answer") or "已为您处理完成。"),
    }

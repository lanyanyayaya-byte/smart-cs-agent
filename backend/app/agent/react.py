from __future__ import annotations

import json
from typing import Any
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig

from app.agent.state import AgentState
from app.core.llm_gateway import get_model_gateway
from app.core.tracing import trace_span
from app.tools.executor import execute_tool_safely
from app.tools.registry import ToolExecutionContext, tool_registry


async def react_loop_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """STEP 04B & STEP 05: Multi-step ReAct reasoning loop invoking tools via unified executor."""
    cfg = config.get("configurable", {})
    db = cfg["db"]
    emit = cfg.get("emit")

    tool_names = state.get("loaded_tool_names") or []
    tools_objs = [t for name in tool_names if (t := tool_registry.get(name)) is not None]
    openai_tools = [t.to_openai_tool() for t in tools_objs]

    memories = state.get("long_term_memories") or []
    mem_block = (
        "\n【客户长期记忆画像】:\n" + "\n".join(f"- {m['fact_text']}" for m in memories)
        if memories
        else ""
    )
    retry_note = (
        f"\n【上一轮结果自检未通过，请按此修正】：{state['eval_feedback']}"
        if state.get("eval_feedback")
        else ""
    )

    messages: list[BaseMessage] = [
        SystemMessage(content=f"{state.get('system_prompt', '')}{mem_block}{retry_note}"),
    ]
    for item in (state.get("history_preview") or [])[-6:]:
        if item["role"] == "human":
            messages.append(HumanMessage(content=item["content"]))
        elif item["role"] == "ai":
            messages.append(AIMessage(content=item["content"]))

    messages.append(
        HumanMessage(
            content=f"用户当前诉求：{state['user_message']}\n（补充指代解析：{state.get('rewritten_query', '')}）"
        )
    )

    exec_ctx = ToolExecutionContext(
        db=db,
        user_id=state["user_id"],
        session_id=state["session_id"],
        rag_threshold=float(state.get("rag_threshold", 0.45)),
    )

    gw = get_model_gateway()
    tool_logs: list[dict[str, Any]] = list(state.get("tool_logs") or [])
    rag_chunks: list[dict[str, Any]] = list(state.get("rag_chunks") or [])
    structured_card: dict[str, Any] | None = state.get("structured_card")
    hitl_suspended = bool(state.get("hitl_suspended", False))
    approval_id = state.get("approval_id")
    thought_steps = list(state.get("thought_steps") or [])
    last_model_used = state.get("model_used", "deepseek-flash")
    draft_answer = ""

    max_hops = 4
    for hop in range(max_hops):
        async with trace_span(f"04B.react.step_{hop + 1}") as sp:
            ai_msg, meta = await gw.ainvoke_messages(
                messages,
                tier="primary",
                tools=openai_tools if openai_tools else None,
            )
            last_model_used = meta.model_used
            sp.model_used = meta.model_used
            sp.fallback_from = meta.fallback_from
            sp.tokens = meta.prompt_tokens + meta.completion_tokens

            tool_calls = getattr(ai_msg, "tool_calls", None) or []
            sp.detail = {
                "hop": hop + 1,
                "tool_calls": [tc.get("name") for tc in tool_calls],
                "fallback_reason": meta.fallback_reason,
            }

        messages.append(ai_msg)

        if not tool_calls:
            draft_answer = str(ai_msg.content).strip()
            break

        for tc in tool_calls:
            t_name = tc["name"]
            t_args = tc.get("args") or {}
            t_id = tc.get("id") or f"call_{hop}"

            result = await execute_tool_safely(exec_ctx, t_name, t_args)
            tool_logs.append({"tool": t_name, "args": t_args, "result_ok": result.get("ok", False)})

            if result.get("rag_chunks"):
                rag_chunks = result["rag_chunks"]
            if result.get("card"):
                structured_card = result["card"]
            if result.get("hitl_suspended"):
                hitl_suspended = True
                approval_id = result.get("approval_id")

            summary_txt = f"调用工具 {t_name}"
            if t_name == "query_my_orders" and result.get("ok"):
                cnt = len(result.get("orders", []))
                summary_txt = f"核验客户名下订单（命中 {cnt} 笔）"
            elif t_name == "search_knowledge_base":
                sc = result.get("top_score", 0.0)
                summary_txt = f"混合检索规则条款（得分 {sc:.2f}）"
            elif t_name == "create_service_ticket" and result.get("ok"):
                tk_id = result["ticket"]["id"]
                summary_txt = (
                    f"创建工单 {tk_id}（已挂起提交后台人工检验）"
                    if result.get("hitl_suspended")
                    else f"创建工单 {tk_id}"
                )

            step_evt = {"step": f"tool:{t_name}", "summary": summary_txt, "model": last_model_used}
            thought_steps.append(step_evt)
            if emit:
                await emit("thought_step", step_evt)

            # Strip bulky rag_chunks array before returning tool output to LLM context
            llm_payload = {k: v for k, v in result.items() if k != "rag_chunks"}
            messages.append(
                ToolMessage(
                    content=json.dumps(llm_payload, ensure_ascii=False),
                    tool_call_id=t_id,
                )
            )

    if not draft_answer:
        # Final synthesis call without tools if max_hops reached
        ai_msg, meta = await gw.ainvoke_messages(messages, tier="primary")
        last_model_used = meta.model_used
        draft_answer = str(ai_msg.content).strip()

    return {
        "draft_answer": draft_answer,
        "tool_logs": tool_logs,
        "rag_chunks": rag_chunks,
        "structured_card": structured_card,
        "hitl_suspended": hitl_suspended,
        "approval_id": approval_id,
        "model_used": last_model_used,
        "thought_steps": thought_steps,
    }

from __future__ import annotations

from typing import Any
from langchain_core.runnables import RunnableConfig

from app.agent.state import AgentState
from app.core.tracing import get_current_trace, trace_span
from app.memory.long_term import load_user_long_term_memories
from app.memory.short_term import load_short_term_window
from app.services.knowledge import get_intent_prompts, get_rag_threshold
from app.tools import executor as _ensure_tools  # noqa: F401
from app.tools.registry import tool_registry


async def pre_context_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """STEP 01: Build lightweight pre-intent context (sliding window + compressed summary + trusted user_id)."""
    cfg = config.get("configurable", {})
    db = cfg["db"]
    emit = cfg.get("emit")

    async with trace_span("01.context.pre_stage", model_used="short_term_window") as sp:
        lc_msgs, summary_text, saved_tokens = await load_short_term_window(db, state["session_id"])
        history_preview = [
            {"role": m.type, "content": str(m.content)}
            for m in lc_msgs
        ]
        sp.detail = {
            "window_messages": len(history_preview),
            "has_compressed_summary": bool(summary_text),
            "saved_tokens_est": saved_tokens,
            "trusted_user_id": state["user_id"],
        }
        trace_ctx = get_current_trace()
        if trace_ctx:
            trace_ctx.saved_tokens_est += saved_tokens

    step_item = {
        "step": "pre_context",
        "summary": f"加载近期 {len(history_preview)} 条滑动窗口上下文" + ("（含历史压缩摘要）" if summary_text else ""),
    }
    if emit:
        await emit("thought_step", step_item)

    return {
        "history_preview": history_preview,
        "summary_text": summary_text,
        "saved_tokens_est": saved_tokens,
        "thought_steps": [*(state.get("thought_steps") or []), step_item],
    }


async def post_context_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """STEP 03: Intent-driven business context assembly (scoped System Prompt + Long-Term Memory + dynamic tools)."""
    cfg = config.get("configurable", {})
    db = cfg["db"]
    emit = cfg.get("emit")
    intent = state.get("intent", "knowledge_qa")

    async with trace_span("03.context.post_stage", model_used="intent_assembler") as sp:
        prompts_map = await get_intent_prompts(db)
        scoped_prompt = prompts_map.get(intent) or prompts_map["knowledge_qa"]
        memories = await load_user_long_term_memories(db, state["user_id"])
        rag_threshold = await get_rag_threshold(db)

        need_tools = bool(state.get("need_tools", False))
        selected_tools = tool_registry.get_tools_for_intent(intent) if need_tools else []
        tool_names = [t.name for t in selected_tools]

        all_tool_count = len(tool_registry.list_all())
        dynamic_saved = max(0, (all_tool_count - len(tool_names)) * 110) + 180
        trace_ctx = get_current_trace()
        if trace_ctx:
            trace_ctx.saved_tokens_est += dynamic_saved

        sp.detail = {
            "intent": intent,
            "loaded_memories_count": len(memories),
            "loaded_tools": tool_names,
            "rag_threshold": rag_threshold,
            "saved_tokens_est": dynamic_saved,
        }

    step_item = {
        "step": "post_context",
        "summary": (
            f"挂载 [{intent}] 专属指令 · 长期记忆 {len(memories)} 条"
            + (f" · 动态加载工具 {len(tool_names)} 个" if tool_names else " · 直连知识快车道")
        ),
    }
    if emit:
        await emit("thought_step", step_item)

    return {
        "system_prompt": scoped_prompt,
        "long_term_memories": memories,
        "loaded_tool_names": tool_names,
        "rag_threshold": rag_threshold,
        "thought_steps": [*(state.get("thought_steps") or []), step_item],
    }

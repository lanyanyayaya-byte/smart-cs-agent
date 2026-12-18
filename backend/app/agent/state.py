from __future__ import annotations

from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    """Serializable LangGraph state shared across all workflow nodes."""

    session_id: str
    user_id: str
    user_message: str

    # Stage 1 Pre-Context
    history_preview: list[dict[str, str]]
    summary_text: str
    saved_tokens_est: int

    # Step 2 Router Output
    intent: str
    rewritten_query: str
    need_tools: bool
    sensitive_risk: bool
    risk_reason: str

    # Stage 2 Post-Context
    system_prompt: str
    long_term_memories: list[dict[str, Any]]
    loaded_tool_names: list[str]
    rag_threshold: float

    # Execution artifacts (Fast RAG or ReAct)
    rag_chunks: list[dict[str, Any]]
    rag_top_score: float | None
    rag_cutoff: bool
    tool_logs: list[dict[str, Any]]
    structured_card: dict[str, Any] | None
    hitl_suspended: bool
    approval_id: str | None

    # Step 6 Evaluator Loop
    draft_answer: str
    eval_passed: bool
    eval_feedback: str
    eval_retries: int

    # Final Output
    final_answer: str
    model_used: str
    thought_steps: list[dict[str, Any]]

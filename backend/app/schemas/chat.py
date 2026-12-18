from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class ChatSendRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: str | None = None


class SessionCreateRequest(BaseModel):
    title: str = "新建客服咨询"


class AgentReplyRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=4000)


class RouterOutput(BaseModel):
    """LLM structured output for STEP 02 Intent Router."""

    intent: Literal[
        "knowledge_qa",
        "order_inquiry",
        "after_sales_refund",
        "complaint_ticket",
        "general_chat",
    ] = "knowledge_qa"
    rewritten_query: str = ""
    need_tools: bool = False
    sensitive_risk: bool = False
    risk_reason: str = ""


class EvaluatorOutput(BaseModel):
    """LLM structured output for STEP 06 Result Evaluator."""

    passed: bool = True
    missing_or_violation: str = ""
    suggested_fix: str = ""


class MemoryOperationItem(BaseModel):
    action: Literal["ADD", "UPDATE", "DELETE", "NOOP"] = "NOOP"
    memory_id: int | None = None
    category: str = "preference"
    fact_text: str = ""


class MemoryExtractOutput(BaseModel):
    operations: list[MemoryOperationItem] = Field(default_factory=list)


class MessageOut(BaseModel):
    id: int
    session_id: str
    role: str
    content: str
    thought_steps: list[dict[str, Any]] | None = None
    structured_card: dict[str, Any] | None = None
    model_used: str | None = None
    trace_id: str | None = None
    created_at: str


class SessionOut(BaseModel):
    id: str
    user_id: str
    title: str
    mode: str
    handoff_reason: str | None = None
    last_message_preview: str
    updated_at: str

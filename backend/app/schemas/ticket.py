from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class TicketCreateRequest(BaseModel):
    ticket_type: Literal["refund", "complaint", "consultation", "general"] = "general"
    priority: Literal["low", "medium", "high", "urgent"] = "medium"
    order_id: str | None = None
    session_id: str | None = None
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(..., min_length=1, max_length=3000)
    amount: float | None = None


class TicketStatusUpdateRequest(BaseModel):
    status: Literal["pending", "processing", "resolved", "rejected"]
    note: str = ""


class HitlDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str = ""


class TicketOut(BaseModel):
    id: str
    user_id: str
    session_id: str | None = None
    order_id: str | None = None
    ticket_type: str
    priority: str
    status: str
    title: str
    description: str
    amount: float | None = None
    created_at: str
    updated_at: str


class HitlApprovalOut(BaseModel):
    id: str
    ticket_id: str
    session_id: str | None = None
    user_id: str
    tool_name: str
    tool_payload: dict[str, Any]
    reason: str
    status: str
    reviewer_note: str | None = None
    created_at: str
    decided_at: str | None = None

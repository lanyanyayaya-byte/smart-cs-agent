from __future__ import annotations

from typing import Any
from pydantic import BaseModel


class SimulateFailureRequest(BaseModel):
    enabled: bool


class SpanOut(BaseModel):
    id: int
    step_order: int
    step_name: str
    model_used: str
    fallback_from: str | None = None
    status: str
    start_offset_ms: float
    duration_ms: float
    tokens: int
    detail_json: dict[str, Any]


class TraceDetailOut(BaseModel):
    trace_id: str
    session_id: str | None
    user_id: str
    user_query: str
    intent: str
    route_track: str
    has_fallback: bool
    rag_top_score: float | None
    rag_cutoff: bool
    total_duration_ms: float
    prompt_tokens: int
    completion_tokens: int
    saved_tokens_est: int
    status: str
    created_at: str
    spans: list[SpanOut]

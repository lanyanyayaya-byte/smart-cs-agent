from __future__ import annotations

import contextvars
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.trace import TraceRecord, TraceSpan

_current_trace_var: contextvars.ContextVar["TraceContext | None"] = contextvars.ContextVar(
    "current_trace_ctx", default=None
)


@dataclass
class SpanData:
    step_order: int
    step_name: str
    model_used: str = "internal"
    fallback_from: str | None = None
    status: str = "ok"
    start_offset_ms: float = 0.0
    duration_ms: float = 0.0
    tokens: int = 0
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class TraceContext:
    trace_id: str
    session_id: str | None
    user_id: str
    user_query: str
    started_at: float = field(default_factory=time.perf_counter)
    intent: str = "unknown"
    route_track: str = "fast_rag"
    has_fallback: bool = False
    rag_top_score: float | None = None
    rag_cutoff: bool = False
    prompt_tokens: int = 0
    completion_tokens: int = 0
    saved_tokens_est: int = 0
    status: str = "ok"
    spans: list[SpanData] = field(default_factory=list)

    @property
    def elapsed_ms(self) -> float:
        return round((time.perf_counter() - self.started_at) * 1000, 1)


def start_trace(session_id: str | None, user_id: str, user_query: str) -> tuple[TraceContext, contextvars.Token]:
    ctx = TraceContext(
        trace_id=f"tr_{uuid.uuid4().hex[:10]}",
        session_id=session_id,
        user_id=user_id,
        user_query=user_query,
    )
    token = _current_trace_var.set(ctx)
    return ctx, token


def reset_trace(token: contextvars.Token) -> None:
    _current_trace_var.reset(token)


def get_current_trace() -> TraceContext | None:
    return _current_trace_var.get()


@asynccontextmanager
async def trace_span(step_name: str, model_used: str = "internal"):
    ctx = _current_trace_var.get()
    t0 = time.perf_counter()
    start_offset = round((t0 - ctx.started_at) * 1000, 1) if ctx else 0.0
    span = SpanData(
        step_order=(len(ctx.spans) + 1) if ctx else 1,
        step_name=step_name,
        model_used=model_used,
        start_offset_ms=start_offset,
    )
    if ctx is not None:
        ctx.spans.append(span)
    try:
        yield span
    except Exception as exc:
        if span.status == "ok":
            span.status = "error"
        span.detail["exception"] = exc.__class__.__name__
        span.detail["error_msg"] = str(exc)[:240]
        raise
    finally:
        span.duration_ms = round((time.perf_counter() - t0) * 1000, 1)
        if ctx and span.fallback_from:
            ctx.has_fallback = True
            if span.status == "ok":
                span.status = "fallback"


async def persist_trace(db: AsyncSession, ctx: TraceContext) -> None:
    record = TraceRecord(
        trace_id=ctx.trace_id,
        session_id=ctx.session_id,
        user_id=ctx.user_id,
        user_query=ctx.user_query[:1000],
        intent=ctx.intent,
        route_track=ctx.route_track,
        has_fallback=ctx.has_fallback,
        rag_top_score=ctx.rag_top_score,
        rag_cutoff=ctx.rag_cutoff,
        total_duration_ms=ctx.elapsed_ms,
        prompt_tokens=ctx.prompt_tokens,
        completion_tokens=ctx.completion_tokens,
        saved_tokens_est=ctx.saved_tokens_est,
        status=ctx.status,
    )
    db.add(record)
    await db.flush()
    for sp in ctx.spans:
        db.add(
            TraceSpan(
                trace_id=ctx.trace_id,
                step_order=sp.step_order,
                step_name=sp.step_name,
                model_used=sp.model_used,
                fallback_from=sp.fallback_from,
                status=sp.status,
                start_offset_ms=sp.start_offset_ms,
                duration_ms=sp.duration_ms,
                tokens=sp.tokens,
                detail_json=sp.detail,
            )
        )
    await db.commit()

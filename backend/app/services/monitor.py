from __future__ import annotations

from typing import Any
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ResourceNotFoundError
from app.core.llm_gateway import get_model_gateway
from app.models.trace import TraceRecord, TraceSpan


async def get_monitor_overview(db: AsyncSession) -> dict[str, Any]:
    res = await db.execute(select(TraceRecord).order_by(desc(TraceRecord.created_at)).limit(200))
    traces = list(res.scalars().all())
    gw = get_model_gateway().get_health_snapshot()

    total = len(traces)
    if total == 0:
        return {
            "gateway": gw,
            "total_requests": 0,
            "p95_duration_ms": 0.0,
            "avg_duration_ms": 0.0,
            "fallback_count": 0,
            "rag_hit_rate": 100.0,
            "rag_cutoff_rate": 0.0,
            "total_tokens": 0,
            "saved_tokens_est": 0,
        }

    durations = sorted(t.total_duration_ms for t in traces)
    p95_idx = min(total - 1, int(total * 0.95))
    p95_ms = round(durations[p95_idx], 1)
    avg_ms = round(sum(durations) / total, 1)

    fallback_count = sum(1 for t in traces if t.has_fallback)
    rag_eval_traces = [t for t in traces if t.rag_top_score is not None or t.rag_cutoff]
    if rag_eval_traces:
        cutoffs = sum(1 for t in rag_eval_traces if t.rag_cutoff)
        cutoff_rate = round(cutoffs * 100.0 / len(rag_eval_traces), 1)
        hit_rate = round(100.0 - cutoff_rate, 1)
    else:
        hit_rate, cutoff_rate = 100.0, 0.0

    total_tokens = sum(t.prompt_tokens + t.completion_tokens for t in traces)
    saved_tokens = sum(t.saved_tokens_est for t in traces)

    return {
        "gateway": gw,
        "total_requests": total,
        "p95_duration_ms": p95_ms,
        "avg_duration_ms": avg_ms,
        "fallback_count": fallback_count,
        "rag_hit_rate": hit_rate,
        "rag_cutoff_rate": cutoff_rate,
        "total_tokens": total_tokens,
        "saved_tokens_est": saved_tokens,
    }


async def list_recent_traces(db: AsyncSession, limit: int = 40) -> list[dict[str, Any]]:
    res = await db.execute(select(TraceRecord).order_by(desc(TraceRecord.created_at)).limit(limit))
    return [
        {
            "trace_id": t.trace_id,
            "session_id": t.session_id,
            "user_id": t.user_id,
            "user_query": t.user_query,
            "intent": t.intent,
            "route_track": t.route_track,
            "has_fallback": t.has_fallback,
            "rag_top_score": t.rag_top_score,
            "rag_cutoff": t.rag_cutoff,
            "total_duration_ms": t.total_duration_ms,
            "total_tokens": t.prompt_tokens + t.completion_tokens,
            "status": t.status,
            "created_at": t.created_at.isoformat(),
        }
        for t in res.scalars().all()
    ]


async def get_trace_detail(db: AsyncSession, trace_id: str) -> dict[str, Any]:
    res = await db.execute(select(TraceRecord).where(TraceRecord.trace_id == trace_id))
    t = res.scalar_one_or_none()
    if t is None:
        raise ResourceNotFoundError(f"Trace {trace_id} 不存在")

    sp_res = await db.execute(
        select(TraceSpan).where(TraceSpan.trace_id == trace_id).order_by(TraceSpan.step_order, TraceSpan.id)
    )
    spans = [
        {
            "id": s.id,
            "step_order": s.step_order,
            "step_name": s.step_name,
            "model_used": s.model_used,
            "fallback_from": s.fallback_from,
            "status": s.status,
            "start_offset_ms": s.start_offset_ms,
            "duration_ms": s.duration_ms,
            "tokens": s.tokens,
            "detail_json": s.detail_json,
        }
        for s in sp_res.scalars().all()
    ]
    return {
        "trace_id": t.trace_id,
        "session_id": t.session_id,
        "user_id": t.user_id,
        "user_query": t.user_query,
        "intent": t.intent,
        "route_track": t.route_track,
        "has_fallback": t.has_fallback,
        "rag_top_score": t.rag_top_score,
        "rag_cutoff": t.rag_cutoff,
        "total_duration_ms": t.total_duration_ms,
        "prompt_tokens": t.prompt_tokens,
        "completion_tokens": t.completion_tokens,
        "saved_tokens_est": t.saved_tokens_est,
        "status": t.status,
        "created_at": t.created_at.isoformat(),
        "spans": spans,
    }

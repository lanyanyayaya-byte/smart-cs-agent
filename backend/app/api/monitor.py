from __future__ import annotations

import asyncio
import json
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.llm_gateway import get_model_gateway
from app.database import get_db
from app.schemas.monitor import SimulateFailureRequest, TraceDetailOut
from app.services.events import event_bus
from app.services.monitor import get_monitor_overview, get_trace_detail, list_recent_traces

router = APIRouter(prefix="/api/monitor", tags=["monitor"])


@router.get("/overview")
async def monitor_overview(db: AsyncSession = Depends(get_db)):
    return await get_monitor_overview(db)


@router.get("/traces")
async def monitor_traces(limit: int = 40, db: AsyncSession = Depends(get_db)):
    rows = await list_recent_traces(db, limit=limit)
    return {"traces": rows}


@router.get("/traces/{trace_id}", response_model=TraceDetailOut)
async def monitor_trace_detail(trace_id: str, db: AsyncSession = Depends(get_db)):
    detail = await get_trace_detail(db, trace_id)
    return TraceDetailOut(**detail)


@router.post("/simulate-failure")
async def toggle_primary_failure(req: SimulateFailureRequest):
    gw = get_model_gateway()
    gw.simulate_primary_failure = req.enabled
    if not req.enabled:
        gw.consecutive_failures = 0
        gw.circuit_open_until = 0.0
    await event_bus.publish("gateway_state_changed", gw.get_health_snapshot())
    return {"gateway": gw.get_health_snapshot()}


@router.get("/events")
async def global_realtime_events():
    """SSE stream notifying client & backoffice views when HITL approvals, tickets, or gateway states update."""

    async def gen():
        q = event_bus.subscribe()
        try:
            yield f"event: connected\ndata: {json.dumps({'ok': True})}\n\n"
            while True:
                try:
                    evt = await asyncio.wait_for(q.get(), timeout=20.0)
                    yield f"event: {evt['type']}\ndata: {json.dumps(evt['payload'], ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            event_bus.unsubscribe(q)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

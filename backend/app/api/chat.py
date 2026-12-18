from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import run_agent_turn
from app.api.auth import get_current_user
from app.core.exceptions import ModelGatewayExhaustedError
from app.core.tracing import persist_trace, reset_trace, start_trace, trace_span
from app.database import AsyncSessionLocal, get_db
from app.memory.long_term import extract_and_update_long_term_memory_async
from app.memory.short_term import compress_short_term_history_async
from app.models.user import User
from app.schemas.chat import ChatSendRequest
from app.services.events import event_bus
from app.services.session import append_message, get_or_create_session
from app.services.ticket import create_ticket_and_maybe_hitl

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _sse_pack(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _schedule_post_reply_tasks(session_id: str, user_id: str, user_msg: str, reply_msg: str) -> None:
    asyncio.create_task(compress_short_term_history_async(session_id))
    asyncio.create_task(
        extract_and_update_long_term_memory_async(
            session_id=session_id,
            user_id=user_id,
            user_message=user_msg,
            assistant_reply=reply_msg,
        )
    )


@router.post("/stream")
async def chat_stream(
    req: ChatSendRequest,
    current_user: User = Depends(get_current_user),
):
    """SSE streaming chat endpoint driving real-time thought steps, text deltas, structured cards, and trace spans."""

    async def event_generator():
        async with AsyncSessionLocal() as db:
            session = await get_or_create_session(db, current_user, req.session_id, req.message)
            await append_message(db, session_id=session.id, role="user", content=req.message)
            await db.commit()

            yield _sse_pack("session_init", {"session_id": session.id, "title": session.title, "mode": session.mode})

            # If session is currently taken over by a human agent, notify backoffice directly
            if session.mode == "human_takeover":
                notice = "当前对话已由人工客服专员接管，您的新消息已同步推送至后台坐席工作台，请稍候专员回复。"
                await append_message(
                    db,
                    session_id=session.id,
                    role="system",
                    content=notice,
                    model_used="HumanTakeoverQueue",
                )
                await db.commit()
                await event_bus.publish("customer_message_in_takeover", {"session_id": session.id})
                yield _sse_pack("text_delta", {"delta": notice})
                yield _sse_pack("trace_done", {"session_id": session.id, "trace_id": None, "mode": session.mode})
                return

            trace_ctx, trace_token = start_trace(session.id, current_user.id, req.message)
            queue: asyncio.Queue[tuple[str, dict[str, Any]] | None] = asyncio.Queue()

            async def emit_cb(evt: str, payload: dict[str, Any]) -> None:
                await queue.put((evt, payload))

            async def runner() -> dict[str, Any]:
                try:
                    state_out = await run_agent_turn(
                        db,
                        session_id=session.id,
                        user_id=current_user.id,
                        user_message=req.message,
                        emit=emit_cb,
                    )
                    return {"ok": True, "state": state_out}
                except ModelGatewayExhaustedError as mge:
                    # Tier-3 Ultimate Fallback: auto-create follow-up ticket so customer is never stranded
                    tk, _, _ = await create_ticket_and_maybe_hitl(
                        db,
                        user_id=current_user.id,
                        ticket_type="consultation",
                        title=f"系统繁忙自动登记回访：{req.message[:24]}",
                        description=req.message,
                        priority="high",
                        session_id=session.id,
                        actor="tier3_fallback",
                    )
                    trace_ctx.has_fallback = True
                    trace_ctx.status = "fallback_tier3"
                    return {
                        "ok": True,
                        "state": {
                            "final_answer": (
                                f"当前智能客服模型线路繁忙，系统已自动为您生成优先回访工单 `{tk.id}`，"
                                "后台专员将尽快为您跟进处理。"
                            ),
                            "structured_card": {
                                "card_type": "ticket_receipt",
                                "ticket_id": tk.id,
                                "ticket_type": tk.ticket_type,
                                "status": tk.status,
                                "status_label": "Tier-3 应急兜底工单已创建",
                            },
                            "model_used": "Tier-3 EmergencyFallback",
                            "thought_steps": [{"step": "tier3_fallback", "summary": mge.message}],
                        },
                    }
                finally:
                    await queue.put(None)

            task = asyncio.create_task(runner())

            try:
                while True:
                    item = await queue.get()
                    if item is None:
                        break
                    evt_name, payload = item
                    yield _sse_pack(evt_name, payload)

                outcome = await task
                state_res: dict[str, Any] = outcome["state"]
                final_answer = state_res.get("final_answer") or "处理完成。"
                card = state_res.get("structured_card")
                rag_chunks = state_res.get("rag_chunks") or []
                thought_steps = state_res.get("thought_steps") or []
                model_used = state_res.get("model_used") or "deepseek-flash"

                # Stream answer text smoothly in chunks for responsive UX
                chunk_step = 18
                for i in range(0, len(final_answer), chunk_step):
                    yield _sse_pack("text_delta", {"delta": final_answer[i : i + chunk_step]})
                    await asyncio.sleep(0.012)

                if card:
                    yield _sse_pack("structured_card", card)

                if state_res.get("hitl_suspended"):
                    yield _sse_pack(
                        "hitl_suspended",
                        {
                            "approval_id": state_res.get("approval_id"),
                            "ticket_id": card.get("ticket_id") if card else None,
                        },
                    )

                # Record non-blocking async memory pipeline span
                async with trace_span("08.async.memory_extraction", model_used="background_task") as sp:
                    sp.detail = {"non_blocking": True, "tasks": ["short_term_compress", "long_term_memory_extract"]}

                if rag_chunks:
                    session.last_rag_chunks = rag_chunks

                await append_message(
                    db,
                    session_id=session.id,
                    role="assistant",
                    content=final_answer,
                    thought_steps=thought_steps,
                    structured_card=card,
                    model_used=model_used,
                    trace_id=trace_ctx.trace_id,
                )
                await persist_trace(db, trace_ctx)

                _schedule_post_reply_tasks(session.id, current_user.id, req.message, final_answer)

                yield _sse_pack(
                    "trace_done",
                    {
                        "session_id": session.id,
                        "trace_id": trace_ctx.trace_id,
                        "model_used": model_used,
                        "fallback_used": trace_ctx.has_fallback,
                        "duration_ms": trace_ctx.elapsed_ms,
                    },
                )
            finally:
                reset_trace(trace_token)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("")
async def chat_sync(
    req: ChatSendRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Non-streaming JSON endpoint for automated tests and evals."""
    session = await get_or_create_session(db, current_user, req.session_id, req.message)
    await append_message(db, session_id=session.id, role="user", content=req.message)

    trace_ctx, token = start_trace(session.id, current_user.id, req.message)
    try:
        state_res = await run_agent_turn(
            db,
            session_id=session.id,
            user_id=current_user.id,
            user_message=req.message,
        )
        final_answer = state_res.get("final_answer") or ""
        card = state_res.get("structured_card")
        if state_res.get("rag_chunks"):
            session.last_rag_chunks = state_res["rag_chunks"]
        await append_message(
            db,
            session_id=session.id,
            role="assistant",
            content=final_answer,
            thought_steps=state_res.get("thought_steps"),
            structured_card=card,
            model_used=state_res.get("model_used"),
            trace_id=trace_ctx.trace_id,
        )
        await persist_trace(db, trace_ctx)
        return {
            "session_id": session.id,
            "trace_id": trace_ctx.trace_id,
            "intent": state_res.get("intent"),
            "route_track": trace_ctx.route_track,
            "response": final_answer,
            "structured_card": card,
            "hitl_suspended": state_res.get("hitl_suspended", False),
            "approval_id": state_res.get("approval_id"),
            "rag_cutoff": state_res.get("rag_cutoff", False),
            "model_used": state_res.get("model_used"),
            "fallback_used": trace_ctx.has_fallback,
        }
    finally:
        reset_trace(token)

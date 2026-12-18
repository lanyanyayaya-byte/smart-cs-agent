from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.database import get_db
from app.memory.long_term import load_user_long_term_memories
from app.models.memory import SessionSummary
from app.models.user import User
from app.schemas.chat import AgentReplyRequest, MessageOut, SessionCreateRequest, SessionOut
from app.services.session import (
    create_session,
    get_session_detail,
    list_backoffice_sessions,
    list_user_sessions,
    send_backoffice_human_reply,
)

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


def _to_session_out(s) -> SessionOut:
    return SessionOut(
        id=s.id,
        user_id=s.user_id,
        title=s.title,
        mode=s.mode,
        handoff_reason=s.handoff_reason,
        last_message_preview=s.last_message_preview,
        updated_at=s.updated_at.isoformat(),
    )


@router.get("", response_model=list[SessionOut])
async def get_my_sessions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = await list_user_sessions(db, current_user.id)
    return [_to_session_out(r) for r in rows]


@router.post("", response_model=SessionOut)
async def create_new_session(
    req: SessionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sess = await create_session(db, current_user.id, title=req.title)
    return _to_session_out(sess)


@router.get("/backoffice/all", response_model=list[SessionOut])
async def get_backoffice_sessions(db: AsyncSession = Depends(get_db)):
    rows = await list_backoffice_sessions(db)
    return [_to_session_out(r) for r in rows]


@router.get("/{session_id}")
async def get_session_messages_and_context(
    session_id: str,
    backoffice: bool = False,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    viewer = current_user
    if backoffice and viewer.role == "client":
        # Allow integrated single-page demo to inspect backoffice tray cleanly
        from app.models.user import User as UserModel
        staff_override = UserModel(
            id="agent_01", username="agent_01", display_name="坐席专员", role="agent", api_token=""
        )
        viewer = staff_override

    sess, msgs = await get_session_detail(db, viewer, session_id)
    sum_res = await db.execute(select(SessionSummary).where(SessionSummary.session_id == session_id))
    sum_row = sum_res.scalar_one_or_none()
    memories = await load_user_long_term_memories(db, sess.user_id)

    return {
        "session": _to_session_out(sess).model_dump(),
        "messages": [
            MessageOut(
                id=m.id,
                session_id=m.session_id,
                role=m.role,
                content=m.content,
                thought_steps=m.thought_steps,
                structured_card=m.structured_card,
                model_used=m.model_used,
                trace_id=m.trace_id,
                created_at=m.created_at.isoformat(),
            ).model_dump()
            for m in msgs
        ],
        "context_tray": {
            "last_rag_chunks": sess.last_rag_chunks or [],
            "user_memories": memories,
            "compressed_summary": sum_row.summary_text if sum_row else "",
            "saved_chars_est": sum_row.saved_chars_est if sum_row else 0,
        },
    }


@router.post("/{session_id}/human-reply")
async def backoffice_reply(
    session_id: str,
    req: AgentReplyRequest,
    release_to_ai: bool = False,
    db: AsyncSession = Depends(get_db),
):
    msg = await send_backoffice_human_reply(
        db,
        session_id=session_id,
        agent_name="苏晴 #A01",
        content=req.content,
        release_to_ai=release_to_ai,
    )
    return {"ok": True, "message_id": msg.id}

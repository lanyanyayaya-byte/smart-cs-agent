from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ResourceNotFoundError
from app.models.session import ChatMessage, ChatSession
from app.models.user import User
from app.security.permissions import ensure_owner_or_staff
from app.services.events import event_bus


async def create_session(db: AsyncSession, user_id: str, title: str = "新建客服咨询") -> ChatSession:
    sess = ChatSession(
        id=f"sess_{uuid.uuid4().hex[:10]}",
        user_id=user_id,
        title=title,
        mode="ai",
    )
    db.add(sess)
    await db.flush()
    return sess


async def get_or_create_session(db: AsyncSession, user: User, session_id: str | None, first_msg: str) -> ChatSession:
    if session_id:
        res = await db.execute(select(ChatSession).where(ChatSession.id == session_id))
        sess = res.scalar_one_or_none()
        if sess is not None:
            ensure_owner_or_staff(user, sess.user_id)
            return sess
    auto_title = first_msg.strip()[:24] or "新建客服咨询"
    return await create_session(db, user.id, title=auto_title)


async def list_user_sessions(db: AsyncSession, user_id: str) -> list[ChatSession]:
    stmt = (
        select(ChatSession)
        .where(ChatSession.user_id == user_id)
        .order_by(desc(ChatSession.updated_at))
    )
    res = await db.execute(stmt)
    return list(res.scalars().all())


async def list_backoffice_sessions(db: AsyncSession) -> list[ChatSession]:
    stmt = select(ChatSession).order_by(desc(ChatSession.updated_at)).limit(50)
    res = await db.execute(stmt)
    return list(res.scalars().all())


async def get_session_detail(db: AsyncSession, user: User, session_id: str) -> tuple[ChatSession, list[ChatMessage]]:
    res = await db.execute(select(ChatSession).where(ChatSession.id == session_id))
    sess = res.scalar_one_or_none()
    if sess is None:
        raise ResourceNotFoundError(f"会话 {session_id} 不存在")
    ensure_owner_or_staff(user, sess.user_id)

    msg_res = await db.execute(
        select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.id)
    )
    return sess, list(msg_res.scalars().all())


async def append_message(
    db: AsyncSession,
    *,
    session_id: str,
    role: str,
    content: str,
    thought_steps: list[dict[str, Any]] | None = None,
    structured_card: dict[str, Any] | None = None,
    model_used: str | None = None,
    trace_id: str | None = None,
) -> ChatMessage:
    msg = ChatMessage(
        session_id=session_id,
        role=role,
        content=content,
        thought_steps=thought_steps,
        structured_card=structured_card,
        model_used=model_used,
        trace_id=trace_id,
    )
    db.add(msg)

    res = await db.execute(select(ChatSession).where(ChatSession.id == session_id))
    sess = res.scalar_one_or_none()
    if sess:
        sess.last_message_preview = content[:80]
        sess.updated_at = datetime.now(timezone.utc)
        if sess.title == "新建客服咨询" and role == "user":
            sess.title = content.strip()[:24]
    await db.flush()
    return msg


async def mark_session_handoff(
    db: AsyncSession, session_id: str, reason: str, mode: str = "human_takeover"
) -> ChatSession:
    res = await db.execute(select(ChatSession).where(ChatSession.id == session_id))
    sess = res.scalar_one_or_none()
    if sess is None:
        raise ResourceNotFoundError(f"会话 {session_id} 不存在")
    sess.mode = mode
    sess.handoff_reason = reason
    sess.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await event_bus.publish("session_mode_changed", {"session_id": session_id, "mode": mode, "reason": reason})
    return sess


async def send_backoffice_human_reply(
    db: AsyncSession, session_id: str, agent_name: str, content: str, release_to_ai: bool = False
) -> ChatMessage:
    res = await db.execute(select(ChatSession).where(ChatSession.id == session_id))
    sess = res.scalar_one_or_none()
    if sess is None:
        raise ResourceNotFoundError(f"会话 {session_id} 不存在")

    sess.mode = "ai" if release_to_ai else "human_takeover"
    sess.updated_at = datetime.now(timezone.utc)
    msg = await append_message(
        db,
        session_id=session_id,
        role="agent",
        content=content,
        model_used=f"人工坐席 ({agent_name})",
    )
    await event_bus.publish(
        "human_agent_replied",
        {"session_id": session_id, "message_id": msg.id, "mode": sess.mode},
    )
    return msg

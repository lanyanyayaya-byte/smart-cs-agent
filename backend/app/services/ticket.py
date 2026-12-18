from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.exceptions import AppError, ResourceNotFoundError
from app.core.retry import build_idempotency_key
from app.models.order import Order
from app.models.session import ChatSession
from app.models.ticket import HitlApproval, Ticket, TicketEvent
from app.services.events import event_bus
from app.services.order import get_order_for_user
from app.services.session import append_message


def serialize_ticket(t: Ticket) -> dict[str, Any]:
    return {
        "id": t.id,
        "user_id": t.user_id,
        "session_id": t.session_id,
        "order_id": t.order_id,
        "ticket_type": t.ticket_type,
        "priority": t.priority,
        "status": t.status,
        "title": t.title,
        "description": t.description,
        "amount": t.amount,
        "created_at": t.created_at.isoformat(),
        "updated_at": t.updated_at.isoformat(),
    }


def serialize_approval(ap: HitlApproval) -> dict[str, Any]:
    return {
        "id": ap.id,
        "ticket_id": ap.ticket_id,
        "session_id": ap.session_id,
        "user_id": ap.user_id,
        "tool_name": ap.tool_name,
        "tool_payload": ap.tool_payload,
        "reason": ap.reason,
        "status": ap.status,
        "reviewer_note": ap.reviewer_note,
        "created_at": ap.created_at.isoformat(),
        "decided_at": ap.decided_at.isoformat() if ap.decided_at else None,
    }


async def create_ticket_and_maybe_hitl(
    db: AsyncSession,
    *,
    user_id: str,
    ticket_type: str,
    title: str,
    description: str,
    priority: str = "medium",
    order_id: str | None = None,
    session_id: str | None = None,
    amount: float | None = None,
    actor: str = "agent",
) -> tuple[Ticket, HitlApproval | None, bool]:
    """Deterministic ticket creation shared by Agent tools and direct REST API.
    Returns (ticket, hitl_approval_or_none, was_idempotent_hit).
    """
    settings = get_settings()
    resolved_order: Order | None = None
    if order_id:
        resolved_order = await get_order_for_user(db, user_id, order_id)
        if amount is None:
            amount = resolved_order.amount

    idem_target = f"{ticket_type}:{order_id or title[:32]}"
    idem_key = build_idempotency_key(user_id, session_id, "create_ticket", idem_target)

    existing_res = await db.execute(select(Ticket).where(Ticket.idempotency_key == idem_key))
    existing = existing_res.scalar_one_or_none()
    if existing is not None:
        ap_res = await db.execute(
            select(HitlApproval).where(HitlApproval.ticket_id == existing.id).order_by(desc(HitlApproval.created_at))
        )
        return existing, ap_res.scalars().first(), True

    needs_hitl = ticket_type == "refund" and (amount or 0.0) >= settings.hitl_refund_amount_threshold
    initial_status = "hitl_pending" if needs_hitl else "pending"
    if ticket_type == "complaint" and priority in ("low", "medium"):
        priority = "high"

    ticket_id = f"TK-{datetime.now().strftime('%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    ticket = Ticket(
        id=ticket_id,
        user_id=user_id,
        session_id=session_id,
        order_id=order_id,
        ticket_type=ticket_type,
        priority=priority,
        status=initial_status,
        title=title,
        description=description,
        amount=amount,
        idempotency_key=idem_key,
    )
    db.add(ticket)
    await db.flush()

    if resolved_order and ticket_type == "refund":
        resolved_order.status = "refund_pending"

    db.add(
        TicketEvent(
            ticket_id=ticket_id,
            actor=actor,
            action="created",
            note=f"创建工单 ({ticket_type})，初始状态：{initial_status}",
        )
    )

    approval: HitlApproval | None = None
    if needs_hitl:
        approval = HitlApproval(
            id=f"ap_{uuid.uuid4().hex[:8]}",
            ticket_id=ticket_id,
            session_id=session_id,
            user_id=user_id,
            tool_name="create_service_ticket",
            tool_payload={
                "ticket_id": ticket_id,
                "order_id": order_id,
                "amount": amount,
                "ticket_type": ticket_type,
                "user_id": user_id,
            },
            reason=f"退款金额 ¥{amount:,.2f} 达到人工检验阈值 (≥ ¥{settings.hitl_refund_amount_threshold:,.0f})",
            status="pending",
        )
        db.add(approval)
        if session_id:
            sess_res = await db.execute(select(ChatSession).where(ChatSession.id == session_id))
            sess = sess_res.scalar_one_or_none()
            if sess:
                sess.mode = "hitl_pending"
                sess.handoff_reason = approval.reason

    await db.flush()
    await event_bus.publish(
        "ticket_created",
        {"ticket": serialize_ticket(ticket), "hitl_required": needs_hitl},
    )
    return ticket, approval, False


async def list_tickets_for_user(db: AsyncSession, user_id: str) -> list[dict[str, Any]]:
    res = await db.execute(select(Ticket).where(Ticket.user_id == user_id).order_by(desc(Ticket.created_at)))
    return [serialize_ticket(t) for t in res.scalars().all()]


async def list_all_tickets(db: AsyncSession) -> list[dict[str, Any]]:
    res = await db.execute(select(Ticket).order_by(desc(Ticket.created_at)).limit(100))
    return [serialize_ticket(t) for t in res.scalars().all()]


async def list_pending_approvals(db: AsyncSession, include_decided: bool = True) -> list[dict[str, Any]]:
    stmt = select(HitlApproval).order_by(desc(HitlApproval.created_at)).limit(50)
    if not include_decided:
        stmt = stmt.where(HitlApproval.status == "pending")
    res = await db.execute(stmt)
    return [serialize_approval(a) for a in res.scalars().all()]


async def update_ticket_status(
    db: AsyncSession, ticket_id: str, new_status: str, actor_id: str, note: str = ""
) -> dict[str, Any]:
    res = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    ticket = res.scalar_one_or_none()
    if ticket is None:
        raise ResourceNotFoundError(f"工单 {ticket_id} 不存在")

    ticket.status = new_status
    ticket.updated_at = datetime.now(timezone.utc)
    if ticket.order_id and ticket.ticket_type == "refund" and new_status == "resolved":
        ord_res = await db.execute(select(Order).where(Order.id == ticket.order_id))
        order = ord_res.scalar_one_or_none()
        if order:
            order.status = "refunded"

    db.add(TicketEvent(ticket_id=ticket_id, actor=actor_id, action=f"status->{new_status}", note=note))
    await db.flush()
    data = serialize_ticket(ticket)
    await event_bus.publish("ticket_updated", data)
    return data


async def decide_hitl_approval(
    db: AsyncSession,
    *,
    approval_id: str,
    reviewer_id: str,
    decision: str,
    note: str = "",
) -> dict[str, Any]:
    res = await db.execute(select(HitlApproval).where(HitlApproval.id == approval_id))
    ap = res.scalar_one_or_none()
    if ap is None:
        raise ResourceNotFoundError(f"审批单 {approval_id} 不存在")
    if ap.status != "pending":
        raise AppError(f"该审批单已处于 {ap.status} 状态，无需重复审批")

    ap.status = decision
    ap.reviewer_id = reviewer_id
    ap.reviewer_note = note
    ap.decided_at = datetime.now(timezone.utc)

    tk_res = await db.execute(select(Ticket).where(Ticket.id == ap.ticket_id))
    ticket = tk_res.scalar_one_or_none()

    if ticket:
        if decision == "approved":
            ticket.status = "resolved"
            if ticket.order_id:
                ord_res = await db.execute(select(Order).where(Order.id == ticket.order_id))
                order = ord_res.scalar_one_or_none()
                if order:
                    order.status = "refunded"
        else:
            ticket.status = "rejected"
            if ticket.order_id:
                ord_res = await db.execute(select(Order).where(Order.id == ticket.order_id))
                order = ord_res.scalar_one_or_none()
                if order and order.status == "refund_pending":
                    order.status = "paid"
        ticket.updated_at = datetime.now(timezone.utc)
        db.add(
            TicketEvent(
                ticket_id=ticket.id,
                actor=reviewer_id,
                action=f"hitl_{decision}",
                note=note or ("后台人工检验通过，执行原路退款" if decision == "approved" else "后台人工检验驳回"),
            )
        )

    # Sync back to customer's chat session and resume conversation loop cleanly
    if ap.session_id:
        sess_res = await db.execute(select(ChatSession).where(ChatSession.id == ap.session_id))
        sess = sess_res.scalar_one_or_none()
        if sess:
            sess.mode = "ai" if decision == "approved" else "human_takeover"
            sess.updated_at = datetime.now(timezone.utc)

        if decision == "approved":
            amt = ap.tool_payload.get("amount") or (ticket.amount if ticket else 0)
            ord_id = ap.tool_payload.get("order_id") or (ticket.order_id if ticket else "")
            follow_up = (
                f"【后台人工检验已通过】您的退款工单 `{ap.ticket_id}`（关联订单 `{ord_id}`，"
                f"金额 ¥{float(amt):,.2f}）已获审核批准，款项将在 3-5 个工作日内原路退回。"
                + (f" 审核备注：{note}" if note else "")
            )
            card = {
                "card_type": "ticket_receipt",
                "ticket_id": ap.ticket_id,
                "order_id": ord_id,
                "amount": amt,
                "status": "resolved",
                "status_label": "后台检验已通过 · 退款已完成",
            }
        else:
            follow_up = (
                f"【后台人工检验结果通知】您的工单 `{ap.ticket_id}` 暂未通过自动退款检验，"
                "当前对话已为您切换至人工客服专员继续跟进。"
                + (f" 原因说明：{note}" if note else "")
            )
            card = {
                "card_type": "ticket_receipt",
                "ticket_id": ap.ticket_id,
                "order_id": ap.tool_payload.get("order_id"),
                "amount": ap.tool_payload.get("amount"),
                "status": "rejected",
                "status_label": "已驳回自动执行 · 人工专员已接管",
            }

        await append_message(
            db,
            session_id=ap.session_id,
            role="assistant",
            content=follow_up,
            structured_card=card,
            model_used="HITL Checkpoint Resume",
        )

    await db.flush()
    out = serialize_approval(ap)
    await event_bus.publish("hitl_decided", out)
    return out

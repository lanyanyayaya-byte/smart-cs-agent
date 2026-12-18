from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.ticket import (
    HitlApprovalOut,
    HitlDecisionRequest,
    TicketCreateRequest,
    TicketOut,
    TicketStatusUpdateRequest,
)
from app.services.ticket import (
    create_ticket_and_maybe_hitl,
    decide_hitl_approval,
    list_all_tickets,
    list_pending_approvals,
    list_tickets_for_user,
    serialize_approval,
    serialize_ticket,
    update_ticket_status,
)

router = APIRouter(prefix="/api/tickets", tags=["tickets"])


@router.get("/me", response_model=list[TicketOut])
async def get_my_tickets(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = await list_tickets_for_user(db, current_user.id)
    return [TicketOut(**r) for r in rows]


@router.get("/all", response_model=list[TicketOut])
async def get_backoffice_tickets(db: AsyncSession = Depends(get_db)):
    rows = await list_all_tickets(db)
    return [TicketOut(**r) for r in rows]


@router.post("")
async def create_ticket_direct(
    req: TicketCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Direct button submission from frontend — shares exact same services/ticket.py logic as Agent tool."""
    ticket, approval, reused = await create_ticket_and_maybe_hitl(
        db,
        user_id=current_user.id,
        ticket_type=req.ticket_type,
        title=req.title,
        description=req.description,
        priority=req.priority,
        order_id=req.order_id,
        session_id=req.session_id,
        amount=req.amount,
        actor="client_direct",
    )
    return {
        "ticket": serialize_ticket(ticket),
        "approval": serialize_approval(approval) if approval else None,
        "idempotent_reused": reused,
    }


@router.patch("/{ticket_id}/status", response_model=TicketOut)
async def patch_ticket_status(
    ticket_id: str,
    req: TicketStatusUpdateRequest,
    db: AsyncSession = Depends(get_db),
):
    updated = await update_ticket_status(
        db, ticket_id=ticket_id, new_status=req.status, actor_id="agent_01", note=req.note
    )
    return TicketOut(**updated)


@router.get("/approvals", response_model=list[HitlApprovalOut])
async def get_hitl_approvals(
    pending_only: bool = False,
    db: AsyncSession = Depends(get_db),
):
    rows = await list_pending_approvals(db, include_decided=not pending_only)
    return [HitlApprovalOut(**r) for r in rows]


@router.post("/approvals/{approval_id}/decide", response_model=HitlApprovalOut)
async def decide_approval(
    approval_id: str,
    req: HitlDecisionRequest,
    db: AsyncSession = Depends(get_db),
):
    decided = await decide_hitl_approval(
        db,
        approval_id=approval_id,
        reviewer_id="agent_01",
        decision=req.decision,
        note=req.note,
    )
    return HitlApprovalOut(**decided)

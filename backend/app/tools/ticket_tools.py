from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field

from app.services.ticket import (
    create_ticket_and_maybe_hitl,
    list_tickets_for_user,
    serialize_ticket,
)
from app.tools.registry import RegisteredTool, ToolExecutionContext, tool_registry


class CreateTicketArgs(BaseModel):
    ticket_type: Literal["refund", "complaint", "consultation", "general"] = Field(
        default="refund", description="工单类型：refund(退款申请) / complaint(投诉) / consultation(疑难咨询) / general"
    )
    order_id: str | None = Field(default=None, description="关联的订单编号，如 ORD-2026-881")
    priority: Literal["low", "medium", "high", "urgent"] = Field(default="medium", description="工单优先级")
    title: str = Field(..., description="简明工单标题，不超过50字")
    description: str = Field(..., description="客户诉求与核验情况说明")


class QueryMyTicketsArgs(BaseModel):
    limit: int = Field(default=10, ge=1, le=20, description="返回工单条数")


async def _handle_create_ticket(ctx: ToolExecutionContext, args: CreateTicketArgs) -> dict[str, Any]:
    ticket, approval, idempotent_hit = await create_ticket_and_maybe_hitl(
        ctx.db,
        user_id=ctx.user_id,
        ticket_type=args.ticket_type,
        title=args.title,
        description=args.description,
        priority=args.priority,
        order_id=args.order_id,
        session_id=ctx.session_id,
        actor="agent_tool",
    )
    t_data = serialize_ticket(ticket)
    hitl_waiting = approval is not None and approval.status == "pending"
    status_label = (
        "等待后台人工检验 (HITL)"
        if hitl_waiting
        else ("已受理 · 待后台处理" if ticket.status == "pending" else ticket.status)
    )
    return {
        "ticket": t_data,
        "idempotent_reused": idempotent_hit,
        "hitl_suspended": hitl_waiting,
        "approval_id": approval.id if approval else None,
        "hitl_reason": approval.reason if approval else None,
        "card": {
            "card_type": "ticket_receipt",
            "ticket_id": ticket.id,
            "ticket_type": ticket.ticket_type,
            "order_id": ticket.order_id,
            "amount": ticket.amount,
            "priority": ticket.priority,
            "status": ticket.status,
            "status_label": status_label,
            "approval_id": approval.id if approval else None,
        },
    }


async def _handle_query_tickets(ctx: ToolExecutionContext, args: QueryMyTicketsArgs) -> dict[str, Any]:
    tickets = await list_tickets_for_user(ctx.db, ctx.user_id)
    return {"tickets": tickets[: args.limit], "count": len(tickets)}


tool_registry.register(
    RegisteredTool(
        name="create_service_ticket",
        description="为当前客户创建退款申请工单、投诉工单或人工跟进工单（大额退款将由执行件自动挂起提交后台人工检验）。",
        args_schema=CreateTicketArgs,
        handler=_handle_create_ticket,
        intents={"after_sales_refund", "complaint_ticket", "order_inquiry"},
        source="mcp",
        is_write_op=True,
    )
)

tool_registry.register(
    RegisteredTool(
        name="query_my_tickets",
        description="查询当前登录客户已提交的售后/投诉工单列表及最新后台审批进度。",
        args_schema=QueryMyTicketsArgs,
        handler=_handle_query_tickets,
        intents={"after_sales_refund", "complaint_ticket", "order_inquiry"},
        source="local",
        is_write_op=False,
    )
)

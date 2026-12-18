from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field

from app.services.order import get_order_for_user, list_orders_for_user, serialize_order
from app.tools.registry import RegisteredTool, ToolExecutionContext, tool_registry


class QueryMyOrdersArgs(BaseModel):
    order_id: str | None = Field(
        default=None,
        description="可选的指定订单号（如 ORD-2026-881）；留空则查询当前登录用户名下的全部订单。",
    )


async def _handle_query_my_orders(ctx: ToolExecutionContext, args: QueryMyOrdersArgs) -> dict[str, Any]:
    if args.order_id:
        order = await get_order_for_user(ctx.db, ctx.user_id, args.order_id.strip())
        data = serialize_order(order)
        return {
            "orders": [data],
            "card": {
                "card_type": "order_detail",
                "order": data,
            },
        }
    orders = await list_orders_for_user(ctx.db, ctx.user_id)
    return {
        "orders": orders,
        "count": len(orders),
    }


tool_registry.register(
    RegisteredTool(
        name="query_my_orders",
        description="查询当前登录客户名下的订单列表或指定订单详情（含购入天数、金额、是否处于7天无理由退款期）。",
        args_schema=QueryMyOrdersArgs,
        handler=_handle_query_my_orders,
        intents={"order_inquiry", "after_sales_refund", "complaint_ticket"},
        source="local",
        is_write_op=False,
    )
)

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import PermissionDeniedError, ResourceNotFoundError
from app.models.order import Order


def serialize_order(order: Order) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    purchased = order.purchased_at
    if purchased.tzinfo is None:
        purchased = purchased.replace(tzinfo=timezone.utc)
    days = max(0, (now - purchased).days)
    within_7d = days <= 7 and order.status in ("paid", "shipped", "completed")
    return {
        "id": order.id,
        "user_id": order.user_id,
        "product_name": order.product_name,
        "category": order.category,
        "amount": order.amount,
        "status": order.status,
        "purchased_at": purchased.isoformat(),
        "days_since_purchase": days,
        "within_7day_refund": within_7d,
        "notes": order.notes,
    }


async def list_orders_for_user(db: AsyncSession, user_id: str) -> list[dict[str, Any]]:
    stmt = select(Order).where(Order.user_id == user_id).order_by(desc(Order.purchased_at))
    res = await db.execute(stmt)
    return [serialize_order(o) for o in res.scalars().all()]


async def get_order_for_user(db: AsyncSession, user_id: str, order_id: str, *, is_staff: bool = False) -> Order:
    res = await db.execute(select(Order).where(Order.id == order_id))
    order = res.scalar_one_or_none()
    if order is None:
        raise ResourceNotFoundError(f"未找到订单 {order_id}")
    if not is_staff and order.user_id != user_id:
        raise PermissionDeniedError(f"安全拦截：订单 {order_id} 不属于当前登录用户")
    return order

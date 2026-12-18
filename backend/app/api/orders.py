from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.order import OrderOut
from app.services.order import list_orders_for_user

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.get("/me", response_model=list[OrderOut])
async def get_my_orders(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = await list_orders_for_user(db, current_user.id)
    return [OrderOut(**r) for r in rows]

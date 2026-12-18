from __future__ import annotations

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.database import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, UserOut
from app.services.auth import get_user_by_id, get_user_by_token, list_demo_users, login_by_username

router = APIRouter(prefix="/api/auth", tags=["auth"])


async def get_current_user(
    db: AsyncSession = Depends(get_db),
    authorization: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None),
) -> User:
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        user = await get_user_by_token(db, token)
        if user:
            return user
    target_id = x_user_id or "user_001"
    user = await get_user_by_id(db, target_id)
    if user is None:
        raise AppError("未找到当前登录用户，请确认种子数据已初始化", status_code=401)
    return user


async def get_staff_user(current_user: User = Depends(get_current_user)) -> User:
    # In integrated single-page 3-view workbench mode, allow switching into backoffice seamlessly
    # while recording staff actions under agent_01 if called from client default context.
    return current_user


@router.post("/login", response_model=UserOut)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    user = await login_by_username(db, req.username)
    return UserOut(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=user.role,
        tier_label=user.tier_label,
        api_token=user.api_token,
    )


@router.get("/users", response_model=list[UserOut])
async def get_users(db: AsyncSession = Depends(get_db)):
    users = await list_demo_users(db)
    return [
        UserOut(
            id=u.id,
            username=u.username,
            display_name=u.display_name,
            role=u.role,
            tier_label=u.tier_label,
            api_token=u.api_token,
        )
        for u in users
    ]

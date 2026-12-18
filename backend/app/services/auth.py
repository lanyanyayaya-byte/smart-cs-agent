from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models.user import User


async def get_user_by_token(db: AsyncSession, token: str) -> User | None:
    stmt = select(User).where(User.api_token == token)
    res = await db.execute(stmt)
    return res.scalar_one_or_none()


async def get_user_by_id(db: AsyncSession, user_id: str) -> User | None:
    stmt = select(User).where(User.id == user_id)
    res = await db.execute(stmt)
    return res.scalar_one_or_none()


async def login_by_username(db: AsyncSession, username: str) -> User:
    stmt = select(User).where(User.username == username)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()
    if user is None:
        raise AppError(f"用户 '{username}' 不存在", status_code=404)
    return user


async def list_demo_users(db: AsyncSession) -> list[User]:
    res = await db.execute(select(User).order_by(User.id))
    return list(res.scalars().all())

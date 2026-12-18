from __future__ import annotations

from app.core.exceptions import PermissionDeniedError
from app.models.user import User


def ensure_owner_or_staff(current_user: User, resource_user_id: str) -> None:
    if current_user.role in ("agent", "admin"):
        return
    if current_user.id != resource_user_id:
        raise PermissionDeniedError("越权访问拦截：仅允许查询或操作本人名下资源")

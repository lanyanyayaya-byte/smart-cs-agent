from __future__ import annotations

from typing import Any


class AppError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class PermissionDeniedError(AppError):
    def __init__(self, message: str = "无权访问他人名下数据"):
        super().__init__(message, status_code=403)


class ResourceNotFoundError(AppError):
    def __init__(self, message: str = "目标资源不存在"):
        super().__init__(message, status_code=404)


class HitlInterruptRequired(Exception):
    """Raised by tools/executor.py when a high-risk tool call must pause for backoffice approval."""

    def __init__(
        self,
        *,
        approval_id: str,
        ticket_id: str,
        tool_name: str,
        reason: str,
        card_payload: dict[str, Any],
    ):
        super().__init__(reason)
        self.approval_id = approval_id
        self.ticket_id = ticket_id
        self.tool_name = tool_name
        self.reason = reason
        self.card_payload = card_payload


class ModelGatewayExhaustedError(AppError):
    def __init__(self, message: str = "主备大模型服务均暂时不可用，已启动应急兜底"):
        super().__init__(message, status_code=503)

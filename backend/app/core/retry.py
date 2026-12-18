from __future__ import annotations

import asyncio
import hashlib
import random
from collections.abc import Awaitable, Callable
from typing import TypeVar

from app.core.exceptions import AppError, HitlInterruptRequired

T = TypeVar("T")


async def with_retry_and_timeout(
    fn: Callable[[], Awaitable[T]],
    *,
    timeout_s: float = 12.0,
    max_attempts: int = 2,
    base_delay_s: float = 0.35,
) -> tuple[T, int]:
    """Execute an async callable with per-attempt timeout and exponential backoff.
    Returns (result, retry_count). Does NOT retry business errors or HITL interrupts.
    """
    last_exc: Exception | None = None
    for attempt in range(max_attempts):
        try:
            result = await asyncio.wait_for(fn(), timeout=timeout_s)
            return result, attempt
        except (HitlInterruptRequired, AppError):
            raise
        except Exception as exc:
            last_exc = exc
            if attempt + 1 >= max_attempts:
                break
            jitter = random.uniform(0.0, 0.15)
            await asyncio.sleep(base_delay_s * (2**attempt) + jitter)
    assert last_exc is not None
    raise last_exc


def build_idempotency_key(user_id: str, session_id: str | None, action: str, target: str) -> str:
    raw = f"{user_id}:{session_id or 'direct'}:{action}:{target}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]
    return f"idem_{action}_{digest}"

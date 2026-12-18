from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any


class EventBus:
    """In-process pub/sub event bus notifying client & backoffice views of real-time state updates."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    def subscribe(self, channel: str = "global") -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
        self._subscribers[channel].add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]], channel: str = "global") -> None:
        self._subscribers[channel].discard(q)

    async def publish(self, event_type: str, payload: dict[str, Any], channel: str = "global") -> None:
        event = {"type": event_type, "payload": payload}
        for q in list(self._subscribers.get(channel, set())):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            await q.put(event)


event_bus = EventBus()

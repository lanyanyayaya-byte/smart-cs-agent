from __future__ import annotations

from langgraph.checkpoint.memory import MemorySaver

# LangGraph checkpoint saver keyed by thread_id = session_id;
# durable HITL approval & session state is simultaneously persisted in SQL tables (tickets / ticket_approvals).
_checkpointer = MemorySaver()


def get_checkpointer() -> MemorySaver:
    return _checkpointer

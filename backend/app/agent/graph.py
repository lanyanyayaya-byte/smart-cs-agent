from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from langgraph.graph import END, START, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.checkpoint import get_checkpointer
from app.agent.context import post_context_node, pre_context_node
from app.agent.evaluator import evaluator_node
from app.agent.react import react_loop_node
from app.agent.response import (
    fast_rag_node,
    finalize_react_response_node,
    sensitive_handoff_node,
)
from app.agent.router import intent_router_node
from app.agent.state import AgentState


def _route_after_router(state: AgentState) -> str:
    if state.get("sensitive_risk"):
        return "sensitive_handoff"
    return "post_context"


def _route_after_post_context(state: AgentState) -> str:
    if state.get("need_tools"):
        return "react_loop"
    return "fast_rag"


def _route_after_evaluator(state: AgentState) -> str:
    if state.get("eval_passed", True):
        return "finalize_react"
    return "react_loop"


def build_agent_graph():
    workflow = StateGraph(AgentState)

    workflow.add_node("pre_context", pre_context_node)
    workflow.add_node("router", intent_router_node)
    workflow.add_node("sensitive_handoff", sensitive_handoff_node)
    workflow.add_node("post_context", post_context_node)
    workflow.add_node("fast_rag", fast_rag_node)
    workflow.add_node("react_loop", react_loop_node)
    workflow.add_node("evaluator", evaluator_node)
    workflow.add_node("finalize_react", finalize_react_response_node)

    workflow.add_edge(START, "pre_context")
    workflow.add_edge("pre_context", "router")

    workflow.add_conditional_edges(
        "router",
        _route_after_router,
        {
            "sensitive_handoff": "sensitive_handoff",
            "post_context": "post_context",
        },
    )

    workflow.add_conditional_edges(
        "post_context",
        _route_after_post_context,
        {
            "fast_rag": "fast_rag",
            "react_loop": "react_loop",
        },
    )

    workflow.add_edge("react_loop", "evaluator")
    workflow.add_conditional_edges(
        "evaluator",
        _route_after_evaluator,
        {
            "react_loop": "react_loop",
            "finalize_react": "finalize_react",
        },
    )

    workflow.add_edge("sensitive_handoff", END)
    workflow.add_edge("fast_rag", END)
    workflow.add_edge("finalize_react", END)

    return workflow.compile(checkpointer=get_checkpointer())


compiled_agent_graph = build_agent_graph()


async def run_agent_turn(
    db: AsyncSession,
    *,
    session_id: str,
    user_id: str,
    user_message: str,
    emit: Callable[[str, dict[str, Any]], Awaitable[None]] | None = None,
) -> AgentState:
    initial_state: AgentState = {
        "session_id": session_id,
        "user_id": user_id,
        "user_message": user_message,
        "tool_logs": [],
        "rag_chunks": [],
        "structured_card": None,
        "hitl_suspended": False,
        "approval_id": None,
        "eval_retries": 0,
        "eval_feedback": "",
        "thought_steps": [],
    }
    config = {
        "configurable": {
            "thread_id": session_id,
            "db": db,
            "emit": emit,
        }
    }
    result = await compiled_agent_graph.ainvoke(initial_state, config=config)
    return result

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.llm_gateway import get_model_gateway
from app.database import AsyncSessionLocal
from app.models.memory import SessionSummary
from app.models.session import ChatMessage


async def load_short_term_window(
    db: AsyncSession, session_id: str
) -> tuple[list[BaseMessage], str, int]:
    """Load recent sliding-window messages + compressed summary of older turns.
    Returns (lc_messages, summary_text, estimated_saved_tokens).
    """
    settings = get_settings()
    msg_res = await db.execute(
        select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.id)
    )
    all_msgs = list(msg_res.scalars().all())

    sum_res = await db.execute(select(SessionSummary).where(SessionSummary.session_id == session_id))
    summary_row = sum_res.scalar_one_or_none()
    summary_text = summary_row.summary_text if summary_row else ""
    saved_tokens = (summary_row.saved_chars_est // 2) if summary_row else 0

    window = all_msgs[-settings.sliding_window_turns :] if all_msgs else []
    lc_msgs: list[BaseMessage] = []
    if summary_text:
        lc_msgs.append(SystemMessage(content=f"【早期对话自动压缩摘要】：{summary_text}"))

    for m in window:
        if m.role == "user":
            lc_msgs.append(HumanMessage(content=m.content))
        elif m.role in ("assistant", "agent"):
            lc_msgs.append(AIMessage(content=m.content))
    return lc_msgs, summary_text, saved_tokens


async def compress_short_term_history_async(session_id: str) -> dict[str, Any]:
    """Background post-reply task: compress older turns beyond sliding window into SessionSummary."""
    settings = get_settings()
    async with AsyncSessionLocal() as db:
        msg_res = await db.execute(
            select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.id)
        )
        all_msgs = list(msg_res.scalars().all())
        if len(all_msgs) <= settings.sliding_window_turns:
            return {"compressed": False}

        older_msgs = all_msgs[: -settings.sliding_window_turns]
        sum_res = await db.execute(select(SessionSummary).where(SessionSummary.session_id == session_id))
        summary_row = sum_res.scalar_one_or_none()
        last_covered_id = summary_row.covered_until_msg_id if summary_row else 0

        uncovered = [m for m in older_msgs if m.id > last_covered_id]
        raw_chars = sum(len(m.content) for m in uncovered)
        if not uncovered or (raw_chars < 300 and len(uncovered) < 4):
            return {"compressed": False}

        dialogue_lines = "\n".join(f"{m.role}: {m.content}" for m in uncovered)
        prev_sum = summary_row.summary_text if summary_row else "（无）"

        gw = get_model_gateway()
        resp, _ = await gw.ainvoke_messages(
            [
                SystemMessage(
                    content="请将客服历史对话增量压缩为不超过150字的关键业务摘要（保留已提及的订单号、工单号、核心诉求与结论）。"
                ),
                HumanMessage(content=f"原摘要：{prev_sum}\n\n新增待压缩对话：\n{dialogue_lines}"),
            ],
            tier="fast",
        )
        new_summary = str(resp.content).strip()
        saved_est = max(0, (summary_row.saved_chars_est if summary_row else 0) + raw_chars - len(new_summary))

        if summary_row is None:
            db.add(
                SessionSummary(
                    session_id=session_id,
                    summary_text=new_summary,
                    covered_until_msg_id=uncovered[-1].id,
                    saved_chars_est=saved_est,
                )
            )
        else:
            summary_row.summary_text = new_summary
            summary_row.covered_until_msg_id = uncovered[-1].id
            summary_row.saved_chars_est = saved_est
            summary_row.updated_at = datetime.now(timezone.utc)
        await db.commit()
        return {"compressed": True, "summary_len": len(new_summary)}

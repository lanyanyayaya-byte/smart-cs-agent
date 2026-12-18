from __future__ import annotations

from datetime import datetime, timezone
from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.llm_gateway import get_model_gateway
from app.database import AsyncSessionLocal
from app.models.memory import UserMemory
from app.prompts import MEMORY_EXTRACT_SYSTEM_PROMPT
from app.schemas.chat import MemoryExtractOutput


async def load_user_long_term_memories(db: AsyncSession, user_id: str) -> list[dict[str, str | int]]:
    res = await db.execute(select(UserMemory).where(UserMemory.user_id == user_id).order_by(UserMemory.id))
    return [
        {"id": m.id, "category": m.category, "fact_text": m.fact_text}
        for m in res.scalars().all()
    ]


async def extract_and_update_long_term_memory_async(
    *,
    session_id: str,
    user_id: str,
    user_message: str,
    assistant_reply: str,
) -> int:
    """Non-blocking background pipeline: extract durable user facts and ADD / UPDATE / DELETE in DB."""
    if len(user_message.strip()) < 6:
        return 0

    async with AsyncSessionLocal() as db:
        existing = await load_user_long_term_memories(db, user_id)
        existing_str = (
            "\n".join(f"[id={m['id']}] ({m['category']}) {m['fact_text']}" for m in existing)
            if existing
            else "（暂无已有记忆）"
        )

        gw = get_model_gateway()
        try:
            parsed, _ = await gw.ainvoke_structured(
                [
                    SystemMessage(content=MEMORY_EXTRACT_SYSTEM_PROMPT),
                    HumanMessage(
                        content=(
                            f"【已有长期记忆】:\n{existing_str}\n\n"
                            f"【本轮对话】:\n用户: {user_message}\n客服: {assistant_reply}"
                        )
                    ),
                ],
                MemoryExtractOutput,
                tier="fast",
            )
        except Exception:
            return 0

        applied = 0
        for op in parsed.operations:
            if op.action == "ADD" and op.fact_text.strip():
                if any(op.fact_text.strip() == str(m["fact_text"]).strip() for m in existing):
                    continue
                db.add(
                    UserMemory(
                        user_id=user_id,
                        category=op.category or "preference",
                        fact_text=op.fact_text.strip(),
                        source_session_id=session_id,
                    )
                )
                applied += 1
            elif op.action == "UPDATE" and op.memory_id and op.fact_text.strip():
                res = await db.execute(
                    select(UserMemory).where(UserMemory.id == op.memory_id, UserMemory.user_id == user_id)
                )
                row = res.scalar_one_or_none()
                if row:
                    row.fact_text = op.fact_text.strip()
                    row.category = op.category or row.category
                    row.updated_at = datetime.now(timezone.utc)
                    applied += 1
            elif op.action == "DELETE" and op.memory_id:
                res = await db.execute(
                    select(UserMemory).where(UserMemory.id == op.memory_id, UserMemory.user_id == user_id)
                )
                row = res.scalar_one_or_none()
                if row:
                    await db.delete(row)
                    applied += 1

        if applied > 0:
            await db.commit()
        return applied

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.exceptions import ResourceNotFoundError
from app.models.knowledge import KbDocument, SystemSetting
from app.models.memory import UserMemory
from app.prompts import DEFAULT_INTENT_PROMPTS
from app.rag.ingestion import ingest_document_into_db


async def get_rag_threshold(db: AsyncSession) -> float:
    res = await db.execute(select(SystemSetting).where(SystemSetting.key == "rag_score_threshold"))
    row = res.scalar_one_or_none()
    if row and "threshold" in row.value_json:
        return float(row.value_json["threshold"])
    return get_settings().rag_score_threshold


async def set_rag_threshold(db: AsyncSession, threshold: float) -> float:
    res = await db.execute(select(SystemSetting).where(SystemSetting.key == "rag_score_threshold"))
    row = res.scalar_one_or_none()
    if row is None:
        row = SystemSetting(key="rag_score_threshold", value_json={"threshold": threshold})
        db.add(row)
    else:
        row.value_json = {"threshold": threshold}
        row.updated_at = datetime.now(timezone.utc)
    await db.flush()
    return threshold


async def get_intent_prompts(db: AsyncSession) -> dict[str, str]:
    res = await db.execute(select(SystemSetting).where(SystemSetting.key == "intent_prompts"))
    row = res.scalar_one_or_none()
    merged = dict(DEFAULT_INTENT_PROMPTS)
    if row and isinstance(row.value_json, dict):
        merged.update({k: str(v) for k, v in row.value_json.items()})
    return merged


async def update_intent_prompt(db: AsyncSession, intent_key: str, prompt_text: str) -> dict[str, str]:
    current = await get_intent_prompts(db)
    current[intent_key] = prompt_text
    res = await db.execute(select(SystemSetting).where(SystemSetting.key == "intent_prompts"))
    row = res.scalar_one_or_none()
    if row is None:
        db.add(SystemSetting(key="intent_prompts", value_json=current))
    else:
        row.value_json = current
        row.updated_at = datetime.now(timezone.utc)
    await db.flush()
    return current


async def list_kb_documents(db: AsyncSession) -> list[dict[str, Any]]:
    res = await db.execute(select(KbDocument).order_by(desc(KbDocument.created_at)))
    return [
        {
            "id": d.id,
            "filename": d.filename,
            "title": d.title,
            "category": d.category,
            "chunk_count": d.chunk_count,
            "status": d.status,
            "created_at": d.created_at.isoformat(),
        }
        for d in res.scalars().all()
    ]


async def upload_kb_document(
    db: AsyncSession, *, filename: str, title: str, category: str, content: str
) -> dict[str, Any]:
    doc = await ingest_document_into_db(
        db, filename=filename, title=title, category=category, content=content
    )
    return {
        "id": doc.id,
        "filename": doc.filename,
        "title": doc.title,
        "category": doc.category,
        "chunk_count": doc.chunk_count,
        "status": doc.status,
        "created_at": doc.created_at.isoformat(),
    }


async def delete_kb_document(db: AsyncSession, doc_id: str) -> None:
    res = await db.execute(select(KbDocument).where(KbDocument.id == doc_id))
    doc = res.scalar_one_or_none()
    if doc is None:
        raise ResourceNotFoundError(f"文档 {doc_id} 不存在")
    await db.delete(doc)
    await db.flush()


async def list_user_memories_admin(db: AsyncSession, user_id: str | None = None) -> list[dict[str, Any]]:
    stmt = select(UserMemory).order_by(desc(UserMemory.updated_at))
    if user_id:
        stmt = stmt.where(UserMemory.user_id == user_id)
    res = await db.execute(stmt)
    return [
        {
            "id": m.id,
            "user_id": m.user_id,
            "category": m.category,
            "fact_text": m.fact_text,
            "source_session_id": m.source_session_id,
            "updated_at": m.updated_at.isoformat(),
        }
        for m in res.scalars().all()
    ]


async def create_user_memory_admin(
    db: AsyncSession, *, user_id: str, category: str, fact_text: str
) -> dict[str, Any]:
    mem = UserMemory(user_id=user_id, category=category, fact_text=fact_text, source_session_id="backoffice_manual")
    db.add(mem)
    await db.flush()
    return {
        "id": mem.id,
        "user_id": mem.user_id,
        "category": mem.category,
        "fact_text": mem.fact_text,
        "source_session_id": mem.source_session_id,
        "updated_at": mem.updated_at.isoformat(),
    }


async def update_user_memory_admin(
    db: AsyncSession, memory_id: int, *, category: str, fact_text: str
) -> dict[str, Any]:
    res = await db.execute(select(UserMemory).where(UserMemory.id == memory_id))
    mem = res.scalar_one_or_none()
    if mem is None:
        raise ResourceNotFoundError(f"记忆记录 #{memory_id} 不存在")
    mem.category = category
    mem.fact_text = fact_text
    mem.updated_at = datetime.now(timezone.utc)
    await db.flush()
    return {
        "id": mem.id,
        "user_id": mem.user_id,
        "category": mem.category,
        "fact_text": mem.fact_text,
        "source_session_id": mem.source_session_id,
        "updated_at": mem.updated_at.isoformat(),
    }


async def delete_user_memory_admin(db: AsyncSession, memory_id: int) -> None:
    res = await db.execute(select(UserMemory).where(UserMemory.id == memory_id))
    mem = res.scalar_one_or_none()
    if mem is None:
        raise ResourceNotFoundError(f"记忆记录 #{memory_id} 不存在")
    await db.delete(mem)
    await db.flush()

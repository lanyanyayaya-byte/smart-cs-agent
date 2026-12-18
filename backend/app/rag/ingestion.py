from __future__ import annotations

import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.llm_gateway import get_model_gateway
from app.models.knowledge import KbChunk, KbDocument


def split_into_chunks(text: str, chunk_size: int = 340, overlap: int = 60) -> list[str]:
    paragraphs = [p.strip() for p in text.replace("\r\n", "\n").split("\n\n") if p.strip()]
    chunks: list[str] = []
    buf = ""

    for para in paragraphs:
        if len(buf) + len(para) + 2 <= chunk_size:
            buf = f"{buf}\n{para}".strip() if buf else para
        else:
            if buf:
                chunks.append(buf)
                tail = buf[-overlap:] if len(buf) > overlap else buf
                buf = f"{tail}\n{para}" if len(para) < chunk_size else ""
            if len(para) >= chunk_size:
                step = max(100, chunk_size - overlap)
                for i in range(0, len(para), step):
                    piece = para[i : i + chunk_size].strip()
                    if piece:
                        chunks.append(piece)
                buf = ""
    if buf.strip():
        chunks.append(buf.strip())
    return chunks or [text[:chunk_size]]


async def ingest_document_into_db(
    db: AsyncSession,
    *,
    filename: str,
    title: str,
    category: str,
    content: str,
) -> KbDocument:
    # Replace existing document with same filename to keep seeding/re-uploading idempotent
    existing = await db.execute(select(KbDocument).where(KbDocument.filename == filename))
    old_doc = existing.scalar_one_or_none()
    if old_doc is not None:
        await db.delete(old_doc)
        await db.flush()

    chunks_text = split_into_chunks(content)
    embeddings = await get_model_gateway().embed_texts(chunks_text)

    doc_id = f"doc_{uuid.uuid4().hex[:8]}"
    doc = KbDocument(
        id=doc_id,
        filename=filename,
        title=title,
        category=category,
        raw_content=content,
        chunk_count=len(chunks_text),
        status="ready",
    )
    db.add(doc)
    await db.flush()

    for idx, (c_text, emb) in enumerate(zip(chunks_text, embeddings)):
        db.add(
            KbChunk(
                document_id=doc_id,
                filename=filename,
                chunk_index=idx,
                content=c_text,
                embedding=emb,
            )
        )
    await db.flush()
    return doc

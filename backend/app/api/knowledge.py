from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.rag.reranker import run_hybrid_rag_pipeline
from app.schemas.knowledge import (
    DocumentUploadRequest,
    KbSearchRequest,
    PromptTemplateUpdateRequest,
    ThresholdUpdateRequest,
    UserMemoryCreateRequest,
    UserMemoryUpdateRequest,
)
from app.services.knowledge import (
    create_user_memory_admin,
    delete_kb_document,
    delete_user_memory_admin,
    get_intent_prompts,
    get_rag_threshold,
    list_kb_documents,
    list_user_memories_admin,
    set_rag_threshold,
    update_intent_prompt,
    update_user_memory_admin,
    upload_kb_document,
)

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


@router.get("/docs")
async def get_documents(db: AsyncSession = Depends(get_db)):
    docs = await list_kb_documents(db)
    threshold = await get_rag_threshold(db)
    return {"documents": docs, "threshold": threshold}


@router.post("/docs")
async def upload_document(req: DocumentUploadRequest, db: AsyncSession = Depends(get_db)):
    doc = await upload_kb_document(
        db,
        filename=req.filename,
        title=req.title,
        category=req.category,
        content=req.content,
    )
    return {"document": doc}


@router.delete("/docs/{doc_id}")
async def remove_document(doc_id: str, db: AsyncSession = Depends(get_db)):
    await delete_kb_document(db, doc_id)
    return {"ok": True}


@router.put("/threshold")
async def update_threshold(req: ThresholdUpdateRequest, db: AsyncSession = Depends(get_db)):
    new_val = await set_rag_threshold(db, req.threshold)
    return {"threshold": new_val}


@router.post("/search")
async def search_knowledge_self_service(req: KbSearchRequest, db: AsyncSession = Depends(get_db)):
    threshold = await get_rag_threshold(db)
    res = await run_hybrid_rag_pipeline(
        db, req.query, threshold=threshold, top_k=req.top_k, rewrite=False
    )
    return {
        "query": req.query,
        "top_score": res.top_score,
        "threshold": res.threshold,
        "passed_threshold": res.passed_threshold,
        "results": res.chunks,
    }


@router.get("/memories")
async def get_all_memories(user_id: str | None = None, db: AsyncSession = Depends(get_db)):
    rows = await list_user_memories_admin(db, user_id=user_id)
    return {"memories": rows}


@router.post("/memories")
async def create_memory(req: UserMemoryCreateRequest, db: AsyncSession = Depends(get_db)):
    row = await create_user_memory_admin(
        db, user_id=req.user_id, category=req.category, fact_text=req.fact_text
    )
    return {"memory": row}


@router.put("/memories/{memory_id}")
async def edit_memory(
    memory_id: int, req: UserMemoryUpdateRequest, db: AsyncSession = Depends(get_db)
):
    row = await update_user_memory_admin(
        db, memory_id, category=req.category, fact_text=req.fact_text
    )
    return {"memory": row}


@router.delete("/memories/{memory_id}")
async def remove_memory(memory_id: int, db: AsyncSession = Depends(get_db)):
    await delete_user_memory_admin(db, memory_id)
    return {"ok": True}


@router.get("/prompts")
async def get_prompts(db: AsyncSession = Depends(get_db)):
    prompts = await get_intent_prompts(db)
    return {"prompts": prompts}


@router.put("/prompts")
async def edit_prompt(req: PromptTemplateUpdateRequest, db: AsyncSession = Depends(get_db)):
    prompts = await update_intent_prompt(db, req.intent_key, req.prompt_text)
    return {"prompts": prompts}

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.llm_gateway import get_model_gateway
from app.core.tracing import get_current_trace, trace_span
from app.rag.retriever import dual_channel_retrieve, rewrite_query_for_rag


@dataclass
class HybridRagResult:
    original_query: str
    rewritten_query: str
    chunks: list[dict[str, Any]]
    top_score: float
    threshold: float
    passed_threshold: bool


async def run_hybrid_rag_pipeline(
    db: AsyncSession,
    query: str,
    *,
    threshold: float,
    top_k: int = 3,
    rewrite: bool = True,
) -> HybridRagResult:
    """Full Hybrid RAG pipeline: Query Rewrite -> Vector + BM25 -> RRF + Cross-Encoder Rerank -> Threshold Cutoff."""
    rewritten = query
    if rewrite:
        async with trace_span("rag.query_rewrite") as sp:
            rewritten, model_used, fb_from = await rewrite_query_for_rag(query)
            sp.model_used = model_used
            sp.fallback_from = fb_from
            sp.detail = {"original": query, "rewritten": rewritten}

    async with trace_span("rag.hybrid_retrieve_and_rrf", model_used="BAAI/bge-m3 + BM25") as sp:
        candidates = await dual_channel_retrieve(db, rewritten, top_k=max(6, top_k * 2))
        sp.detail = {"candidate_count": len(candidates)}

    if not candidates:
        return HybridRagResult(
            original_query=query,
            rewritten_query=rewritten,
            chunks=[],
            top_score=0.0,
            threshold=threshold,
            passed_threshold=False,
        )

    async with trace_span("rag.rerank_and_threshold_gate", model_used="BAAI/bge-reranker-v2-m3") as sp:
        gw = get_model_gateway()
        rerank_pairs = await gw.rerank_texts(rewritten, [c["content"] for c in candidates])
        rerank_map = {idx: score for idx, score in rerank_pairs}

        for idx, cand in enumerate(candidates):
            ce_score = float(rerank_map.get(idx, 0.0))
            v_score = cand["vector_score"]
            b_score = cand["bm25_score"]
            # Calibrated hybrid confidence in [0, 1] combining dense bge-m3, cross-encoder reranker, and lexical overlap
            fused = 0.52 * v_score + 0.33 * ce_score + 0.15 * (0.5 * b_score + 0.5 * cand["rrf_norm"])
            if ce_score < 0.015 and v_score < 0.46:
                fused *= 0.55
            cand["rerank_score"] = round(ce_score, 4)
            cand["final_score"] = round(min(0.99, fused), 4)

        candidates.sort(key=lambda c: c["final_score"], reverse=True)
        top_score = candidates[0]["final_score"]
        passed = top_score >= threshold
        valid_chunks = [c for c in candidates[:top_k] if c["final_score"] >= threshold] if passed else []

        if not passed:
            sp.status = "warn"
        sp.detail = {
            "top_vector": candidates[0]["vector_score"],
            "top_bm25": candidates[0]["bm25_score"],
            "top_cross_encoder": candidates[0]["rerank_score"],
            "top_final_score": top_score,
            "threshold": threshold,
            "passed_threshold": passed,
            "uploaded_chunk_count": len(valid_chunks),
        }

        trace_ctx = get_current_trace()
        if trace_ctx is not None:
            trace_ctx.rag_top_score = top_score
            trace_ctx.rag_cutoff = not passed

    return HybridRagResult(
        original_query=query,
        rewritten_query=rewritten,
        chunks=valid_chunks,
        top_score=top_score,
        threshold=threshold,
        passed_threshold=passed,
    )

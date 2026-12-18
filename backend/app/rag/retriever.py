from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

import numpy as np
from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.llm_gateway import get_model_gateway
from app.models.knowledge import KbChunk
from app.prompts import RAG_REWRITE_PROMPT


def tokenize_for_bm25(text: str) -> list[str]:
    """Lightweight mixed Chinese character + bigram + English/number tokenizer for zero-dependency BM25."""
    lowered = text.lower()
    alnum_tokens = re.findall(r"[a-z0-9_.-]+", lowered)
    cjk_chars = re.findall(r"[\u4e00-\u9fff]", lowered)
    cjk_bigrams = [cjk_chars[i] + cjk_chars[i + 1] for i in range(len(cjk_chars) - 1)]
    return alnum_tokens + cjk_chars + cjk_bigrams


async def rewrite_query_for_rag(query: str) -> tuple[str, str, str | None]:
    """Returns (rewritten_query, model_used, fallback_from)."""
    if len(query.strip()) <= 6:
        return query.strip(), "passthrough", None
    gw = get_model_gateway()
    msg, meta = await gw.ainvoke_messages(
        [
            SystemMessage(content=RAG_REWRITE_PROMPT),
            HumanMessage(content=f"原始提问：{query}"),
        ],
        tier="fast",
    )
    rewritten = str(msg.content).strip().splitlines()[0].strip(" \"'“”")
    return (rewritten or query), meta.model_used, meta.fallback_from


async def dual_channel_retrieve(
    db: AsyncSession, query: str, top_k: int = 8
) -> list[dict[str, Any]]:
    """Parallel dense vector cosine search (bge-m3) + BM25 lexical search."""
    res = await db.execute(select(KbChunk))
    chunks = list(res.scalars().all())
    if not chunks:
        return []

    gw = get_model_gateway()
    q_embs = await gw.embed_texts([query])
    q_vec = np.asarray(q_embs[0], dtype=np.float32)
    q_norm = float(np.linalg.norm(q_vec)) or 1.0
    q_vec = q_vec / q_norm

    # 1. Vector similarity scores
    vec_scores: list[float] = []
    for ch in chunks:
        if ch.embedding:
            c_vec = np.asarray(ch.embedding, dtype=np.float32)
            c_norm = float(np.linalg.norm(c_vec)) or 1.0
            sim = float(np.dot(q_vec, c_vec / c_norm))
            vec_scores.append(max(0.0, sim))
        else:
            vec_scores.append(0.0)

    # 2. BM25 lexical scores
    corpus_tokens = [tokenize_for_bm25(ch.content) for ch in chunks]
    q_tokens = tokenize_for_bm25(query)
    n_docs = len(chunks)
    avgdl = sum(len(toks) for toks in corpus_tokens) / max(1, n_docs)

    df: Counter[str] = Counter()
    for toks in corpus_tokens:
        for term in set(toks):
            df[term] += 1

    k1, b = 1.5, 0.75
    raw_bm25: list[float] = []
    for toks in corpus_tokens:
        tf = Counter(toks)
        dl = len(toks) or 1
        score = 0.0
        for term in q_tokens:
            if term not in tf:
                continue
            idf = math.log(1.0 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
            freq = tf[term]
            denom = freq + k1 * (1.0 - b + b * dl / max(1.0, avgdl))
            score += idf * (freq * (k1 + 1.0)) / denom
        raw_bm25.append(score)

    max_bm25 = max(raw_bm25) if raw_bm25 else 0.0
    norm_bm25 = [round(s / max_bm25, 4) if max_bm25 > 0 else 0.0 for s in raw_bm25]

    vec_ranked = sorted(range(n_docs), key=lambda i: vec_scores[i], reverse=True)
    bm25_ranked = sorted(range(n_docs), key=lambda i: raw_bm25[i], reverse=True)

    vec_rank_map = {idx: rank + 1 for rank, idx in enumerate(vec_ranked)}
    bm25_rank_map = {idx: rank + 1 for rank, idx in enumerate(bm25_ranked)}

    candidates: list[dict[str, Any]] = []
    rrf_k = 60.0
    max_possible_rrf = 2.0 / (rrf_k + 1.0)

    for idx, ch in enumerate(chunks):
        raw_rrf = 1.0 / (rrf_k + vec_rank_map[idx]) + 1.0 / (rrf_k + bm25_rank_map[idx])
        rrf_norm = raw_rrf / max_possible_rrf
        candidates.append(
            {
                "chunk_id": ch.id,
                "document_id": ch.document_id,
                "filename": ch.filename,
                "chunk_index": ch.chunk_index,
                "content": ch.content,
                "vector_score": round(vec_scores[idx], 4),
                "bm25_score": round(norm_bm25[idx], 4),
                "rrf_norm": round(rrf_norm, 4),
            }
        )

    candidates.sort(key=lambda x: (x["rrf_norm"], x["vector_score"]), reverse=True)
    return candidates[:top_k]

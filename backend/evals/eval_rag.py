from __future__ import annotations

import asyncio
import json
from pathlib import Path

from app.database import AsyncSessionLocal, init_db
from app.rag.reranker import run_hybrid_rag_pipeline
from app.services.knowledge import get_rag_threshold
from app.services.seed import seed_database_if_empty

DATASET = Path(__file__).parent / "datasets" / "rag.jsonl"
RESULTS = Path(__file__).parent / "results" / "rag_eval_report.json"


async def run_eval() -> dict:
    await init_db()
    samples = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
    passed = 0
    details = []

    async with AsyncSessionLocal() as db:
        await seed_database_if_empty(db)
        threshold = await get_rag_threshold(db)
        for s in samples:
            res = await run_hybrid_rag_pipeline(db, s["query"], threshold=threshold, top_k=3)
            actual_cutoff = not res.passed_threshold
            hit_doc = res.chunks[0]["filename"] if res.chunks else None
            ok = (actual_cutoff == s["expect_cutoff"]) and (
                s["expect_cutoff"] or any(c["filename"] == s["expected_doc"] for c in res.chunks)
            )
            if ok:
                passed += 1
            details.append(
                {
                    "query": s["query"],
                    "top_score": res.top_score,
                    "actual_cutoff": actual_cutoff,
                    "top_doc": hit_doc,
                    "passed": ok,
                }
            )

    report = {"total": len(samples), "passed": passed, "accuracy": round(passed / max(1, len(samples)), 4), "details": details}
    RESULTS.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    asyncio.run(run_eval())

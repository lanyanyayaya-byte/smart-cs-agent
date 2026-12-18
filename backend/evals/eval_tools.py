from __future__ import annotations

import asyncio
import json
from pathlib import Path

from app.database import AsyncSessionLocal, init_db
from app.services.seed import seed_database_if_empty
from app.tools.executor import execute_tool_safely
from app.tools.registry import ToolExecutionContext

DATASET = Path(__file__).parent / "datasets" / "tool_calling.jsonl"
RESULTS = Path(__file__).parent / "results" / "tools_eval_report.json"


async def run_eval() -> dict:
    await init_db()
    samples = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
    passed = 0
    details = []

    async with AsyncSessionLocal() as db:
        await seed_database_if_empty(db)
        for s in samples:
            ctx = ToolExecutionContext(db=db, user_id=s["user_id"], session_id="eval_tool_sess", rag_threshold=0.45)
            res = await execute_tool_safely(ctx, s["tool"], s["args"])
            ok = bool(res.get("ok")) == s["expect_ok"]
            if ok:
                passed += 1
            details.append({"tool": s["tool"], "args": s["args"], "actual_ok": res.get("ok"), "passed": ok})

    report = {"total": len(samples), "passed": passed, "accuracy": round(passed / max(1, len(samples)), 4), "details": details}
    RESULTS.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    asyncio.run(run_eval())

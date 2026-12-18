from __future__ import annotations

import asyncio
import json
from pathlib import Path
from app.agent.router import intent_router_node

DATASET = Path(__file__).parent / "datasets" / "intent.jsonl"
RESULTS = Path(__file__).parent / "results" / "intent_eval_report.json"


async def run_eval() -> dict:
    samples = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
    passed = 0
    details = []
    for s in samples:
        out = await intent_router_node(
            {"session_id": "eval_s", "user_id": "user_001", "user_message": s["message"], "history_preview": []},
            {"configurable": {}},
        )
        ok = (bool(out["sensitive_risk"]) == s["expect_risk"]) and (
            s["expect_risk"] or bool(out["need_tools"]) == s["expect_tools"]
        )
        if ok:
            passed += 1
        details.append({"message": s["message"], "predicted_intent": out["intent"], "need_tools": out["need_tools"], "risk": out["sensitive_risk"], "passed": ok})

    report = {"total": len(samples), "passed": passed, "accuracy": round(passed / max(1, len(samples)), 4), "details": details}
    RESULTS.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    asyncio.run(run_eval())

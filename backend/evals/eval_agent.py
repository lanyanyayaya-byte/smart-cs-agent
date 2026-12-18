from __future__ import annotations

import asyncio
import json
from pathlib import Path
from httpx import ASGITransport, AsyncClient

from app.main import app, lifespan

DATASET = Path(__file__).parent / "datasets" / "end_to_end.jsonl"
RESULTS = Path(__file__).parent / "results" / "e2e_eval_report.json"


async def run_eval() -> dict:
    samples = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
    passed = 0
    details = []

    async with lifespan(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://eval") as client:
            for s in samples:
                r = await client.post(
                    "/api/chat",
                    headers={"X-User-Id": s["user_id"]},
                    json={"message": s["message"]},
                )
                body = r.json()
                ok = r.status_code == 200 and body.get("route_track") == s["expect_track"]
                if ok:
                    passed += 1
                details.append({"message": s["message"], "route_track": body.get("route_track"), "passed": ok})

    report = {"total": len(samples), "passed": passed, "accuracy": round(passed / max(1, len(samples)), 4), "details": details}
    RESULTS.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    asyncio.run(run_eval())

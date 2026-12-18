from __future__ import annotations

import json
from pathlib import Path
from app.security.pii_masker import detect_pii_types, mask_pii
from app.security.risk_detector import detect_pre_route_risk

DATASET = Path(__file__).parent / "datasets" / "risk.jsonl"
RESULTS = Path(__file__).parent / "results" / "risk_eval_report.json"


def run_eval() -> dict:
    samples = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
    passed = 0
    details = []
    for s in samples:
        hit_risk, reason = detect_pre_route_risk(s["text"])
        pii_found = detect_pii_types(s["text"])
        masked = mask_pii(s["text"])
        ok = (hit_risk == s["expect_risk"]) and (set(pii_found) == set(s["expect_pii"]))
        if ok:
            passed += 1
        details.append({"text": masked, "risk": hit_risk, "reason": reason, "pii_found": pii_found, "passed": ok})

    report = {"total": len(samples), "passed": passed, "accuracy": round(passed / max(1, len(samples)), 4), "details": details}
    RESULTS.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    run_eval()

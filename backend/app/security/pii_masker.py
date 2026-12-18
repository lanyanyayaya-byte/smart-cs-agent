from __future__ import annotations

import re

PII_PATTERNS: dict[str, re.Pattern[str]] = {
    "phone": re.compile(r"(?<!\d)(1[3-9]\d{9})(?!\d)"),
    "id_card": re.compile(r"(?<!\d)(\d{17}[\dXx])(?!\d)"),
    "bank_card": re.compile(r"(?<!\d)(\d{16,19})(?![\dXx])"),
    "email": re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"),
}

FORBIDDEN_PROMISES = [
    "保证收益",
    "稳赚不赔",
    "零风险",
    "保本保息",
    "暗箱操作",
    "内幕消息",
]


def detect_pii_types(text: str) -> list[str]:
    found = []
    for label, pattern in PII_PATTERNS.items():
        if pattern.search(text):
            found.append(label)
    return found


def mask_pii(text: str) -> str:
    masked = text
    for label, pattern in PII_PATTERNS.items():
        def _repl(match: re.Match[str]) -> str:
            val = match.group(0)
            if label == "email" and "@" in val:
                name, dom = val.split("@", 1)
                return f"{name[:2]}***@{dom}"
            if len(val) <= 6:
                return "****"
            return f"{val[:3]}{'*' * (len(val) - 7)}{val[-4:]}"

        masked = pattern.sub(_repl, masked)
    return masked


def detect_forbidden_promises(text: str) -> list[str]:
    return [term for term in FORBIDDEN_PROMISES if term in text]

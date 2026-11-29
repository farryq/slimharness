"""Deterministic verifier for method-card-distiller (V2/V3 low-signal circuit breaker + grounded sections)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REQUIRED_SECTIONS = ("Applicability", "Core Procedure", "Failure Modes", "Evidence Index")


def main() -> int:
    cwd = Path.cwd()
    claims_path = cwd / "claims.jsonl"
    card_path = cwd / "METHOD_CARD.md"

    if not claims_path.exists():
        print("FAIL: claims.jsonl not found (method-card-distiller requires upstream claim-verifier)", file=sys.stderr)
        return 1

    high_signal_ids: list[str] = []
    for line in claims_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("evidence_tier") in {"V2", "V3"} and obj.get("claim_id"):
            high_signal_ids.append(str(obj["claim_id"]))

    if not high_signal_ids:
        print(
            "FAIL: LOW_SIGNAL_REJECTED — claims.jsonl has no V2/V3 verified claims; refusing to pollute method library",
            file=sys.stderr,
        )
        return 1

    if not card_path.exists():
        print("FAIL: METHOD_CARD.md not found", file=sys.stderr)
        return 1

    text = card_path.read_text(encoding="utf-8")
    errors: list[str] = []
    if not re.search(r"^#\s+\S+", text, re.MULTILINE):
        errors.append("METHOD_CARD.md must include a level-1 '# Title'")

    for sec in REQUIRED_SECTIONS:
        match = re.search(rf"^##\s+{re.escape(sec)}\s*$", text, re.MULTILINE)
        if not match:
            errors.append(f"Missing standalone section heading '## {sec}'")
            continue
        rest = text[match.end() :]
        next_h = re.search(r"^##\s+", rest, re.MULTILINE)
        body = rest[: next_h.start()] if next_h else rest
        non_empty = [ln.strip() for ln in body.splitlines() if ln.strip()]
        if not non_empty:
            errors.append(f"Section '## {sec}' has no content")

    if not any(cid in text for cid in high_signal_ids):
        errors.append(f"METHOD_CARD.md must cite at least one V2/V3 claim_id from claims.jsonl ({high_signal_ids})")

    if errors:
        print("FAIL: method-card-distiller verification failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"PASS: METHOD_CARD.md distilled from {len(high_signal_ids)} V2/V3 verified claim(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

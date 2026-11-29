"""Deterministic verifier for failure-memory-ledger (deduplication + anti-fake-consumption integrity)."""
from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> int:
    cwd = Path.cwd()
    ledger_path = cwd / "failure_memory.jsonl"
    if not ledger_path.exists():
        print("FAIL: failure_memory.jsonl not found", file=sys.stderr)
        return 1

    lines = [ln.strip() for ln in ledger_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        print("FAIL: failure_memory.jsonl is empty", file=sys.stderr)
        return 1

    seen_ids: set[str] = set()
    errors: list[str] = []

    for idx, line in enumerate(lines, start=1):
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"line {idx}: invalid JSON ({exc})")
            continue

        if not isinstance(obj, dict):
            errors.append(f"line {idx}: entry must be a JSON object")
            continue

        fid = obj.get("failure_id", "")
        if not isinstance(fid, str) or not fid.strip():
            errors.append(f"line {idx}: missing non-empty 'failure_id'")
        elif fid in seen_ids:
            errors.append(f"line {idx}: duplicate failure_id '{fid}'")
        else:
            seen_ids.add(fid)

        for field in ("root_cause", "reproduction_trigger", "avoidance_rule"):
            val = obj.get(field, "")
            if not isinstance(val, str) or not val.strip():
                errors.append(f"line {idx} ({fid}): missing non-empty '{field}'")

        consumed_by = obj.get("consumed_by")
        if not isinstance(consumed_by, list) or not all(isinstance(x, str) and x.strip() for x in consumed_by):
            errors.append(f"line {idx} ({fid}): 'consumed_by' must be a list of non-empty strings")
            consumed_by = []

        improved = obj.get("verified_improvement")
        if not isinstance(improved, bool):
            errors.append(f"line {idx} ({fid}): 'verified_improvement' must be a boolean")
        elif improved is True and len(consumed_by) == 0:
            errors.append(
                f"line {idx} ({fid}): anti-fake-consumption violation — verified_improvement=true requires non-empty 'consumed_by'"
            )

    if errors:
        print("FAIL: failure-memory-ledger verification failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"PASS: failure-memory-ledger verified {len(lines)} unique failure record(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

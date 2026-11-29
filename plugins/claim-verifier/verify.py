"""Deterministic local verifier for claim-verifier (anti-self-certification + verbatim evidence grounding)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

VALID_TIERS = {"V0", "V1", "V2", "V3"}


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def main() -> int:
    cwd = Path.cwd().resolve()
    claims_path = cwd / "claims.jsonl"
    if not claims_path.exists():
        print("FAIL: claims.jsonl not found", file=sys.stderr)
        return 1

    lines = [ln.strip() for ln in claims_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        print("FAIL: claims.jsonl is empty", file=sys.stderr)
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

        cid = obj.get("claim_id", "")
        if not isinstance(cid, str) or not cid.strip():
            errors.append(f"line {idx}: missing non-empty 'claim_id'")
        elif cid in seen_ids:
            errors.append(f"line {idx}: duplicate claim_id '{cid}'")
        else:
            seen_ids.add(cid)

        stmt = obj.get("statement", "")
        if not isinstance(stmt, str) or not stmt.strip():
            errors.append(f"line {idx}: missing non-empty 'statement'")

        tier = obj.get("evidence_tier", "")
        if tier not in VALID_TIERS:
            errors.append(f"line {idx}: invalid evidence_tier {tier!r} (expected V0/V1/V2/V3)")

        if not isinstance(obj.get("reproducible"), bool):
            errors.append(f"line {idx}: 'reproducible' must be a boolean")

        ev_file = obj.get("evidence_file", "")
        ev_quote = obj.get("evidence_quote", "")
        if tier in {"V1", "V2", "V3"}:
            if not isinstance(ev_file, str) or not ev_file.strip():
                errors.append(f"line {idx} ({cid}): tier {tier} requires 'evidence_file'")
                continue
            if Path(ev_file).name == "claims.jsonl":
                errors.append(f"line {idx} ({cid}): circular self-citation to claims.jsonl is forbidden")
                continue
            target = (cwd / ev_file).resolve()
            try:
                target.relative_to(cwd)
            except ValueError:
                errors.append(f"line {idx} ({cid}): evidence_file escapes workspace: {ev_file!r}")
                continue
            if not target.exists() or not target.is_file():
                errors.append(f"line {idx} ({cid}): evidence_file does not exist in workspace: {ev_file!r}")
                continue
            if not isinstance(ev_quote, str) or len(ev_quote.strip()) < 4:
                errors.append(f"line {idx} ({cid}): tier {tier} requires verbatim 'evidence_quote' (>=4 chars)")
                continue
            file_text = target.read_text(encoding="utf-8", errors="ignore")
            if _norm_ws(ev_quote) not in _norm_ws(file_text):
                errors.append(
                    f"line {idx} ({cid}): evidence_quote not found verbatim in '{ev_file}' (anti-hallucination check)"
                )

    if errors:
        print("FAIL: claim-verifier detected ungrounded or malformed claims:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"PASS: claim-verifier grounded {len(lines)} claim(s) in claims.jsonl")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

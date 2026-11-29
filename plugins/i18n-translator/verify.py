"""Deterministic verifier for i18n-translator: enforces 100% key parity and {placeholder} preservation."""

import json
import re
import sys
from pathlib import Path

PLACEHOLDER_RE = re.compile(r"\{[A-Za-z0-9_.-]+\}")

src_path = Path("source.json")
if not src_path.exists() and Path("extracted.json").exists():
    src_path = Path("extracted.json")
dst_path = Path("translated.json")

if not dst_path.exists():
    print("ERROR: translated.json was not generated.", file=sys.stderr)
    sys.exit(1)

try:
    dst = json.loads(dst_path.read_text(encoding="utf-8"))
except json.JSONDecodeError as exc:
    print(f"INVALID JSON in translated.json: {exc}", file=sys.stderr)
    sys.exit(1)

if not isinstance(dst, dict):
    print("ERROR: translated.json must be a JSON object.", file=sys.stderr)
    sys.exit(1)

if src_path.exists():
    src = json.loads(src_path.read_text(encoding="utf-8"))
    missing = sorted(set(src.keys()) - set(dst.keys()))
    extra = sorted(set(dst.keys()) - set(src.keys()))
    if missing or extra:
        print(f"KEY MISMATCH: missing={missing}, extra={extra}", file=sys.stderr)
        sys.exit(1)

    for key, src_val in src.items():
        if isinstance(src_val, str):
            dst_val = dst.get(key)
            if not isinstance(dst_val, str) or not dst_val.strip():
                print(f"EMPTY/INVALID translation for key '{key}'", file=sys.stderr)
                sys.exit(1)
            src_ph = sorted(PLACEHOLDER_RE.findall(src_val))
            dst_ph = sorted(PLACEHOLDER_RE.findall(dst_val))
            if src_ph != dst_ph:
                print(
                    f"PLACEHOLDER MISMATCH in key '{key}': expected {src_ph}, got {dst_ph}",
                    file=sys.stderr,
                )
                sys.exit(1)

print(f"i18n-translator verified: {len(dst)} keys and placeholders intact.")

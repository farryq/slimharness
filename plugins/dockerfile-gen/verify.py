"""Deterministic verifier for dockerfile-gen: lints Dockerfile for pinned tags, non-root USER, and CMD."""

import re
import sys
from pathlib import Path

df_path = Path("Dockerfile")
if not df_path.exists():
    print("ERROR: Dockerfile was not generated.", file=sys.stderr)
    sys.exit(1)

text = df_path.read_text(encoding="utf-8")
lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]

errors: list[str] = []
from_lines = [ln for ln in lines if ln.upper().startswith("FROM ")]
if not from_lines:
    errors.append("Missing FROM instruction.")
for fl in from_lines:
    if re.search(r":latest(\s|$)", fl, re.IGNORECASE):
        errors.append(f"Avoid unpinned ':latest' tag in: {fl}")

user_lines = [ln for ln in lines if ln.upper().startswith("USER ")]
if not user_lines or user_lines[-1].split()[1].lower() in {"root", "0"}:
    errors.append("Missing non-root USER instruction at end of Dockerfile.")

if not any(ln.upper().startswith(("CMD ", "ENTRYPOINT ")) for ln in lines):
    errors.append("Missing CMD or ENTRYPOINT instruction.")

if re.search(r"(API_KEY|PASSWORD|SECRET)\s*=\s*['\"]?[A-Za-z0-9_-]{12,}", text, re.IGNORECASE):
    errors.append("Possible hardcoded secret detected in Dockerfile.")

if errors:
    for err in errors:
        print(f"DOCKERFILE LINT ERROR: {err}", file=sys.stderr)
    sys.exit(1)

print(f"dockerfile-gen verified: {len(from_lines)} stage(s), non-root user, pinned tags.")

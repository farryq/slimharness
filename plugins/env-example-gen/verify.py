"""Deterministic verifier for env-example-gen (100% env var coverage + zero real secret literals)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ENV_USAGE_PATTERNS = [
    re.compile(r"""os\.environ\.get\(\s*["']([A-Z][A-Z0-9_]{2,})["']"""),
    re.compile(r"""os\.environ\[\s*["']([A-Z][A-Z0-9_]{2,})["']\s*\]"""),
    re.compile(r"""os\.getenv\(\s*["']([A-Z][A-Z0-9_]{2,})["']"""),
    re.compile(r"""os\.Getenv\(\s*["']([A-Z][A-Z0-9_]{2,})["']"""),
    re.compile(r"""process\.env\.([A-Z][A-Z0-9_]{2,})\b"""),
]

REAL_SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
]


def main() -> int:
    cwd = Path.cwd()
    env_file = cwd / ".env.example"
    if not env_file.exists():
        print("FAIL: .env.example not found", file=sys.stderr)
        return 1

    env_text = env_file.read_text(encoding="utf-8")
    declared: set[str] = set()
    errors: list[str] = []

    for lineno, raw_line in enumerate(env_text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            errors.append(f".env.example:{lineno}: invalid line (expected KEY=value)")
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        if not re.match(r"^[A-Z][A-Z0-9_]*$", key):
            errors.append(f".env.example:{lineno}: invalid env key {key!r}")
        else:
            declared.add(key)
        for pat in REAL_SECRET_PATTERNS:
            if pat.search(val):
                errors.append(f".env.example:{lineno}: real secret literal detected for {key}")

    if not declared:
        errors.append(".env.example defines 0 environment variables")

    referenced: set[str] = set()
    for ext in ("*.py", "*.ts", "*.go"):
        for src in cwd.glob(ext):
            if src.name == "verify.py":
                continue
            code = src.read_text(encoding="utf-8", errors="ignore")
            for pat in ENV_USAGE_PATTERNS:
                referenced.update(pat.findall(code))

    missing = sorted(referenced - declared)
    if missing:
        errors.append(f".env.example is missing environment variable(s) referenced in code: {missing}")

    if errors:
        print("FAIL: env-example-gen verification failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"PASS: .env.example verified ({len(declared)} variable(s), 0 missing, 0 secrets)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

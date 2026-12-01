"""Deterministic local verifier for ts-scaffold (JSON configs + TS structural & optional tsc check)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


def _check_balanced_delimiters(code: str) -> str | None:
    pairs = {")": "(", "]": "[", "}": "{"}
    stack: list[str] = []
    in_str: str | None = None
    escaped = False
    i = 0
    n = len(code)
    while i < n:
        ch = code[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_str:
                in_str = None
            i += 1
            continue
        if ch == "/" and i + 1 < n and code[i + 1] == "/":
            nl = code.find("\n", i)
            i = n if nl == -1 else nl + 1
            continue
        if ch == "/" and i + 1 < n and code[i + 1] == "*":
            end = code.find("*/", i + 2)
            if end == -1:
                return "Unclosed block comment /*"
            i = end + 2
            continue
        if ch in ("'", '"', "`"):
            in_str = ch
        elif ch in "([{":
            stack.append(ch)
        elif ch in ")]}":
            if not stack or stack[-1] != pairs[ch]:
                return f"Unmatched closing delimiter '{ch}'"
            stack.pop()
        i += 1
    if stack:
        return f"Unclosed delimiter(s): {''.join(stack)}"
    return None


def main() -> int:
    cwd = Path.cwd()
    ts_files = sorted(p for p in cwd.glob("*.ts") if not p.name.endswith(".d.ts"))
    test_files = [p for p in ts_files if p.name.endswith(".test.ts") or p.name.endswith(".spec.ts")]
    src_files = [p for p in ts_files if p not in test_files]

    errors: list[str] = []
    if not src_files:
        errors.append("No TypeScript source module (*.ts) generated")
    if not test_files:
        errors.append("No TypeScript test file (*.test.ts / *.spec.ts) generated")

    for cfg_name in ("package.json", "tsconfig.json"):
        cfg_path = cwd / cfg_name
        if not cfg_path.exists():
            errors.append(f"Missing {cfg_name}")
        else:
            try:
                parsed = json.loads(cfg_path.read_text(encoding="utf-8"))
                if not isinstance(parsed, dict):
                    errors.append(f"{cfg_name} must be a JSON object")
            except json.JSONDecodeError as exc:
                errors.append(f"Invalid JSON in {cfg_name}: {exc}")

    for path in ts_files:
        text = path.read_text(encoding="utf-8")
        if not text.strip():
            errors.append(f"{path.name} is empty")
            continue
        bal_err = _check_balanced_delimiters(text)
        if bal_err:
            errors.append(f"{path.name}: {bal_err}")
        if re.search(r"throw\s+new\s+Error\s*\(\s*['\"]not implemented['\"]", text, re.IGNORECASE):
            errors.append(f"{path.name}: contains unimplemented stub")

    if not any("export " in p.read_text(encoding="utf-8") for p in src_files):
        errors.append("Source TypeScript module must export at least one symbol")

    if not any(re.search(r"\bexpect\s*\(", p.read_text(encoding="utf-8")) for p in test_files):
        errors.append("Test file must include concrete expect(...) assertions")

    # Optional real tsc check if node_modules/.bin/tsc exists in workspace
    local_tsc = cwd / "node_modules" / ".bin" / "tsc"
    if not errors and local_tsc.exists():
        proc = subprocess.run([str(local_tsc), "--noEmit"], cwd=cwd, capture_output=True, text=True)
        if proc.returncode != 0:
            errors.append(f"tsc --noEmit failed:\n{proc.stdout}\n{proc.stderr}")
    elif not errors and shutil.which("tsc") and (cwd / "node_modules").exists():
        proc = subprocess.run(["tsc", "--noEmit"], cwd=cwd, capture_output=True, text=True)
        if proc.returncode != 0:
            errors.append(f"tsc --noEmit failed:\n{proc.stdout}\n{proc.stderr}")

    if errors:
        print("FAIL: ts-scaffold verification failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"PASS: ts-scaffold verified {len(src_files)} module(s) and {len(test_files)} test file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

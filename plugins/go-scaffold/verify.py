"""Deterministic local verifier for go-scaffold (go.mod, *.go, *_test.go + optional go vet)."""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path


def _balanced_braces(code: str) -> bool:
    depth = 0
    in_str: str | None = None
    esc = False
    for ch in code:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\" and in_str != "`":
                esc = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ('"', "`"):
            in_str = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0 and in_str is None


def main() -> int:
    cwd = Path.cwd()
    go_mod = cwd / "go.mod"
    go_files = sorted(cwd.glob("*.go"))
    test_files = [p for p in go_files if p.name.endswith("_test.go")]
    src_files = [p for p in go_files if p not in test_files]

    errors: list[str] = []
    if not go_mod.exists():
        errors.append("Missing go.mod")
    else:
        mod_text = go_mod.read_text(encoding="utf-8")
        if not re.search(r"^module\s+\S+", mod_text, re.MULTILINE):
            errors.append("go.mod must declare 'module <name>'")
        if not re.search(r"^go\s+1\.\d+", mod_text, re.MULTILINE):
            errors.append("go.mod must declare 'go 1.x'")

    if not src_files:
        errors.append("No Go source file (*.go) generated")
    if not test_files:
        errors.append("No Go test file (*_test.go) generated")

    for p in go_files:
        text = p.read_text(encoding="utf-8")
        if not re.search(r"^package\s+[a-zA-Z_]\w*", text, re.MULTILINE):
            errors.append(f"{p.name}: missing package declaration")
        if not _balanced_braces(text):
            errors.append(f"{p.name}: unbalanced braces or unclosed string")
        if re.search(r'panic\s*\(\s*"not implemented"', text, re.IGNORECASE):
            errors.append(f"{p.name}: contains unimplemented panic stub")

    if not any(re.search(r"func\s+Test[A-Z]\w*\s*\(\s*\w+\s+\*testing\.T\s*\)", p.read_text(encoding="utf-8")) for p in test_files):
        errors.append("Test file must define at least one func TestXxx(t *testing.T)")

    if not errors and shutil.which("go"):
        proc = subprocess.run(["go", "vet", "./..."], cwd=cwd, capture_output=True, text=True)
        if proc.returncode != 0:
            errors.append(f"go vet failed:\n{proc.stdout}\n{proc.stderr}")

    if errors:
        print("FAIL: go-scaffold verification failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"PASS: go-scaffold verified {len(src_files)} Go source file(s) and {len(test_files)} test file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

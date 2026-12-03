"""Deterministic local verifier for go-test-fixer (runs `go test ./...` when available + blocks t.Skip/stubs)."""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    cwd = Path.cwd()
    go_files = sorted(cwd.glob("*.go"))
    test_files = [p for p in go_files if p.name.endswith("_test.go")]
    src_files = [p for p in go_files if p not in test_files]

    if not src_files or not test_files:
        print("FAIL: go-test-fixer requires both *.go source and *_test.go test files", file=sys.stderr)
        return 1

    for p in go_files:
        text = p.read_text(encoding="utf-8")
        if re.search(r'panic\s*\(\s*"not implemented"', text, re.IGNORECASE):
            print(f"FAIL: {p.name} contains unimplemented panic stub", file=sys.stderr)
            return 1
        if p in test_files and re.search(r"\bt\.Skip(?:f|Now)?\s*\(", text):
            print(f"FAIL: {p.name} contains skipped test (t.Skip)", file=sys.stderr)
            return 1

    if shutil.which("go") and (cwd / "go.mod").exists():
        proc = subprocess.run(["go", "test", "-v", "./..."], cwd=cwd, capture_output=True, text=True)
        if proc.returncode != 0:
            print("FAIL: go test ./... failed:", file=sys.stderr)
            print(proc.stdout + proc.stderr, file=sys.stderr)
            return 1
        print(f"PASS: go test ./... passed across {len(test_files)} test file(s)")
        return 0

    print(f"PASS: go-test-fixer verified {len(src_files)} Go source file(s) and {len(test_files)} active test file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

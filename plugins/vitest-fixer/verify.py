"""Deterministic local verifier for vitest-fixer (runs local vitest if installed + strict TS test checks)."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path


def main() -> int:
    cwd = Path.cwd()
    ts_files = sorted(p for p in cwd.glob("*.ts") if not p.name.endswith(".d.ts"))
    test_files = [p for p in ts_files if p.name.endswith(".test.ts") or p.name.endswith(".spec.ts")]
    src_files = [p for p in ts_files if p not in test_files]

    if not src_files or not test_files:
        print("FAIL: vitest-fixer requires both *.ts source and *.test.ts test files", file=sys.stderr)
        return 1

    # Reject skipped tests or unimplemented stubs
    for path in ts_files:
        text = path.read_text(encoding="utf-8")
        if re.search(r"throw\s+new\s+Error\s*\(\s*['\"]not implemented['\"]", text, re.IGNORECASE):
            print(f"FAIL: {path.name} still contains unimplemented stub", file=sys.stderr)
            return 1
        if path in test_files and re.search(r"\b(?:it|test|describe)\.skip\s*\(", text):
            print(f"FAIL: {path.name} contains skipped tests (.skip)", file=sys.stderr)
            return 1

    if not any(re.search(r"\bexpect\s*\(", p.read_text(encoding="utf-8")) for p in test_files):
        print("FAIL: Test files must contain at least one expect(...) assertion", file=sys.stderr)
        return 1

    # Run real vitest when local node_modules/.bin/vitest is present
    local_vitest = cwd / "node_modules" / ".bin" / "vitest"
    if local_vitest.exists():
        proc = subprocess.run([str(local_vitest), "run"], cwd=cwd, capture_output=True, text=True)
        if proc.returncode != 0:
            print("FAIL: vitest run failed:", file=sys.stderr)
            print(proc.stdout + proc.stderr, file=sys.stderr)
            return 1
        print(f"PASS: vitest run passed across {len(test_files)} test file(s)")
        return 0

    print(f"PASS: vitest-fixer verified {len(src_files)} TS module(s) and {len(test_files)} active test file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

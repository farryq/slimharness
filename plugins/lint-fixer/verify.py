"""Deterministic verifier for lint-fixer: runs ruff check and re-verifies pytest if tests exist."""

import subprocess
import sys
from pathlib import Path

ruff_proc = subprocess.run(
    [sys.executable, "-m", "ruff", "check", "."],
    capture_output=True,
    text=True,
    check=False,
)
if ruff_proc.returncode != 0:
    if ruff_proc.stdout:
        print(ruff_proc.stdout, file=sys.stderr)
    if ruff_proc.stderr:
        print(ruff_proc.stderr, file=sys.stderr)
    sys.exit(ruff_proc.returncode)

test_files = list(Path.cwd().glob("test_*.py"))
if test_files:
    pytest_proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        capture_output=True,
        text=True,
        check=False,
    )
    if pytest_proc.returncode != 0:
        if pytest_proc.stdout:
            print(pytest_proc.stdout, file=sys.stderr)
        if pytest_proc.stderr:
            print(pytest_proc.stderr, file=sys.stderr)
        sys.exit(pytest_proc.returncode)

print("lint-fixer verified: ruff check passed (0 issues) and workspace tests remain green.")

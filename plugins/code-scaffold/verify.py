"""Deterministic verifier for code-scaffold plugin: syntax-checks all generated .py files."""

import ast
import sys
from pathlib import Path

cwd = Path.cwd()
py_files = sorted(p for p in cwd.glob("*.py") if p.name != "verify.py")
if not py_files:
    print("ERROR: No Python files were generated.", file=sys.stderr)
    sys.exit(1)

test_files = [p for p in py_files if p.name.startswith("test_")]
if not test_files:
    print("ERROR: Expected at least one test_*.py file.", file=sys.stderr)
    sys.exit(1)

for fp in py_files:
    try:
        ast.parse(fp.read_text(encoding="utf-8"), filename=str(fp))
    except SyntaxError as exc:
        print(f"SYNTAX ERROR in {fp.name}: {exc}", file=sys.stderr)
        sys.exit(1)

print(f"code-scaffold verified: {len(py_files)} Python file(s) parsed cleanly.")

"""Deterministic verifier for fastapi-scaffold (AST check + FastAPI app/routes + TestClient test presence)."""
from __future__ import annotations

import ast
import sys
from pathlib import Path


def main() -> int:
    cwd = Path.cwd()
    app_file = cwd / "app.py"
    test_file = cwd / "test_app.py"
    errors: list[str] = []

    if not app_file.exists():
        errors.append("app.py not found")
    if not test_file.exists():
        errors.append("test_app.py not found")

    if not errors:
        app_src = app_file.read_text(encoding="utf-8")
        test_src = test_file.read_text(encoding="utf-8")
        try:
            ast.parse(app_src, filename="app.py")
        except SyntaxError as exc:
            errors.append(f"app.py syntax error at line {exc.lineno}: {exc.msg}")
        try:
            ast.parse(test_src, filename="test_app.py")
        except SyntaxError as exc:
            errors.append(f"test_app.py syntax error at line {exc.lineno}: {exc.msg}")

        if "FastAPI(" not in app_src:
            errors.append("app.py must instantiate FastAPI(...)")
        if "/health" not in app_src:
            errors.append("app.py must expose a /health endpoint")
        if "TestClient" not in test_src or "def test_" not in test_src:
            errors.append("test_app.py must include TestClient and at least one def test_* function")

    if errors:
        print("FAIL: fastapi-scaffold verification failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("PASS: fastapi-scaffold verified app.py and test_app.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

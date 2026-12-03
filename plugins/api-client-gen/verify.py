"""Deterministic verifier for api-client-gen (AST + 100% OpenAPI path coverage check)."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import yaml


def main() -> int:
    cwd = Path.cwd()
    client_path = cwd / "api_client.py"
    spec_path = cwd / "openapi.yaml"
    errors: list[str] = []

    if not client_path.exists():
        print("FAIL: api_client.py not found", file=sys.stderr)
        return 1

    code = client_path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(code, filename="api_client.py")
    except SyntaxError as exc:
        print(f"FAIL: api_client.py syntax error at line {exc.lineno}: {exc.msg}", file=sys.stderr)
        return 1

    has_class = any(isinstance(n, ast.ClassDef) for n in tree.body)
    if not has_class:
        errors.append("api_client.py must define a client class")

    if spec_path.exists():
        try:
            spec = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            errors.append(f"Invalid openapi.yaml: {exc}")
            spec = None
        if isinstance(spec, dict) and isinstance(spec.get("paths"), dict):
            missing_paths = [
                p for p in spec["paths"] if isinstance(p, str) and p.split("{")[0].rstrip("/") not in code
            ]
            if missing_paths:
                errors.append(f"api_client.py does not cover OpenAPI path(s): {missing_paths}")

    if errors:
        print("FAIL: api-client-gen verification failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("PASS: api_client.py verified against openapi.yaml")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Deterministic verifier for openapi-spec: validates YAML syntax and required OpenAPI 3.x fields."""

import sys
from pathlib import Path

import yaml

spec_path = Path("openapi.yaml")
if not spec_path.exists():
    print("ERROR: openapi.yaml was not generated.", file=sys.stderr)
    sys.exit(1)

try:
    doc = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
except yaml.YAMLError as exc:
    print(f"YAML PARSE ERROR: {exc}", file=sys.stderr)
    sys.exit(1)

if not isinstance(doc, dict):
    print("ERROR: openapi.yaml must parse to a YAML mapping.", file=sys.stderr)
    sys.exit(1)

errors: list[str] = []
version = str(doc.get("openapi", ""))
if not version.startswith("3."):
    errors.append(f"Expected openapi 3.x version, got {version!r}.")

info = doc.get("info")
if not isinstance(info, dict) or not info.get("title") or not info.get("version"):
    errors.append("Missing required 'info.title' or 'info.version'.")

paths = doc.get("paths")
if not isinstance(paths, dict) or not paths:
    errors.append("Missing non-empty 'paths' mapping.")
else:
    for p, ops in paths.items():
        if not str(p).startswith("/"):
            errors.append(f"Path '{p}' must start with '/'.")
        if not isinstance(ops, dict) or not ops:
            errors.append(f"Path '{p}' has no HTTP operations.")

if errors:
    for err in errors:
        print(f"OPENAPI ERROR: {err}", file=sys.stderr)
    sys.exit(1)

print(f"openapi-spec verified: OpenAPI {version} with {len(paths)} path(s).")

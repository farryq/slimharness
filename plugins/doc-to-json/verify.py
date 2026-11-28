"""Deterministic verifier for doc-to-json plugin: validates JSON syntax and optional schema.json."""

import json
import sys
from pathlib import Path

from jsonschema import ValidationError, validate

out_path = Path("extracted.json")
if not out_path.exists():
    print("ERROR: extracted.json was not generated.", file=sys.stderr)
    sys.exit(1)

try:
    data = json.loads(out_path.read_text(encoding="utf-8"))
except json.JSONDecodeError as exc:
    print(f"INVALID JSON in extracted.json: {exc}", file=sys.stderr)
    sys.exit(1)

schema_path = Path("schema.json")
if schema_path.exists():
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    try:
        validate(instance=data, schema=schema)
    except ValidationError as exc:
        print(f"SCHEMA VALIDATION FAILED: {exc.message}", file=sys.stderr)
        sys.exit(1)

print("doc-to-json verified: extracted.json is valid.")

"""Deterministic verifier for pr-diff-review: validates structured review.json schema."""

import json
import sys
from pathlib import Path

from jsonschema import ValidationError, validate

SCHEMA = {
    "type": "object",
    "required": ["summary", "approved", "findings"],
    "properties": {
        "summary": {"type": "string", "minLength": 5},
        "approved": {"type": "boolean"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["severity", "file", "issue", "fix"],
                "properties": {
                    "severity": {"type": "string", "enum": ["high", "medium", "low"]},
                    "file": {"type": "string", "minLength": 1},
                    "issue": {"type": "string", "minLength": 3},
                    "fix": {"type": "string", "minLength": 3},
                },
                "additionalProperties": False,
            },
        },
    },
    "additionalProperties": False,
}

review_path = Path("review.json")
if not review_path.exists():
    print("ERROR: review.json was not generated.", file=sys.stderr)
    sys.exit(1)

try:
    data = json.loads(review_path.read_text(encoding="utf-8"))
except json.JSONDecodeError as exc:
    print(f"INVALID JSON in review.json: {exc}", file=sys.stderr)
    sys.exit(1)

try:
    validate(instance=data, schema=SCHEMA)
except ValidationError as exc:
    print(f"REVIEW SCHEMA ERROR: {exc.message}", file=sys.stderr)
    sys.exit(1)

print(f"pr-diff-review verified: {len(data['findings'])} structured finding(s).")

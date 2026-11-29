"""Deterministic verifier for spec-normalizer: enforces standalone headings with non-empty content."""

import re
import sys
from pathlib import Path

spec_path = Path("SPEC.md")
if not spec_path.exists():
    print("ERROR: SPEC.md was not generated.", file=sys.stderr)
    sys.exit(1)

text = spec_path.read_text(encoding="utf-8")
required_sections = ["Requirements", "Edge Cases", "Acceptance"]
errors: list[str] = []

for sec in required_sections:
    pattern = re.compile(rf"^##\s+{re.escape(sec)}\b[^\n]*\n(.*?)(?=^##\s+|\Z)", re.MULTILINE | re.DOTALL)
    match = pattern.search(text)
    if not match:
        errors.append(f"Missing standalone level-2 heading: '## {sec}'.")
        continue
    body_lines = [ln.strip() for ln in match.group(1).splitlines() if ln.strip()]
    if not body_lines:
        errors.append(f"Section '## {sec}' has no content beneath it.")

if errors:
    for err in errors:
        print(f"SPEC VERIFY ERROR: {err}", file=sys.stderr)
    sys.exit(1)

print("spec-normalizer verified: SPEC.md contains populated Requirements, Edge Cases, and Acceptance sections.")

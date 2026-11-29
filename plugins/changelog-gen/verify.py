"""Deterministic verifier for changelog-gen: validates Markdown headings and bullet items."""

import sys
from pathlib import Path

out_path = Path("RELEASE_NOTES.md")
if not out_path.exists():
    print("ERROR: RELEASE_NOTES.md was not generated.", file=sys.stderr)
    sys.exit(1)

lines = [ln.strip() for ln in out_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
has_h2 = any(ln.startswith("## ") for ln in lines)
has_h3 = any(ln.startswith("### ") for ln in lines)
bullets = [ln for ln in lines if ln.startswith(("- ", "* "))]

errors: list[str] = []
if not has_h2:
    errors.append("Missing level-2 heading ('## ...').")
if not has_h3:
    errors.append("Missing level-3 category heading ('### Added' / '### Fixed' / etc.).")
if not bullets:
    errors.append("Missing bullet entries ('- ...').")

if errors:
    for err in errors:
        print(f"CHANGELOG LINT ERROR: {err}", file=sys.stderr)
    sys.exit(1)

print(f"changelog-gen verified: {len(bullets)} release note item(s).")

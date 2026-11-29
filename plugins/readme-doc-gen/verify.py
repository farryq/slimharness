"""Deterministic verifier for readme-doc-gen: checks H1, fenced code block, and real workspace module mention."""

import sys
from pathlib import Path

readme_path = Path("README.md")
if not readme_path.exists():
    print("ERROR: README.md was not generated.", file=sys.stderr)
    sys.exit(1)

text = readme_path.read_text(encoding="utf-8")
lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
errors: list[str] = []

if not any(ln.startswith("# ") for ln in lines):
    errors.append("Missing level-1 heading ('# ...') in README.md.")
if "```" not in text:
    errors.append("Missing fenced code block ('```') in README.md.")

impl_modules = sorted(
    p for p in Path.cwd().glob("*.py")
    if not p.name.startswith("test_") and p.name != "verify.py"
)
if impl_modules:
    mentioned = any(
        (m.name in text or m.stem in text) for m in impl_modules
    )
    if not mentioned:
        names = ", ".join(m.name for m in impl_modules)
        errors.append(
            f"README.md does not reference any real workspace module ({names}); possible doc hallucination."
        )

if errors:
    for err in errors:
        print(f"README VERIFY ERROR: {err}", file=sys.stderr)
    sys.exit(1)

print("readme-doc-gen verified: README.md has title, code examples, and real module references.")

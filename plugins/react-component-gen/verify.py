"""Deterministic verifier for react-component-gen (Props typing + balanced braces + a11y/XSS guard)."""
from __future__ import annotations

import re
import sys
from pathlib import Path


def main() -> int:
    cwd = Path.cwd()
    tsx_files = sorted(cwd.glob("*.tsx"))
    if not tsx_files:
        print("FAIL: No *.tsx component file generated", file=sys.stderr)
        return 1

    errors: list[str] = []
    for p in tsx_files:
        text = p.read_text(encoding="utf-8")
        if "export " not in text:
            errors.append(f"{p.name}: must export the React component")
        if not re.search(r"\b(?:interface|type)\s+\w*Props\b", text):
            errors.append(f"{p.name}: must define a typed *Props interface or type")
        if "dangerouslySetInnerHTML" in text:
            errors.append(f"{p.name}: dangerouslySetInnerHTML is forbidden (XSS guard)")
        if text.count("{") != text.count("}") or text.count("(") != text.count(")"):
            errors.append(f"{p.name}: unbalanced braces or parentheses")
        # Check every <img ...> has an alt attribute
        for img_tag in re.findall(r"<img\b[^>]*>", text):
            if "alt=" not in img_tag:
                errors.append(f"{p.name}: <img> element missing required alt attribute")

    if errors:
        print("FAIL: react-component-gen verification failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"PASS: react-component-gen verified {len(tsx_files)} TSX component(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

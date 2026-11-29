"""Deterministic verifier for latex-table: checks balanced table/tabular environments and booktabs rules."""

import sys
from pathlib import Path

tex_path = Path("table.tex")
if not tex_path.exists():
    print("ERROR: table.tex was not generated.", file=sys.stderr)
    sys.exit(1)

text = tex_path.read_text(encoding="utf-8")
required_tokens = [
    r"\begin{table}",
    r"\end{table}",
    r"\begin{tabular}",
    r"\end{tabular}",
    r"\toprule",
    r"\midrule",
    r"\bottomrule",
]
missing = [tok for tok in required_tokens if tok not in text]
if missing:
    # Also allow \begin{table}[...] optional placement
    missing = [
        tok
        for tok in missing
        if not (tok == r"\begin{table}" and r"\begin{table}" in text.replace(r"\begin{table}[", r"\begin{table}["))
    ]

errors: list[str] = []
if r"\begin{table}" not in text:
    errors.append("Missing \\begin{table} environment.")
if r"\end{table}" not in text:
    errors.append("Missing \\end{table}.")
if r"\begin{tabular}" not in text or r"\end{tabular}" not in text:
    errors.append("Missing balanced \\begin{tabular} / \\end{tabular}.")
for rule in (r"\toprule", r"\midrule", r"\bottomrule"):
    if rule not in text:
        errors.append(f"Missing booktabs command: {rule}")
if text.count("{") != text.count("}"):
    errors.append(f"Unbalanced curly braces: {{={text.count('{')}, }}={text.count('}')}.")

if errors:
    for err in errors:
        print(f"LATEX TABLE ERROR: {err}", file=sys.stderr)
    sys.exit(1)

print("latex-table verified: valid booktabs LaTeX table.")

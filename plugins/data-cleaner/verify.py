"""Deterministic local verifier for data-cleaner (executes clean_data.py + validates clean.csv integrity)."""
from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path


def main() -> int:
    cwd = Path.cwd()
    script = cwd / "clean_data.py"
    if not script.exists():
        print("FAIL: clean_data.py not found", file=sys.stderr)
        return 1

    proc = subprocess.run([sys.executable, str(script)], cwd=cwd, capture_output=True, text=True)
    if proc.returncode != 0:
        print(f"FAIL: clean_data.py exited with {proc.returncode}:", file=sys.stderr)
        print(proc.stdout + proc.stderr, file=sys.stderr)
        return 1

    out_csv = cwd / "clean.csv"
    if not out_csv.exists():
        print("FAIL: clean_data.py ran but did not produce clean.csv", file=sys.stderr)
        return 1

    with out_csv.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))

    if len(rows) < 2:
        print("FAIL: clean.csv must contain a header row and at least 1 data row", file=sys.stderr)
        return 1

    header = [h.strip() for h in rows[0]]
    if len(header) < 2 or any(not h for h in header):
        print(f"FAIL: clean.csv header must have >=2 non-empty column names, got {header!r}", file=sys.stderr)
        return 1

    if len(set(header)) != len(header):
        print(f"FAIL: clean.csv contains duplicate column names: {header!r}", file=sys.stderr)
        return 1

    expected_cols = len(header)
    non_empty_per_col = [0] * expected_cols
    for idx, row in enumerate(rows[1:], start=2):
        if len(row) != expected_cols:
            print(
                f"FAIL: clean.csv row {idx} has {len(row)} columns, expected {expected_cols}",
                file=sys.stderr,
            )
            return 1
        for ci, cell in enumerate(row):
            if cell.strip() and cell.strip().lower() not in {"nan", "na", "null", "none"}:
                non_empty_per_col[ci] += 1

    empty_cols = [header[i] for i, cnt in enumerate(non_empty_per_col) if cnt == 0]
    if empty_cols:
        print(f"FAIL: clean.csv has completely empty/null column(s): {empty_cols}", file=sys.stderr)
        return 1

    print(f"PASS: data-cleaner verified clean.csv ({len(rows) - 1} rows x {expected_cols} cols)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

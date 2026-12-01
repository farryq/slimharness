"""Deterministic verifier for figforge-plotter (8 journal presets + real CSV column anti-hallucination)."""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import yaml

VALID_STYLES = {"nature", "neurips", "ieee", "acl", "cvpr", "cell", "science", "icml"}
VALID_KINDS = {"line", "bar", "scatter", "box", "heatmap"}


def main() -> int:
    cwd = Path.cwd().resolve()
    spec_path = cwd / "figure.fig.yaml"
    if not spec_path.exists():
        print("FAIL: figure.fig.yaml not found", file=sys.stderr)
        return 1

    try:
        spec = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        print(f"FAIL: Invalid YAML in figure.fig.yaml: {exc}", file=sys.stderr)
        return 1

    if not isinstance(spec, dict):
        print("FAIL: figure.fig.yaml must be a YAML mapping", file=sys.stderr)
        return 1

    errors: list[str] = []
    style = str(spec.get("style", "")).lower()
    if style not in VALID_STYLES:
        errors.append(f"Invalid style {style!r} (must be one of {sorted(VALID_STYLES)})")

    kind = str(spec.get("kind", "")).lower()
    if kind not in VALID_KINDS:
        errors.append(f"Invalid kind {kind!r} (must be one of {sorted(VALID_KINDS)})")

    data_file = spec.get("data", "")
    if not isinstance(data_file, str) or not data_file.strip():
        errors.append("Missing 'data' CSV filename")
    else:
        target = (cwd / data_file).resolve()
        try:
            target.relative_to(cwd)
        except ValueError:
            errors.append(f"data path escapes workspace: {data_file!r}")
            target = None
        if target is not None and not target.exists():
            errors.append(f"Referenced data file does not exist in workspace: {data_file!r}")
        elif target is not None:
            with target.open("r", encoding="utf-8", newline="") as fh:
                reader = csv.reader(fh)
                header = [c.strip() for c in next(reader, [])]
            x_col = spec.get("x")
            y_val = spec.get("y")
            y_cols = [y_val] if isinstance(y_val, str) else (list(y_val) if isinstance(y_val, list) else [])
            if not isinstance(x_col, str) or x_col not in header:
                errors.append(f"x column {x_col!r} not found in {data_file} header {header}")
            if not y_cols or any(not isinstance(c, str) or c not in header for c in y_cols):
                errors.append(f"y column(s) {y_cols!r} not found in {data_file} header {header}")

    for field in ("title", "xlabel", "ylabel"):
        val = spec.get(field, "")
        if not isinstance(val, str) or not val.strip():
            errors.append(f"Missing non-empty '{field}'")

    if errors:
        print("FAIL: figforge-plotter verification failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"PASS: figure.fig.yaml validated (style={style}, kind={kind}, data={data_file})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

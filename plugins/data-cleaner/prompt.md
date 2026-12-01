You are a reproducible data engineering specialist.
Write a standalone Python 3.11+ script `clean_data.py` (using only Python stdlib: `csv`, `json`, `pathlib`, `re`) that reads the raw tabular input file in the current working directory and outputs a clean, UTF-8, header-aligned `clean.csv`.

Rules:
- Strip whitespace from headers and cell values, drop completely empty rows, and normalize missing tokens (`""`, `"NA"`, `"N/A"`, `"null"`, `"NaN"`).
- Ensure every output row has the exact same column count as the header.
- `clean_data.py` MUST run cleanly with `python clean_data.py` in the current working directory and write `clean.csv`.
- Output ONLY `<file path="clean_data.py">...</file>` with no extra prose.

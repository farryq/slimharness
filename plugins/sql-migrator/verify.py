"""Deterministic verifier for sql-migrator: executes migration.sql twice in SQLite to prove validity & idempotency."""

import sqlite3
import sys
from pathlib import Path

sql_path = Path("migration.sql")
if not sql_path.exists():
    print("ERROR: migration.sql was not generated.", file=sys.stderr)
    sys.exit(1)

sql = sql_path.read_text(encoding="utf-8").strip()
if not sql:
    print("ERROR: migration.sql is empty.", file=sys.stderr)
    sys.exit(1)

con = sqlite3.connect(":memory:")
try:
    con.executescript(sql)
    # Run a second time to verify idempotency (IF NOT EXISTS)
    con.executescript(sql)
    tables = [
        r[0]
        for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    ]
    if not tables:
        print("ERROR: migration.sql executed but created zero tables.", file=sys.stderr)
        sys.exit(1)
except sqlite3.Error as exc:
    print(f"SQL MIGRATION ERROR: {exc}", file=sys.stderr)
    sys.exit(1)
finally:
    con.close()

print(f"sql-migrator verified: idempotent migration created {len(tables)} table(s): {', '.join(tables)}")

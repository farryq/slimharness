Generate a clean, idempotent SQL migration script (`migration.sql`) fulfilling the provided schema requirements.

Rules:
- Use `CREATE TABLE IF NOT EXISTS` and `CREATE INDEX IF NOT EXISTS` for idempotency.
- Include primary keys, explicit column types, and `NOT NULL` constraints where appropriate.
- Output ONLY `<file path="migration.sql">...</file>`.

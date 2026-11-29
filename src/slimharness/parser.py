from __future__ import annotations

import json
import re
from pathlib import Path

from pydantic import BaseModel


class ParsedFile(BaseModel):
    path: str
    content: str


XML_FILE_RE = re.compile(
    r'<file\s+path=["\']([^"\']+)["\']\s*>\n?(.*?)</file>',
    re.DOTALL | re.IGNORECASE,
)

HEADER_FENCE_RE = re.compile(
    r'(?:^|\n)(?:#{1,4}\s*FILE:\s*|//\s*FILE:\s*|#\s*FILE:\s*)([^\n]+)\n```[^\n]*\n(.*?)```',
    re.DOTALL,
)

JSON_FENCE_RE = re.compile(r'```(?:json)?\s*\n(.*?)```', re.DOTALL | re.IGNORECASE)


def _clean_path(raw: str) -> str:
    cleaned = raw.strip().strip("`").strip('"').strip("'").replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def parse_structured_files(
    text: str,
    *,
    default_filename: str | None = None,
) -> list[ParsedFile]:
    """Extract one or more files from structured LLM output.

    Supports:
      1. <file path="rel/path.py">...</file>
      2. ### FILE: rel/path.py followed by a fenced code block
      3. Single raw/fenced JSON fallback when `default_filename` is set
    """
    files: dict[str, str] = {}

    for match in XML_FILE_RE.finditer(text):
        rel = _clean_path(match.group(1))
        body = match.group(2)
        if body.endswith("\n"):
            body = body
        else:
            body = body + "\n"
        if rel:
            files[rel] = body

    if not files:
        for match in HEADER_FENCE_RE.finditer(text):
            rel = _clean_path(match.group(1))
            body = match.group(2)
            if rel:
                files[rel] = body

    if not files and default_filename:
        candidate = text.strip()
        fenced = JSON_FENCE_RE.search(candidate)
        if fenced:
            candidate = fenced.group(1).strip()
        # Pretty-format if valid JSON
        try:
            parsed_json = json.loads(candidate)
            candidate = json.dumps(parsed_json, indent=2, ensure_ascii=False) + "\n"
        except json.JSONDecodeError:
            if not candidate.endswith("\n"):
                candidate += "\n"
        files[_clean_path(default_filename)] = candidate

    return [ParsedFile(path=p, content=c) for p, c in files.items()]


def safe_write_files(files: list[ParsedFile], root_dir: str | Path) -> list[Path]:
    """Write parsed files strictly inside `root_dir`, rejecting path traversal."""
    root = Path(root_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    for item in files:
        raw_rel = item.path.strip()
        if not raw_rel or raw_rel.startswith("/") or raw_rel.startswith("~"):
            raise ValueError(f"Unsafe absolute or empty file path rejected: {item.path!r}")

        rel_path = Path(raw_rel)
        if ".." in rel_path.parts:
            raise ValueError(f"Path traversal rejected: {item.path!r}")

        target = (root / rel_path).resolve()
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise ValueError(f"Path escapes workspace root: {item.path!r}") from exc

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(item.content, encoding="utf-8")
        written.append(target)

    return written

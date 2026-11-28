from __future__ import annotations

import re
from pathlib import Path

FILE_REF_RE = re.compile(r'([A-Za-z0-9_./-]+\.(?:py|ts|js|json|yaml|yml|toml|md|txt))')


def extract_error_files(
    error_summary: str,
    candidate_rel_paths: list[str],
    *,
    max_files: int = 2,
) -> list[str]:
    """Select only the 1-2 files implicated by the verifier error summary."""
    normalized_candidates = [p.replace("\\", "/").lstrip("./") for p in candidate_rel_paths]
    mentioned: list[str] = []

    for match in FILE_REF_RE.finditer(error_summary):
        token = match.group(1).replace("\\", "/").lstrip("./")
        for cand in normalized_candidates:
            if cand == token or cand.endswith(f"/{token}") or token.endswith(f"/{cand}"):
                if cand not in mentioned:
                    mentioned.append(cand)
                    if len(mentioned) >= max_files:
                        return mentioned

    # If only test files were mentioned in traceback, also pull in the primary implementation file
    if mentioned and len(mentioned) < max_files:
        if all("test" in Path(p).name.lower() for p in mentioned):
            impl_candidates = [c for c in normalized_candidates if "test" not in Path(c).name.lower()]
            for impl in impl_candidates:
                if impl not in mentioned:
                    mentioned.append(impl)
                    if len(mentioned) >= max_files:
                        break

    # Fallback: pick up to max_files non-test or primary candidate files
    if not mentioned:
        non_tests = [c for c in normalized_candidates if "test" not in c.lower()]
        fallback = non_tests or normalized_candidates
        return fallback[:max_files]

    return mentioned[:max_files]


def build_minimal_repair_prompt(
    *,
    goal_summary: str,
    error_summary: str,
    workdir: str | Path,
    target_rel_paths: list[str],
    max_chars_per_file: int = 6000,
) -> str:
    """Construct a stateless minimal-slice repair prompt (zero chat history)."""
    root = Path(workdir)
    sections: list[str] = [
        "Fix ONLY the failing verification error below. Return ONLY the modified file(s) using <file path=\"...\">...</file> tags.",
        "",
        "## Goal",
        goal_summary.strip(),
        "",
        "## Verification Error",
        "```text",
        error_summary.strip(),
        "```",
        "",
        "## Relevant File Slice",
    ]

    for rel in target_rel_paths:
        file_path = root / rel
        if not file_path.exists():
            continue
        content = file_path.read_text(encoding="utf-8", errors="replace")
        if len(content) > max_chars_per_file:
            content = content[:max_chars_per_file] + "\n# ... [sliced by slimharness]\n"
        sections.append(f'<file path="{rel}">\n{content}\n</file>')

    return "\n".join(sections)

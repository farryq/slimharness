from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

from pydantic import BaseModel


class VerifyResult(BaseModel):
    command: str
    passed: bool
    exit_code: int
    duration_ms: int
    stdout: str
    stderr: str
    summary: str


def trim_output(text: str, max_chars: int = 2400) -> str:
    """Keep the most informative lines of verifier output without bloating repair prompts."""
    cleaned = text.strip()
    if len(cleaned) <= max_chars:
        return cleaned
    head_len = max_chars // 3
    tail_len = max_chars - head_len - 40
    return (
        cleaned[:head_len].rstrip()
        + "\n... [trimmed by slimharness] ...\n"
        + cleaned[-tail_len:].lstrip()
    )


def run_verifier(
    command: str,
    cwd: str | Path,
    *,
    timeout_s: float = 60.0,
    max_summary_chars: int = 2400,
) -> VerifyResult:
    """Execute a deterministic local verification command and capture concise diagnostics."""
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    start = time.perf_counter()
    try:
        proc = subprocess.run(
            command,
            shell=True,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
        duration_ms = int((time.perf_counter() - start) * 1000)
        combined = "\n".join(part for part in (proc.stdout.strip(), proc.stderr.strip()) if part)
        return VerifyResult(
            command=command,
            passed=proc.returncode == 0,
            exit_code=proc.returncode,
            duration_ms=duration_ms,
            stdout=proc.stdout,
            stderr=proc.stderr,
            summary=trim_output(combined, max_chars=max_summary_chars),
        )
    except subprocess.TimeoutExpired as exc:
        duration_ms = int((time.perf_counter() - start) * 1000)
        out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        msg = f"Command timed out after {timeout_s}s.\n{out}\n{err}"
        return VerifyResult(
            command=command,
            passed=False,
            exit_code=124,
            duration_ms=duration_ms,
            stdout=out,
            stderr=err,
            summary=trim_output(msg, max_chars=max_summary_chars),
        )

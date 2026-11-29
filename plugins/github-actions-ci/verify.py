"""Deterministic local verifier for github-actions-ci plugin (YAML + workflow structure + lint/test steps)."""
from __future__ import annotations

import sys
from pathlib import Path

import yaml


def main() -> int:
    cwd = Path.cwd()
    wf_path = cwd / ".github" / "workflows" / "ci.yml"
    if not wf_path.exists():
        print("FAIL: .github/workflows/ci.yml not found", file=sys.stderr)
        return 1

    raw = wf_path.read_text(encoding="utf-8")
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        print(f"FAIL: Invalid YAML in .github/workflows/ci.yml: {exc}", file=sys.stderr)
        return 1

    if not isinstance(data, dict):
        print("FAIL: Workflow YAML root must be a mapping", file=sys.stderr)
        return 1

    # Note: PyYAML 1.1 parses bare `on:` as boolean True
    triggers = data.get("on") if "on" in data else data.get(True)
    if not triggers:
        print("FAIL: Workflow must define 'on:' triggers (push / pull_request)", file=sys.stderr)
        return 1

    jobs = data.get("jobs")
    if not isinstance(jobs, dict) or not jobs:
        print("FAIL: Workflow must define a non-empty 'jobs:' mapping", file=sys.stderr)
        return 1

    has_checkout = False
    has_setup_python = False
    has_ruff = False
    has_pytest = False

    for job_name, job in jobs.items():
        if not isinstance(job, dict):
            print(f"FAIL: Job '{job_name}' must be a mapping", file=sys.stderr)
            return 1
        if not job.get("runs-on"):
            print(f"FAIL: Job '{job_name}' is missing 'runs-on'", file=sys.stderr)
            return 1
        steps = job.get("steps")
        if not isinstance(steps, list) or not steps:
            print(f"FAIL: Job '{job_name}' must define a non-empty 'steps' list", file=sys.stderr)
            return 1
        for step in steps:
            if not isinstance(step, dict):
                continue
            uses = str(step.get("uses", ""))
            run_cmd = str(step.get("run", ""))
            if uses.startswith("actions/checkout@"):
                has_checkout = True
            if uses.startswith("actions/setup-python@"):
                has_setup_python = True
            if "ruff" in run_cmd:
                has_ruff = True
            if "pytest" in run_cmd:
                has_pytest = True

    errors: list[str] = []
    if not has_checkout:
        errors.append("Missing actions/checkout step")
    if not has_setup_python:
        errors.append("Missing actions/setup-python step")
    if not has_ruff:
        errors.append("Missing ruff lint command in workflow steps")
    if list(cwd.glob("test_*.py")) and not has_pytest:
        errors.append("Workspace has test_*.py files but workflow is missing a pytest step")

    if errors:
        print("FAIL: GitHub Actions workflow validation failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"PASS: .github/workflows/ci.yml validated ({len(jobs)} job(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

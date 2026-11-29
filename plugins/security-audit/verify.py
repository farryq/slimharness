"""Deterministic local verifier for security-audit plugin (AST + secret regex + pytest regression check)."""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

SECRET_PATTERNS = [
    ("hardcoded-openai-key", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("hardcoded-github-token", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("hardcoded-aws-key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("hardcoded-private-key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]

PLACEHOLDER_TOKENS = ("your_", "example", "changeme", "dummy", "placeholder", "test_key", "xxx")

ASSIGN_SECRET_RE = re.compile(
    r"""(?i)\b(?:api_key|secret_key|password|passwd|auth_token|access_token)\b\s*=\s*["']([^"']{12,})["']"""
)


def _scan_python_file(path: Path) -> list[str]:
    findings: list[str] = []
    source = path.read_text(encoding="utf-8")

    for lineno, line in enumerate(source.splitlines(), start=1):
        for rule, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                findings.append(f"{path.name}:{lineno} [{rule}] Hardcoded credential pattern detected")
        m = ASSIGN_SECRET_RE.search(line)
        if m:
            val_lower = m.group(1).lower()
            if not any(tok in val_lower for tok in PLACEHOLDER_TOKENS):
                findings.append(f"{path.name}:{lineno} [hardcoded-secret] Hardcoded secret literal assigned")

    try:
        tree = ast.parse(source, filename=path.name)
    except SyntaxError as exc:
        return [f"{path.name}:{exc.lineno} [syntax-error] {exc.msg}"]

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        # eval(...) / exec(...)
        if isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec"}:
            findings.append(f"{path.name}:{node.lineno} [unsafe-{node.func.id}] Avoid dynamic {node.func.id}()")

        # os.system(...)
        if (
            isinstance(node.func, ast.Attribute)
            and node.func.attr == "system"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "os"
        ):
            findings.append(f"{path.name}:{node.lineno} [os-system] Use subprocess.run([...], shell=False)")

        # subprocess.*(..., shell=True)
        if (
            isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "subprocess"
        ):
            for kw in node.keywords:
                if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                    findings.append(f"{path.name}:{node.lineno} [subprocess-shell-true] shell=True is forbidden")

        # pickle.loads(...) / pickle.load(...)
        if (
            isinstance(node.func, ast.Attribute)
            and node.func.attr in {"load", "loads"}
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "pickle"
        ):
            findings.append(f"{path.name}:{node.lineno} [unsafe-pickle] Unsafe pickle deserialization")

        # yaml.load(...) without SafeLoader
        if (
            isinstance(node.func, ast.Attribute)
            and node.func.attr == "load"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "yaml"
        ):
            has_safe_loader = any(
                kw.arg == "Loader"
                and isinstance(kw.value, (ast.Name, ast.Attribute))
                and ("SafeLoader" in ast.dump(kw.value))
                for kw in node.keywords
            )
            if not has_safe_loader:
                findings.append(f"{path.name}:{node.lineno} [unsafe-yaml-load] Use yaml.safe_load()")

        # cursor.execute(f"...") / .execute("..." + x) / .execute("..." % x)
        if isinstance(node.func, ast.Attribute) and node.func.attr == "execute" and node.args:
            first_arg = node.args[0]
            if isinstance(first_arg, ast.JoinedStr):
                findings.append(f"{path.name}:{node.lineno} [sql-injection] f-string in SQL execute()")
            elif isinstance(first_arg, ast.BinOp) and isinstance(first_arg.op, (ast.Add, ast.Mod)):
                findings.append(f"{path.name}:{node.lineno} [sql-injection] String interpolation in SQL execute()")

    return findings


def main() -> int:
    cwd = Path.cwd()
    report_path = cwd / "security_report.json"
    if not report_path.exists():
        print("FAIL: security_report.json not found", file=sys.stderr)
        return 1

    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"FAIL: security_report.json is invalid JSON: {exc}", file=sys.stderr)
        return 1

    if not isinstance(report, dict):
        print("FAIL: security_report.json must be a JSON object", file=sys.stderr)
        return 1
    if not isinstance(report.get("passed"), bool):
        print("FAIL: security_report.json must include boolean 'passed'", file=sys.stderr)
        return 1
    if not isinstance(report.get("summary"), str) or not report["summary"].strip():
        print("FAIL: security_report.json must include non-empty 'summary'", file=sys.stderr)
        return 1
    if not isinstance(report.get("findings"), list):
        print("FAIL: security_report.json must include list 'findings'", file=sys.stderr)
        return 1

    py_files = sorted(p for p in cwd.glob("*.py") if p.name != "verify.py")
    if not py_files:
        print("FAIL: No Python files found to audit", file=sys.stderr)
        return 1

    all_findings: list[str] = []
    for py_file in py_files:
        all_findings.extend(_scan_python_file(py_file))

    if all_findings:
        print("FAIL: Deterministic security audit detected vulnerabilities:", file=sys.stderr)
        for item in all_findings:
            print(f"  - {item}", file=sys.stderr)
        return 1

    if report["passed"] is not True:
        print("FAIL: security_report.json reports passed=false; resolve findings and re-audit", file=sys.stderr)
        return 1

    # Re-run pytest if tests exist so security fixes cannot silently break functionality
    if list(cwd.glob("test_*.py")):
        proc = subprocess.run([sys.executable, "-m", "pytest", "-q"], capture_output=True, text=True)
        if proc.returncode != 0:
            print("FAIL: pytest regressed after security fixes:", file=sys.stderr)
            print(proc.stdout + proc.stderr, file=sys.stderr)
            return 1

    print(f"PASS: security-audit verified {len(py_files)} Python file(s) with 0 high-severity findings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

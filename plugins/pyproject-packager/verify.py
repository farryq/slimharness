"""Deterministic local verifier for pyproject-packager plugin (tomllib + module anti-hallucination)."""
from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

PEP508_NAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?$")


def main() -> int:
    cwd = Path.cwd()
    pyproject_path = cwd / "pyproject.toml"
    if not pyproject_path.exists():
        print("FAIL: pyproject.toml not found", file=sys.stderr)
        return 1

    try:
        data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        print(f"FAIL: Invalid TOML syntax in pyproject.toml: {exc}", file=sys.stderr)
        return 1

    build_sys = data.get("build-system")
    if not isinstance(build_sys, dict) or not build_sys.get("requires") or not build_sys.get("build-backend"):
        print("FAIL: [build-system] must define 'requires' and 'build-backend'", file=sys.stderr)
        return 1

    project = data.get("project")
    if not isinstance(project, dict):
        print("FAIL: Missing [project] table in pyproject.toml", file=sys.stderr)
        return 1

    name = project.get("name", "")
    if not isinstance(name, str) or not PEP508_NAME_RE.match(name):
        print(f"FAIL: Invalid [project].name: {name!r}", file=sys.stderr)
        return 1

    version = project.get("version", "")
    if not isinstance(version, str) or not re.match(r"^\d+\.\d+\.\d+", version):
        print(f"FAIL: Invalid [project].version (expected semver): {version!r}", file=sys.stderr)
        return 1

    description = project.get("description", "")
    if not isinstance(description, str) or not description.strip():
        print("FAIL: Missing non-empty [project].description", file=sys.stderr)
        return 1

    req_py = project.get("requires-python", "")
    if not isinstance(req_py, str) or "3." not in req_py:
        print(f"FAIL: [project].requires-python must target Python 3.x, got {req_py!r}", file=sys.stderr)
        return 1

    # Anti-hallucination: verify any declared py-modules actually exist in workspace
    tool_setuptools = data.get("tool", {}).get("setuptools", {})
    if isinstance(tool_setuptools, dict) and "py-modules" in tool_setuptools:
        py_modules = tool_setuptools["py-modules"]
        if not isinstance(py_modules, list):
            print("FAIL: [tool.setuptools].py-modules must be a list", file=sys.stderr)
            return 1
        for mod in py_modules:
            if not (cwd / f"{mod}.py").exists():
                print(f"FAIL: Declared py-module '{mod}' does not exist in workspace ({mod}.py missing)", file=sys.stderr)
                return 1

    # Anti-hallucination: verify any declared console scripts reference an existing workspace module
    scripts = project.get("scripts", {})
    if isinstance(scripts, dict):
        for cmd_name, target in scripts.items():
            if not isinstance(target, str) or ":" not in target:
                print(f"FAIL: Invalid script target for {cmd_name!r}: {target!r}", file=sys.stderr)
                return 1
            mod_part = target.split(":", 1)[0].split(".")[0]
            if not ((cwd / f"{mod_part}.py").exists() or (cwd / mod_part / "__init__.py").exists() or (cwd / "src" / mod_part / "__init__.py").exists()):
                print(f"FAIL: Script '{cmd_name}' references missing module '{mod_part}'", file=sys.stderr)
                return 1

    print(f"PASS: pyproject.toml valid for package '{name}' v{version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

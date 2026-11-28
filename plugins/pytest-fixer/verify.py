"""Deterministic verifier for pytest-fixer plugin: runs pytest in the current workspace."""

import subprocess
import sys

proc = subprocess.run([sys.executable, "-m", "pytest", "-q"], check=False)
sys.exit(proc.returncode)

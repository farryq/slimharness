import sys
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from slimharness.cli import app
from slimharness.client import LLMResponse, ModelTier
from slimharness.ledger import simulate_snowball_baseline
from slimharness.parser import ParsedFile, parse_structured_files, safe_write_files
from slimharness.repair import build_minimal_repair_prompt, extract_error_files
from slimharness.runner import run_pipeline
from slimharness.verifier import run_verifier

runner = CliRunner()


def test_parser_xml_and_markdown_and_traversal_block(tmp_path: Path):
    xml_out = '<file path="app/main.py">\nprint("hi")\n</file>\n<file path="tests/t.py">\nassert True\n</file>'
    parsed = parse_structured_files(xml_out)
    assert [p.path for p in parsed] == ["app/main.py", "tests/t.py"]

    written = safe_write_files(parsed, tmp_path)
    assert len(written) == 2
    assert (tmp_path / "app/main.py").read_text(encoding="utf-8").strip() == 'print("hi")'

    # Reject path traversal
    with pytest.raises(ValueError):
        safe_write_files([ParsedFile(path="../escape.py", content="bad")], tmp_path)
    with pytest.raises(ValueError):
        safe_write_files([ParsedFile(path="/etc/passwd", content="bad")], tmp_path)

    # Markdown header fence fallback
    md_out = "### FILE: hello.py\n```python\nx = 1\n```\n"
    md_parsed = parse_structured_files(md_out)
    assert len(md_parsed) == 1 and md_parsed[0].path == "hello.py"


def test_repair_extracts_only_implicated_files(tmp_path: Path):
    (tmp_path / "a.py").write_text("def add(x, y): return x - y\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("def unused(): pass\n", encoding="utf-8")
    (tmp_path / "c.py").write_text("def other(): pass\n", encoding="utf-8")

    err = "FAILED test_a.py::test_add - AssertionError in a.py:1"
    sliced = extract_error_files(err, ["a.py", "b.py", "c.py"], max_files=2)
    assert sliced == ["a.py"]

    prompt = build_minimal_repair_prompt(
        goal_summary="Fix add()",
        error_summary=err,
        workdir=tmp_path,
        target_rel_paths=sliced,
    )
    assert '<file path="a.py">' in prompt
    assert '<file path="b.py">' not in prompt


def test_verifier_passes_and_fails(tmp_path: Path):
    ok = run_verifier("python3 -c 'print(42)'", tmp_path)
    assert ok.passed is True
    assert "42" in ok.summary

    bad = run_verifier("python3 -c 'import sys; sys.exit(2)'", tmp_path)
    assert bad.passed is False
    assert bad.exit_code == 2


def test_end_to_end_pipeline_with_mock_llm_repair_and_savings(tmp_path: Path):
    """Verify full loop: One-Shot (buggy) -> Verify (fail) -> Minimal-Slice Repair -> Pass -> >95% savings."""
    pipeline_path = tmp_path / "pipeline.yaml"
    pipeline_path.write_text(
        yaml.safe_dump(
            {
                "name": "mock-math",
                "description": "Implement add(a, b)",
                "prompt": "Create math_mod.py and test_math.py",
                "verify_command": f"{sys.executable} -m pytest -q",
                "max_repairs": 2,
                "baseline_turns": 50,
                "primary_tier": {
                    "name": "mock-fast",
                    "base_url": "https://api.openai.com/v1",
                    "api_key": "YOUR_API_KEY",
                    "model": "mock-fast-1",
                    "input_per_1m": 0.2,
                    "output_per_1m": 0.8,
                },
            }
        ),
        encoding="utf-8",
    )

    class MockCaller:
        def __init__(self) -> None:
            self.calls = 0

        def complete(self, tier: ModelTier, system_prompt: str, user_prompt: str) -> LLMResponse:
            self.calls += 1
            if self.calls == 1:
                # Intentional bug on one-shot
                content = (
                    '<file path="math_mod.py">\ndef add(a, b):\n    return a - b\n</file>\n'
                    '<file path="test_math.py">\nfrom math_mod import add\ndef test_add():\n    assert add(2, 3) == 5\n</file>'
                )
            else:
                # Minimal-slice repair fixes only math_mod.py
                assert "math_mod.py" in user_prompt
                content = '<file path="math_mod.py">\ndef add(a, b):\n    return a + b\n</file>'
            return LLMResponse(
                content=content,
                model=tier.model,
                tier_name=tier.name,
                prompt_tokens=600,
                completion_tokens=150,
                total_tokens=750,
                cost_usd=0.00024,
                latency_ms=120,
            )

    work = tmp_path / "out"
    outcome = run_pipeline(pipeline_path, workdir=work, caller=MockCaller())
    assert outcome.success is True
    assert outcome.report.calls == 2
    assert outcome.report.slim_total_tokens == 1500
    assert outcome.report.tokens_saved_pct > 95.0


def test_cli_benchmark_and_baseline_math():
    tokens, cost = simulate_snowball_baseline(turns=50)
    assert tokens > 1_500_000
    assert cost > 4.0

    res = runner.invoke(app, ["benchmark"])
    assert res.exit_code == 0
    assert "1,720,000" in res.stdout
    assert "-99.8%" in res.stdout

import json
import subprocess
import sys
from pathlib import Path

from typer.testing import CliRunner

from slimharness.cli import app
from slimharness.client import LLMResponse, ModelTier
from slimharness.plugins import discover_plugins, get_plugin, run_plugin_pipe

runner = CliRunner()


def test_discover_all_5_builtin_plugins_and_cli_list():
    plugins = discover_plugins()
    names = {p.name for p in plugins}
    assert {
        "code-scaffold",
        "pytest-fixer",
        "doc-to-json",
        "i18n-translator",
        "pr-diff-review",
    }.issubset(names)

    for p in plugins:
        pdir = Path(p.plugin_dir)
        assert (pdir / "plugin.yaml").exists()
        assert (pdir / "prompt.md").exists()
        assert (pdir / p.verify_script).exists()

    res = runner.invoke(app, ["plugins", "list"])
    assert res.exit_code == 0
    assert "code-scaffold" in res.stdout
    assert "pr-diff-review" in res.stdout


def test_i18n_translator_verifier_catches_placeholder_loss(tmp_path: Path):
    plugin = get_plugin("i18n-translator")
    verify_py = Path(plugin.plugin_dir) / plugin.verify_script

    (tmp_path / "source.json").write_text(
        json.dumps({"welcome": "Hello {user}, you have {count} items."}), encoding="utf-8"
    )
    # Missing {count} placeholder -> must fail
    (tmp_path / "translated.json").write_text(
        json.dumps({"welcome": "你好 {user}，你有新消息。"}), encoding="utf-8"
    )
    bad = subprocess.run([sys.executable, str(verify_py)], cwd=tmp_path, capture_output=True, text=True)
    assert bad.returncode != 0
    assert "PLACEHOLDER MISMATCH" in bad.stderr

    # Preserved placeholders -> must pass
    (tmp_path / "translated.json").write_text(
        json.dumps({"welcome": "你好 {user}，你有 {count} 条项目。"}), encoding="utf-8"
    )
    ok = subprocess.run([sys.executable, str(verify_py)], cwd=tmp_path, capture_output=True, text=True)
    assert ok.returncode == 0


def test_doc_to_json_and_pr_diff_review_verifiers(tmp_path: Path):
    # doc-to-json
    doc_dir = tmp_path / "doc"
    doc_dir.mkdir()
    doc_plugin = get_plugin("doc-to-json")
    (doc_dir / "extracted.json").write_text(json.dumps({"id": "MSA-1"}), encoding="utf-8")
    res_doc = subprocess.run(
        [sys.executable, str(Path(doc_plugin.plugin_dir) / doc_plugin.verify_script)],
        cwd=doc_dir,
        capture_output=True,
        text=True,
    )
    assert res_doc.returncode == 0

    # pr-diff-review
    pr_dir = tmp_path / "pr"
    pr_dir.mkdir()
    pr_plugin = get_plugin("pr-diff-review")
    (pr_dir / "review.json").write_text(
        json.dumps(
            {
                "summary": "Found one SQL injection risk in auth handler.",
                "approved": False,
                "findings": [
                    {
                        "severity": "high",
                        "file": "auth.py",
                        "issue": "Unsanitized string interpolation in SQL query.",
                        "fix": "Use parameterized SQL bindings.",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    res_pr = subprocess.run(
        [sys.executable, str(Path(pr_plugin.plugin_dir) / pr_plugin.verify_script)],
        cwd=pr_dir,
        capture_output=True,
        text=True,
    )
    assert res_pr.returncode == 0


def test_pipe_chains_code_scaffold_into_pytest_fixer_end_to_end(tmp_path: Path):
    """End-to-end mock test: code-scaffold outputs buggy module -> feeds pytest-fixer -> auto-repairs -> passes!"""
    spec_file = tmp_path / "SPEC.md"
    spec_file.write_text("Implement multiply(a, b) in calc.py and tests in test_calc.py.", encoding="utf-8")

    class PipeMockCaller:
        def __init__(self) -> None:
            self.calls = 0

        def complete(self, tier: ModelTier, system_prompt: str, user_prompt: str) -> LLMResponse:
            self.calls += 1
            if self.calls == 1:
                # Step 1 (code-scaffold): compiles cleanly, passes code-scaffold/verify.py, but has a bug
                content = (
                    '<file path="calc.py">\ndef multiply(a: int, b: int) -> int:\n    return a + b\n</file>\n'
                    '<file path="test_calc.py">\nfrom calc import multiply\ndef test_mul():\n    assert multiply(3, 4) == 12\n</file>'
                )
            else:
                # Step 2 (pytest-fixer): receives calc.py + test_calc.py automatically from step 1!
                assert "calc.py" in user_prompt
                assert "test_calc.py" in user_prompt
                content = '<file path="calc.py">\ndef multiply(a: int, b: int) -> int:\n    return a * b\n</file>'
            return LLMResponse(
                content=content,
                model=tier.model,
                tier_name=tier.name,
                prompt_tokens=450,
                completion_tokens=150,
                total_tokens=600,
                cost_usd=0.00021,
                latency_ms=85,
            )

    tier = ModelTier(name="mock-fast", model="mock-1", api_key="YOUR_API_KEY")
    outcome = run_plugin_pipe(
        ["code-scaffold", "pytest-fixer"],
        workdir=tmp_path / "pipe_work",
        primary_tier=tier,
        input_files=[spec_file],
        caller=PipeMockCaller(),
    )

    assert outcome.success is True
    assert len(outcome.steps) == 2
    assert outcome.steps[0].plugin_name == "code-scaffold" and outcome.steps[0].passed is True
    assert outcome.steps[1].plugin_name == "pytest-fixer" and outcome.steps[1].passed is True
    assert outcome.report.slim_total_tokens == 1200
    assert outcome.report.tokens_saved_pct > 95.0

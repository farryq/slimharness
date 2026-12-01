import json
from pathlib import Path

from typer.testing import CliRunner

from slimharness.cli import app
from slimharness.client import LLMResponse, ModelTier
from slimharness.plugins import (
    VERIFIED_RECIPES,
    build_catalog,
    discover_plugins,
    doctor_registry,
    plan_pipeline,
    run_plugin_pipe,
    validate_pipe_compatibility,
)

runner = CliRunner()


def test_registry_doctor_is_100_percent_healthy():
    expected_count = len(discover_plugins())
    assert expected_count >= 24

    rep = doctor_registry()
    assert rep.plugins_checked == expected_count
    assert rep.healthy is True
    assert rep.issues == []

    res = runner.invoke(app, ["plugins", "doctor"])
    assert res.exit_code == 0
    assert "Registry healthy" in res.stdout


def test_all_verified_recipes_pass_compatibility_check():
    for recipe in VERIFIED_RECIPES:
        compat = validate_pipe_compatibility(recipe["plugins"])
        assert compat.compatible is True, f"Recipe {recipe['id']} failed: {compat.issues}"
        assert compat.estimated_total_tokens > 0


def test_incompatible_chain_is_blocked_before_llm_call():
    # pytest-fixer requires python-code/python-tests, which doc-to-json does NOT produce
    bad = validate_pipe_compatibility(["doc-to-json", "pytest-fixer"])
    assert bad.compatible is False
    assert any(i.code == "missing-upstream-contract" for i in bad.issues)

    # lint-fixer requires python-code, which spec-normalizer does NOT produce
    bad_lint = validate_pipe_compatibility(["spec-normalizer", "lint-fixer"])
    assert bad_lint.compatible is False

    # Unknown plugin
    unknown = validate_pipe_compatibility(["nonexistent-plugin"])
    assert unknown.compatible is False
    assert any(i.code == "unknown-plugin" for i in unknown.issues)

    res = runner.invoke(app, ["plugins", "check", "doc-to-json", "pytest-fixer"])
    assert res.exit_code == 1


def test_catalog_json_and_planner_auto_assembly():
    expected_count = len(discover_plugins())
    cat = build_catalog()
    assert cat["plugin_count"] == expected_count
    assert len(cat["verified_recipes"]) >= 6

    res_cat = runner.invoke(app, ["catalog", "--json"])
    assert res_cat.exit_code == 0
    parsed = json.loads(res_cat.stdout)
    assert parsed["plugin_count"] == expected_count

    # English goal -> auto-assembles compatible chain in exact right order (pytest-fixer -> lint-fixer -> security -> package -> ci -> readme!)
    plan_en = plan_pipeline(
        "Turn idea into spec, scaffold python module, fix pytest tests, run ruff lint, security audit, package pyproject, add GitHub Actions CI, and write README"
    )
    assert plan_en.plugins == [
        "spec-normalizer",
        "code-scaffold",
        "pytest-fixer",
        "lint-fixer",
        "security-audit",
        "pyproject-packager",
        "github-actions-ci",
        "readme-doc-gen",
    ]
    assert plan_en.compatibility.compatible is True

    # Chinese goal -> auto-assembles compatible 2-plugin chain
    plan_zh = plan_pipeline("抽取合同为JSON并翻译成中文")
    assert plan_zh.plugins == ["doc-to-json", "i18n-translator"]
    assert plan_zh.compatibility.compatible is True

    # Research rigor goal -> auto-assembles claim-verifier -> blind-adjudicator -> method-card-distiller -> latex-table
    plan_res = plan_pipeline("对实验报告做证据对账验真、盲评裁决、提炼招式卡并生成论文表格")
    assert plan_res.plugins == [
        "claim-verifier",
        "blind-adjudicator",
        "method-card-distiller",
        "latex-table",
    ]
    assert plan_res.compatibility.compatible is True

    # Data -> figforge -> LaTeX ecosystem bridge auto-assembly
    plan_eco = plan_pipeline("数据清洗后用科研配图并生成论文表格")
    assert plan_eco.plugins == ["data-cleaner", "figforge-plotter", "latex-table"]
    assert plan_eco.compatibility.compatible is True


def test_full_6_stage_lifecycle_pipe_with_anti_snowball_filtering(tmp_path: Path):
    """End-to-end 6-stage pipe proving zero conflicts, real ruff/pytest verification, and inputs filtering."""
    idea = tmp_path / "idea.txt"
    idea.write_text("Build a tiny `adder.py` with add(a, b) and pytest tests.", encoding="utf-8")

    class SixStageMockCaller:
        def __init__(self) -> None:
            self.step = 0

        def complete(self, tier: ModelTier, system_prompt: str, user_prompt: str) -> LLMResponse:
            self.step += 1
            if self.step == 1:
                # spec-normalizer
                content = (
                    '<file path="SPEC.md">\n'
                    "# Spec: Adder\n"
                    "## Requirements\n- Implement `add(a: int, b: int) -> int` in `adder.py`.\n"
                    "## Edge Cases\n- Negative numbers.\n"
                    "## Acceptance\n- `pytest` passes.\n"
                    "</file>"
                )
            elif self.step == 2:
                # code-scaffold: receives SPEC.md, NOT idea.txt (inputs filter!)
                assert '<artifact path="SPEC.md">' in user_prompt
                assert '<artifact path="idea.txt">' not in user_prompt
                content = (
                    '<file path="adder.py">\nimport os\n\n\ndef add(a: int, b: int) -> int:\n    return a - b\n</file>\n'
                    '<file path="test_adder.py">\nfrom adder import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n</file>'
                )
            elif self.step == 3:
                # pytest-fixer: fixes logic bug (leaves unused `import os` for lint-fixer!)
                assert '<artifact path="idea.txt">' not in user_prompt
                content = '<file path="adder.py">\nimport os\ndef add(a: int, b: int) -> int:\n    return a + b\n</file>'
            elif self.step == 4:
                # lint-fixer: removes unused `import os` and keeps pytest green!
                assert '<artifact path="SPEC.md">' not in user_prompt
                content = '<file path="adder.py">\ndef add(a: int, b: int) -> int:\n    return a + b\n</file>'
            elif self.step == 5:
                # readme-doc-gen: references real module `adder.py`
                content = (
                    '<file path="README.md">\n'
                    "# Adder\n\n```python\nfrom adder import add\nassert add(2, 3) == 5\n```\n"
                    "</file>"
                )
            else:
                # pr-diff-review: outputs valid structured review.json
                content = (
                    '<file path="review.json">\n'
                    '{"summary": "Clean, tested, lint-free implementation.", "approved": true, "findings": []}\n'
                    "</file>"
                )
            return LLMResponse(
                content=content,
                model=tier.model,
                tier_name=tier.name,
                prompt_tokens=350,
                completion_tokens=120,
                total_tokens=470,
                cost_usd=0.00016,
                latency_ms=40,
            )

    tier = ModelTier(name="mock-fast", model="mock-1", api_key="YOUR_API_KEY")
    outcome = run_plugin_pipe(
        [
            "spec-normalizer",
            "code-scaffold",
            "pytest-fixer",
            "lint-fixer",
            "readme-doc-gen",
            "pr-diff-review",
        ],
        workdir=tmp_path / "lifecycle_out",
        primary_tier=tier,
        input_files=[idea],
        caller=SixStageMockCaller(),
    )

    assert outcome.success is True
    assert len(outcome.steps) == 6
    assert all(s.passed for s in outcome.steps)
    assert outcome.report.tokens_saved_pct > 99.0


def test_llms_txt_exists_at_repo_root():
    llms_path = Path(__file__).resolve().parents[1] / "llms.txt"
    assert llms_path.exists()
    content = llms_path.read_text(encoding="utf-8")
    assert "slimharness catalog --json" in content
    assert "slimharness plugins doctor" in content


def test_pipe_dry_run_cli_requires_zero_api_keys():
    res = runner.invoke(
        app,
        [
            "pipe",
            "spec-normalizer",
            "code-scaffold",
            "pytest-fixer",
            "lint-fixer",
            "security-audit",
            "pyproject-packager",
            "github-actions-ci",
            "readme-doc-gen",
            "pr-diff-review",
            "--dry-run",
            "--json",
        ],
    )
    assert res.exit_code == 0
    data = json.loads(res.stdout)
    assert data["compatible"] is True
    assert len(data["steps"]) == 9
    assert data["projected_savings_pct"] > 95.0


def test_pipe_resume_skips_completed_prefix_steps(tmp_path: Path):
    spec_file = tmp_path / "SPEC.md"
    spec_file.write_text("Implement double(x) in dbl.py and test_dbl.py", encoding="utf-8")
    work = tmp_path / "resume_work"

    class FirstRunFailsStep2:
        def __init__(self) -> None:
            self.calls = 0

        def complete(self, tier: ModelTier, system_prompt: str, user_prompt: str) -> LLMResponse:
            self.calls += 1
            if self.calls == 1:
                content = (
                    '<file path="dbl.py">\ndef double(x: int) -> int:\n    return x + 1\n</file>\n'
                    '<file path="test_dbl.py">\nfrom dbl import double\ndef test_d():\n    assert double(3) == 6\n</file>'
                )
            else:
                # Keep failing pytest-fixer on run #1
                content = '<file path="dbl.py">\ndef double(x: int) -> int:\n    return x + 1\n</file>'
            return LLMResponse(
                content=content,
                model=tier.model,
                tier_name=tier.name,
                prompt_tokens=200,
                completion_tokens=80,
                total_tokens=280,
                cost_usd=0.0001,
                latency_ms=20,
            )

    tier = ModelTier(name="mock-fast", model="mock-1", api_key="YOUR_API_KEY")
    run1 = run_plugin_pipe(
        ["code-scaffold", "pytest-fixer"],
        workdir=work,
        primary_tier=tier,
        input_files=[spec_file],
        caller=FirstRunFailsStep2(),
    )
    assert run1.success is False
    assert run1.steps[0].passed is True
    assert (work / ".slimharness_state.json").exists()

    class SecondRunFixesStep2Only:
        def __init__(self) -> None:
            self.calls = 0

        def complete(self, tier: ModelTier, system_prompt: str, user_prompt: str) -> LLMResponse:
            self.calls += 1
            # Must ONLY be called for pytest-fixer (step 2), NOT code-scaffold (step 1)!
            content = '<file path="dbl.py">\ndef double(x: int) -> int:\n    return x * 2\n</file>'
            return LLMResponse(
                content=content,
                model=tier.model,
                tier_name=tier.name,
                prompt_tokens=200,
                completion_tokens=80,
                total_tokens=280,
                cost_usd=0.0001,
                latency_ms=20,
            )

    caller2 = SecondRunFixesStep2Only()
    run2 = run_plugin_pipe(
        ["code-scaffold", "pytest-fixer"],
        workdir=work,
        primary_tier=tier,
        input_files=[spec_file],
        caller=caller2,
        resume=True,
    )
    assert run2.success is True
    assert caller2.calls == 1
    assert run2.steps[0].verify.command == "resume-checkpoint"
    assert run2.steps[1].passed is True

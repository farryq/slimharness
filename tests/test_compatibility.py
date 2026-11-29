import json
from pathlib import Path

from typer.testing import CliRunner

from slimharness.cli import app
from slimharness.plugins import (
    VERIFIED_RECIPES,
    build_catalog,
    doctor_registry,
    plan_pipeline,
    validate_pipe_compatibility,
)

runner = CliRunner()


def test_registry_doctor_is_100_percent_healthy():
    rep = doctor_registry()
    assert rep.plugins_checked == 10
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

    # Unknown plugin
    unknown = validate_pipe_compatibility(["nonexistent-plugin"])
    assert unknown.compatible is False
    assert any(i.code == "unknown-plugin" for i in unknown.issues)

    res = runner.invoke(app, ["plugins", "check", "doc-to-json", "pytest-fixer"])
    assert res.exit_code == 1


def test_catalog_json_and_planner_auto_assembly():
    cat = build_catalog()
    assert cat["plugin_count"] == 10
    assert len(cat["verified_recipes"]) >= 5

    res_cat = runner.invoke(app, ["catalog", "--json"])
    assert res_cat.exit_code == 0
    parsed = json.loads(res_cat.stdout)
    assert parsed["plugin_count"] == 10

    # English goal -> auto-assembles compatible 3-plugin chain
    plan_en = plan_pipeline("Generate a python module, fix pytest tests, and create a Dockerfile")
    assert plan_en.plugins == ["code-scaffold", "pytest-fixer", "dockerfile-gen"]
    assert plan_en.compatibility.compatible is True

    # Chinese goal -> auto-assembles compatible 2-plugin chain
    plan_zh = plan_pipeline("抽取合同为JSON并翻译成中文")
    assert plan_zh.plugins == ["doc-to-json", "i18n-translator"]
    assert plan_zh.compatibility.compatible is True

    res_plan = runner.invoke(app, ["plan", "review diff and generate changelog", "--json"])
    assert res_plan.exit_code == 0
    p_data = json.loads(res_plan.stdout)
    assert p_data["plugins"] == ["pr-diff-review", "changelog-gen"]
    assert p_data["compatibility"]["compatible"] is True


def test_llms_txt_exists_at_repo_root():
    llms_path = Path(__file__).resolve().parents[1] / "llms.txt"
    assert llms_path.exists()
    content = llms_path.read_text(encoding="utf-8")
    assert "slimharness catalog --json" in content
    assert "slimharness plugins doctor" in content

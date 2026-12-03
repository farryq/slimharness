import json
import subprocess
import sys
from pathlib import Path

from typer.testing import CliRunner

from slimharness.cli import app
from slimharness.client import LLMResponse, ModelTier
from slimharness.plugins import discover_plugins, get_plugin, run_plugin_pipe

runner = CliRunner()


def test_discover_all_builtin_plugins_and_cli_list():
    plugins = discover_plugins()
    names = {p.name for p in plugins}
    expected = {
        "spec-normalizer",
        "code-scaffold",
        "pytest-fixer",
        "lint-fixer",
        "security-audit",
        "pyproject-packager",
        "github-actions-ci",
        "readme-doc-gen",
        "doc-to-json",
        "i18n-translator",
        "pr-diff-review",
        "sql-migrator",
        "dockerfile-gen",
        "openapi-spec",
        "claim-verifier",
        "blind-adjudicator",
        "method-card-distiller",
        "failure-memory-ledger",
        "data-cleaner",
        "figforge-plotter",
        "ts-scaffold",
        "vitest-fixer",
        "go-scaffold",
        "go-test-fixer",
        "fastapi-scaffold",
        "api-client-gen",
        "react-component-gen",
        "env-example-gen",
        "latex-table",
        "changelog-gen",
    }
    assert expected.issubset(names)

    for p in plugins:
        pdir = Path(p.plugin_dir)
        assert (pdir / "plugin.yaml").exists()
        assert (pdir / "prompt.md").exists()
        assert (pdir / p.verify_script).exists()

    res = runner.invoke(app, ["plugins", "list"])
    assert res.exit_code == 0
    assert f"{len(plugins)} plugins" in res.stdout
    assert "lint-fixer" in res.stdout

    res_cat = runner.invoke(app, ["plugins", "list", "--category", "research"])
    assert res_cat.exit_code == 0
    assert "latex-table" in res_cat.stdout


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


def test_new_5_plugin_verifiers_pass_and_fail(tmp_path: Path):
    def _run_verify(plugin_name: str, work: Path) -> subprocess.CompletedProcess[str]:
        p = get_plugin(plugin_name)
        return subprocess.run(
            [sys.executable, str(Path(p.plugin_dir) / p.verify_script)],
            cwd=work,
            capture_output=True,
            text=True,
        )

    # 1. sql-migrator
    d1 = tmp_path / "sql"
    d1.mkdir()
    (d1 / "migration.sql").write_text("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT NOT NULL);", encoding="utf-8")
    assert _run_verify("sql-migrator", d1).returncode == 0
    (d1 / "migration.sql").write_text("CREATE TABLE users (id INT);", encoding="utf-8")  # not idempotent on 2nd run
    assert _run_verify("sql-migrator", d1).returncode != 0

    # 2. dockerfile-gen
    d2 = tmp_path / "docker"
    d2.mkdir()
    (d2 / "Dockerfile").write_text("FROM python:3.11-slim\nUSER appuser\nCMD [\"python\", \"app.py\"]\n", encoding="utf-8")
    assert _run_verify("dockerfile-gen", d2).returncode == 0
    (d2 / "Dockerfile").write_text("FROM python:latest\nCMD [\"python\"]\n", encoding="utf-8")
    assert _run_verify("dockerfile-gen", d2).returncode != 0

    # 3. openapi-spec
    d3 = tmp_path / "openapi"
    d3.mkdir()
    (d3 / "openapi.yaml").write_text(
        'openapi: "3.1.0"\ninfo:\n  title: Demo\n  version: "1.0.0"\npaths:\n  /health:\n    get:\n      responses:\n        "200":\n          description: ok\n',
        encoding="utf-8",
    )
    assert _run_verify("openapi-spec", d3).returncode == 0

    # 4. latex-table
    d4 = tmp_path / "latex"
    d4.mkdir()
    (d4 / "table.tex").write_text(
        "\\begin{table}[t]\n\\begin{tabular}{lc}\n\\toprule\nModel & Acc \\\\\n\\midrule\nOurs & \\textbf{91.7} \\\\\n\\bottomrule\n\\end{tabular}\n\\end{table}\n",
        encoding="utf-8",
    )
    assert _run_verify("latex-table", d4).returncode == 0

    # 5. changelog-gen
    d5 = tmp_path / "changelog"
    d5.mkdir()
    (d5 / "RELEASE_NOTES.md").write_text("## [v0.3.0]\n\n### Added\n- 5 new built-in plugins\n", encoding="utf-8")
    assert _run_verify("changelog-gen", d5).returncode == 0


def test_plugins_new_scaffolds_discoverable_plugin(tmp_path: Path):
    res = runner.invoke(app, ["plugins", "new", "my-custom-check", "--category", "security", "--out-dir", str(tmp_path)])
    assert res.exit_code == 0
    found = discover_plugins(tmp_path)
    assert [p.name for p in found] == ["my-custom-check"]
    assert found[0].category == "security"


def test_lifecycle_atomic_verifiers_catch_empty_sections_and_hallucinations(tmp_path: Path):
    def _run(name: str, work: Path) -> subprocess.CompletedProcess[str]:
        p = get_plugin(name)
        return subprocess.run(
            [sys.executable, str(Path(p.plugin_dir) / p.verify_script)],
            cwd=work,
            capture_output=True,
            text=True,
        )

    # 1. spec-normalizer: rejects empty section
    s_dir = tmp_path / "spec"
    s_dir.mkdir()
    (s_dir / "SPEC.md").write_text("# Spec\n## Requirements\n## Edge Cases\n- None\n## Acceptance\n- Pass\n", encoding="utf-8")
    assert _run("spec-normalizer", s_dir).returncode != 0
    (s_dir / "SPEC.md").write_text("# Spec\n## Requirements\n- Add func\n## Edge Cases\n- Zero\n## Acceptance\n- pytest passes\n", encoding="utf-8")
    assert _run("spec-normalizer", s_dir).returncode == 0

    # 2. lint-fixer: rejects unused import, passes clean code + pytest
    l_dir = tmp_path / "lint"
    l_dir.mkdir()
    (l_dir / "mod.py").write_text("import os\ndef inc(x: int) -> int:\n    return x + 1\n", encoding="utf-8")
    assert _run("lint-fixer", l_dir).returncode != 0
    (l_dir / "mod.py").write_text("def inc(x: int) -> int:\n    return x + 1\n", encoding="utf-8")
    (l_dir / "test_mod.py").write_text("from mod import inc\n\n\ndef test_inc():\n    assert inc(1) == 2\n", encoding="utf-8")
    assert _run("lint-fixer", l_dir).returncode == 0

    # 3. readme-doc-gen: rejects hallucinated README that doesn't mention workspace module
    r_dir = tmp_path / "readme"
    r_dir.mkdir()
    (r_dir / "slugify.py").write_text("def slug(s: str) -> str:\n    return s.lower()\n", encoding="utf-8")
    (r_dir / "README.md").write_text("# WrongPkg\n```python\nimport nonexistent\n```\n", encoding="utf-8")
    assert _run("readme-doc-gen", r_dir).returncode != 0
    (r_dir / "README.md").write_text("# Slugify\n```python\nfrom slugify import slug\n```\n", encoding="utf-8")
    assert _run("readme-doc-gen", r_dir).returncode == 0


def test_shippable_last_mile_verifiers_and_dotfile_preservation(tmp_path: Path):
    from slimharness.parser import parse_structured_files, safe_write_files

    def _run(name: str, work: Path) -> subprocess.CompletedProcess[str]:
        p = get_plugin(name)
        return subprocess.run(
            [sys.executable, str(Path(p.plugin_dir) / p.verify_script)],
            cwd=work,
            capture_output=True,
            text=True,
        )

    # 1. security-audit: blocks eval() and shell=True, passes clean code + pytest
    sec_dir = tmp_path / "sec"
    sec_dir.mkdir()
    (sec_dir / "app.py").write_text("def calc(expr: str):\n    return eval(expr)\n", encoding="utf-8")
    (sec_dir / "security_report.json").write_text(
        json.dumps({"passed": True, "summary": "Claimed clean", "findings": []}), encoding="utf-8"
    )
    bad_sec = _run("security-audit", sec_dir)
    assert bad_sec.returncode != 0
    assert "unsafe-eval" in bad_sec.stderr

    (sec_dir / "app.py").write_text("def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")
    (sec_dir / "test_app.py").write_text("from app import add\ndef test_add():\n    assert add(1, 2) == 3\n", encoding="utf-8")
    assert _run("security-audit", sec_dir).returncode == 0

    # 2. pyproject-packager: blocks hallucinated py-modules, passes grounded pyproject.toml
    pkg_dir = tmp_path / "pkg"
    pkg_dir.mkdir()
    (pkg_dir / "calc.py").write_text("def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")
    (pkg_dir / "pyproject.toml").write_text(
        '[build-system]\nrequires = ["setuptools>=68"]\nbuild-backend = "setuptools.build_meta"\n\n'
        '[project]\nname = "demo-calc"\nversion = "0.1.0"\ndescription = "Demo"\nrequires-python = ">=3.11"\n\n'
        '[tool.setuptools]\npy-modules = ["ghost_module"]\n',
        encoding="utf-8",
    )
    assert _run("pyproject-packager", pkg_dir).returncode != 0

    (pkg_dir / "pyproject.toml").write_text(
        '[build-system]\nrequires = ["setuptools>=68"]\nbuild-backend = "setuptools.build_meta"\n\n'
        '[project]\nname = "demo-calc"\nversion = "0.1.0"\ndescription = "Demo"\nrequires-python = ">=3.11"\n\n'
        '[tool.setuptools]\npy-modules = ["calc"]\n',
        encoding="utf-8",
    )
    assert _run("pyproject-packager", pkg_dir).returncode == 0

    # 3. github-actions-ci: preserves leading dot in `.github/workflows/ci.yml` and validates steps
    ci_dir = tmp_path / "ci"
    ci_dir.mkdir()
    (ci_dir / "test_calc.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    parsed = parse_structured_files(
        '<file path=".github/workflows/ci.yml">\n'
        "name: CI\n"
        "on:\n  push:\n    branches: [main]\n  pull_request:\n"
        "jobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n"
        "      - uses: actions/checkout@v4\n"
        "      - uses: actions/setup-python@v5\n        with:\n          python-version: '3.11'\n"
        "      - run: ruff check .\n"
        "      - run: pytest -v\n"
        "</file>"
    )
    assert parsed[0].path == ".github/workflows/ci.yml"
    safe_write_files(parsed, ci_dir)
    assert (ci_dir / ".github" / "workflows" / "ci.yml").exists()
    assert _run("github-actions-ci", ci_dir).returncode == 0


def test_research_rigor_verifiers_enforce_anti_gaming_and_low_signal_breakers(tmp_path: Path):
    def _run(name: str, work: Path) -> subprocess.CompletedProcess[str]:
        p = get_plugin(name)
        return subprocess.run(
            [sys.executable, str(Path(p.plugin_dir) / p.verify_script)],
            cwd=work,
            capture_output=True,
            text=True,
        )

    # 1. claim-verifier: rejects hallucinated quote & circular self-citation, passes verbatim grounded quote
    c_dir = tmp_path / "claims"
    c_dir.mkdir()
    (c_dir / "exp.md").write_text("Run 1 achieved 94.2% accuracy with 1,240 tokens.\n", encoding="utf-8")
    (c_dir / "claims.jsonl").write_text(
        json.dumps(
            {
                "claim_id": "C-1",
                "statement": "Accuracy reached 99.9%",
                "evidence_tier": "V2",
                "evidence_file": "exp.md",
                "evidence_quote": "99.9% accuracy",
                "reproducible": True,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert _run("claim-verifier", c_dir).returncode != 0

    (c_dir / "claims.jsonl").write_text(
        json.dumps(
            {
                "claim_id": "C-1",
                "statement": "Accuracy reached 94.2% at 1,240 tokens",
                "evidence_tier": "V2",
                "evidence_file": "exp.md",
                "evidence_quote": "94.2% accuracy with 1,240 tokens",
                "reproducible": True,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert _run("claim-verifier", c_dir).returncode == 0

    # 2. blind-adjudicator: fail-closed blocks APPROVE on protected paths (verify.py / constitution.json)
    a_dir = tmp_path / "adj"
    a_dir.mkdir()
    (a_dir / "adjudication.json").write_text(
        json.dumps(
            {
                "proposal_id": "P-1",
                "target_paths": ["plugins/claim-verifier/verify.py"],
                "verdict": "APPROVE",
                "independent_checks": [{"criterion": "test", "passed": True, "rationale": "ok"}],
                "blocking_objections": [],
            }
        ),
        encoding="utf-8",
    )
    bad_adj = _run("blind-adjudicator", a_dir)
    assert bad_adj.returncode != 0
    assert "FAIL-CLOSED REDLINE" in bad_adj.stderr

    (a_dir / "adjudication.json").write_text(
        json.dumps(
            {
                "proposal_id": "P-1",
                "target_paths": ["plugins/claim-verifier/verify.py"],
                "verdict": "BLOCKED_PROTECTED_PATH",
                "independent_checks": [{"criterion": "redline", "passed": False, "rationale": "Touches verifier"}],
                "blocking_objections": ["Cannot modify verify.py"],
            }
        ),
        encoding="utf-8",
    )
    assert _run("blind-adjudicator", a_dir).returncode == 0

    # 3. method-card-distiller: low-signal circuit breaker rejects V0/V1-only claims, passes V2 grounded card
    m_dir = tmp_path / "card"
    m_dir.mkdir()
    (m_dir / "claims.jsonl").write_text(
        json.dumps({"claim_id": "C-LOW", "evidence_tier": "V1"}) + "\n", encoding="utf-8"
    )
    (m_dir / "METHOD_CARD.md").write_text(
        "# Card\n## Applicability\n- A\n## Core Procedure\n- B\n## Failure Modes\n- C\n## Evidence Index\n- C-LOW\n",
        encoding="utf-8",
    )
    low_res = _run("method-card-distiller", m_dir)
    assert low_res.returncode != 0
    assert "LOW_SIGNAL_REJECTED" in low_res.stderr

    (m_dir / "claims.jsonl").write_text(
        json.dumps({"claim_id": "C-HIGH", "evidence_tier": "V2"}) + "\n", encoding="utf-8"
    )
    (m_dir / "METHOD_CARD.md").write_text(
        "# Card\n## Applicability\n- A\n## Core Procedure\n- B\n## Failure Modes\n- C\n## Evidence Index\n- C-HIGH\n",
        encoding="utf-8",
    )
    assert _run("method-card-distiller", m_dir).returncode == 0

    # 4. failure-memory-ledger: blocks verified_improvement=true when consumed_by is empty
    f_dir = tmp_path / "fm"
    f_dir.mkdir()
    (f_dir / "failure_memory.jsonl").write_text(
        json.dumps(
            {
                "failure_id": "FM-1",
                "root_cause": "Stale pyc cache",
                "reproduction_trigger": "Same-second rewrite",
                "avoidance_rule": "Set PYTHONDONTWRITEBYTECODE=1",
                "consumed_by": [],
                "verified_improvement": True,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    bad_fm = _run("failure-memory-ledger", f_dir)
    assert bad_fm.returncode != 0
    assert "anti-fake-consumption" in bad_fm.stderr

    (f_dir / "failure_memory.jsonl").write_text(
        json.dumps(
            {
                "failure_id": "FM-1",
                "root_cause": "Stale pyc cache",
                "reproduction_trigger": "Same-second rewrite",
                "avoidance_rule": "Set PYTHONDONTWRITEBYTECODE=1",
                "consumed_by": ["run-2026-11-30"],
                "verified_improvement": True,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert _run("failure-memory-ledger", f_dir).returncode == 0


def test_ts_and_ecosystem_bridge_verifiers(tmp_path: Path):
    def _run(name: str, work: Path) -> subprocess.CompletedProcess[str]:
        p = get_plugin(name)
        return subprocess.run(
            [sys.executable, str(Path(p.plugin_dir) / p.verify_script)],
            cwd=work,
            capture_output=True,
            text=True,
        )

    # 1. ts-scaffold: rejects unbalanced braces / missing configs, passes clean TS + Vitest + configs
    ts_dir = tmp_path / "ts"
    ts_dir.mkdir()
    (ts_dir / "package.json").write_text('{"name":"demo","type":"module"}\n', encoding="utf-8")
    (ts_dir / "tsconfig.json").write_text('{"compilerOptions":{"strict":true}}\n', encoding="utf-8")
    (ts_dir / "math.ts").write_text("export function add(a: number, b: number): number { return a + b;\n", encoding="utf-8")
    (ts_dir / "math.test.ts").write_text("import { expect, it } from 'vitest';\nit('adds', () => { expect(1).toBe(1); });\n", encoding="utf-8")
    assert _run("ts-scaffold", ts_dir).returncode != 0

    (ts_dir / "math.ts").write_text("export function add(a: number, b: number): number { return a + b; }\n", encoding="utf-8")
    assert _run("ts-scaffold", ts_dir).returncode == 0

    # 2. vitest-fixer: rejects it.skip(...), passes active expect(...)
    (ts_dir / "math.test.ts").write_text("import { expect, it } from 'vitest';\nit.skip('adds', () => { expect(1).toBe(1); });\n", encoding="utf-8")
    assert _run("vitest-fixer", ts_dir).returncode != 0
    (ts_dir / "math.test.ts").write_text("import { expect, it } from 'vitest';\nit('adds', () => { expect(1).toBe(1); });\n", encoding="utf-8")
    assert _run("vitest-fixer", ts_dir).returncode == 0

    # 3. data-cleaner: executes clean_data.py and validates clean.csv
    dc_dir = tmp_path / "dc"
    dc_dir.mkdir()
    (dc_dir / "clean_data.py").write_text(
        'from pathlib import Path\nPath("clean.csv").write_text("epoch,loss\\n1,0.5\\n2,0.2\\n", encoding="utf-8")\n',
        encoding="utf-8",
    )
    assert _run("data-cleaner", dc_dir).returncode == 0

    # 4. figforge-plotter: rejects hallucinated column name, passes grounded Nature preset
    (dc_dir / "figure.fig.yaml").write_text(
        "style: nature\nkind: line\ndata: clean.csv\nx: epoch\ny: nonexistent_col\ntitle: Loss\nxlabel: Epoch\nylabel: Loss\n",
        encoding="utf-8",
    )
    assert _run("figforge-plotter", dc_dir).returncode != 0

    (dc_dir / "figure.fig.yaml").write_text(
        "style: nature\nkind: line\ndata: clean.csv\nx: epoch\ny: loss\ntitle: Loss Curve\nxlabel: Epoch\nylabel: Loss\n",
        encoding="utf-8",
    )
    assert _run("figforge-plotter", dc_dir).returncode == 0


def test_v1_0_0_six_new_plugin_verifiers(tmp_path: Path):
    def _run(name: str, work: Path) -> subprocess.CompletedProcess[str]:
        p = get_plugin(name)
        return subprocess.run(
            [sys.executable, str(Path(p.plugin_dir) / p.verify_script)],
            cwd=work,
            capture_output=True,
            text=True,
        )

    # 1 & 2. go-scaffold + go-test-fixer
    go_dir = tmp_path / "go"
    go_dir.mkdir()
    (go_dir / "go.mod").write_text("module demo\n\ngo 1.22\n", encoding="utf-8")
    (go_dir / "calc.go").write_text("package demo\n\nfunc Add(a, b int) int { return a + b }\n", encoding="utf-8")
    (go_dir / "calc_test.go").write_text(
        'package demo\n\nimport "testing"\n\nfunc TestAdd(t *testing.T) { if Add(1, 2) != 3 { t.Fatal("bad") } }\n',
        encoding="utf-8",
    )
    assert _run("go-scaffold", go_dir).returncode == 0
    assert _run("go-test-fixer", go_dir).returncode == 0

    # 3. fastapi-scaffold
    fa_dir = tmp_path / "fa"
    fa_dir.mkdir()
    (fa_dir / "app.py").write_text('from fastapi import FastAPI\napp = FastAPI()\n@app.get("/health")\ndef h(): return {"ok": True}\n', encoding="utf-8")
    (fa_dir / "test_app.py").write_text("from fastapi.testclient import TestClient\ndef test_h(): assert True\n", encoding="utf-8")
    assert _run("fastapi-scaffold", fa_dir).returncode == 0

    # 4. react-component-gen: blocks dangerouslySetInnerHTML, passes typed accessible component
    rc_dir = tmp_path / "rc"
    rc_dir.mkdir()
    (rc_dir / "Card.tsx").write_text("export interface CardProps { title: string }\nexport function Card(p: CardProps) { return <div dangerouslySetInnerHTML={{__html: p.title}} />; }\n", encoding="utf-8")
    assert _run("react-component-gen", rc_dir).returncode != 0
    (rc_dir / "Card.tsx").write_text('export interface CardProps { title: string }\nexport function Card(p: CardProps) { return <section><h2>{p.title}</h2><img src="x.png" alt="preview" /></section>; }\n', encoding="utf-8")
    assert _run("react-component-gen", rc_dir).returncode == 0

    # 5. env-example-gen: catches missing referenced env var, passes full coverage
    ev_dir = tmp_path / "ev"
    ev_dir.mkdir()
    (ev_dir / "cfg.py").write_text('import os\nKEY = os.getenv("MY_API_KEY")\n', encoding="utf-8")
    (ev_dir / ".env.example").write_text("OTHER_VAR=1\n", encoding="utf-8")
    assert _run("env-example-gen", ev_dir).returncode != 0
    (ev_dir / ".env.example").write_text("MY_API_KEY=YOUR_API_KEY\n", encoding="utf-8")
    assert _run("env-example-gen", ev_dir).returncode == 0

    # 6. api-client-gen: verifies openapi.yaml path coverage
    ac_dir = tmp_path / "ac"
    ac_dir.mkdir()
    (ac_dir / "openapi.yaml").write_text('openapi: "3.1.0"\ninfo:\n  title: T\n  version: "1.0"\npaths:\n  /items:\n    get:\n      responses:\n        "200":\n          description: ok\n', encoding="utf-8")
    (ac_dir / "api_client.py").write_text('class Client:\n    def list_items(self): return "/items"\n', encoding="utf-8")
    assert _run("api-client-gen", ac_dir).returncode == 0

from __future__ import annotations

import ast
import fnmatch
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from .client import LLMCaller, LLMClient, ModelTier
from .ledger import SavingsReport, TokenLedger, simulate_snowball_baseline
from .parser import parse_structured_files, safe_write_files
from .repair import build_minimal_repair_prompt, extract_error_files
from .runner import DEFAULT_SYSTEM_PROMPT
from .verifier import VerifyResult, run_verifier


class PluginSpec(BaseModel):
    name: str
    version: str = "0.1.0"
    category: str = "general"
    description: str
    estimated_tokens: int = Field(ge=100)
    inputs: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    requires_tags: list[str] = Field(default_factory=list)
    produces_tags: list[str] = Field(default_factory=list)
    compatible_next: list[str] = Field(default_factory=list)
    conflicts_with: list[str] = Field(default_factory=list)
    default_output_file: str | None = None
    verify_script: str = "verify.py"
    max_repairs: int = Field(default=2, ge=0, le=5)
    plugin_dir: str = ""


class CompatibilityIssue(BaseModel):
    severity: Literal["error", "warning"]
    step: str
    code: str
    message: str


class DryRunStep(BaseModel):
    step: int
    plugin_name: str
    category: str
    matched_inputs: list[str]
    expected_outputs: list[str]
    estimated_tokens: int
    verify_script: str


class DryRunReport(BaseModel):
    plugins: list[str]
    compatible: bool
    estimated_total_tokens: int
    baseline_agent_tokens: int
    projected_savings_pct: float
    steps: list[DryRunStep]


class CompatibilityReport(BaseModel):
    plugins: list[str]
    compatible: bool
    estimated_total_tokens: int
    issues: list[CompatibilityIssue] = Field(default_factory=list)


class DoctorReport(BaseModel):
    plugins_checked: int
    healthy: bool
    issues: list[CompatibilityIssue] = Field(default_factory=list)


class PlanResult(BaseModel):
    goal: str
    plugins: list[str]
    command: str
    estimated_tokens: int
    compatibility: CompatibilityReport


class PluginStepResult(BaseModel):
    plugin_name: str
    passed: bool
    written_files: list[str]
    verify: VerifyResult


class PipeOutcome(BaseModel):
    workdir: str
    plugins: list[str]
    success: bool
    steps: list[PluginStepResult]
    report: SavingsReport


VERIFIED_RECIPES: list[dict[str, Any]] = [
    {
        "id": "idea-to-shippable-repo",
        "title": "Idea -> SPEC -> Code -> Pytest -> Ruff Lint -> Security Audit -> pyproject.toml -> GitHub Actions CI -> README -> Review",
        "plugins": [
            "spec-normalizer",
            "code-scaffold",
            "pytest-fixer",
            "lint-fixer",
            "security-audit",
            "pyproject-packager",
            "github-actions-ci",
            "readme-doc-gen",
            "pr-diff-review",
        ],
        "command": (
            "slimharness pipe spec-normalizer code-scaffold pytest-fixer lint-fixer "
            "security-audit pyproject-packager github-actions-ci readme-doc-gen pr-diff-review "
            "--input idea.txt --workdir ./out"
        ),
    },
    {
        "id": "idea-to-reviewed-repo",
        "title": "Idea -> SPEC -> Code -> Pytest -> Ruff Lint -> README -> Code Review",
        "plugins": [
            "spec-normalizer",
            "code-scaffold",
            "pytest-fixer",
            "lint-fixer",
            "readme-doc-gen",
            "pr-diff-review",
        ],
        "command": (
            "slimharness pipe spec-normalizer code-scaffold pytest-fixer lint-fixer "
            "readme-doc-gen pr-diff-review --input idea.txt --workdir ./out"
        ),
    },
    {
        "id": "spec-to-tested-code",
        "title": "SPEC.md -> Python Module + Passing Pytest Suite + Clean Ruff Lint",
        "plugins": ["code-scaffold", "pytest-fixer", "lint-fixer"],
        "command": "slimharness pipe code-scaffold pytest-fixer lint-fixer --input SPEC.md --workdir ./out",
    },
    {
        "id": "spec-to-dockerized-service",
        "title": "SPEC.md -> Code + Passing Tests + Hardened Dockerfile",
        "plugins": ["code-scaffold", "pytest-fixer", "dockerfile-gen"],
        "command": "slimharness pipe code-scaffold pytest-fixer dockerfile-gen --input SPEC.md --workdir ./out",
    },
    {
        "id": "sql-to-api-to-code",
        "title": "DB Schema -> SQL Migration -> OpenAPI 3.1 -> Code + Tests",
        "plugins": ["sql-migrator", "openapi-spec", "code-scaffold", "pytest-fixer"],
        "command": "slimharness pipe sql-migrator openapi-spec code-scaffold pytest-fixer --input schema_request.md --workdir ./out",
    },
    {
        "id": "doc-extract-and-translate",
        "title": "Raw Text -> Strict JSON -> Localized JSON (100% Key Parity)",
        "plugins": ["doc-to-json", "i18n-translator"],
        "command": "slimharness pipe doc-to-json i18n-translator --input document.txt --workdir ./out",
    },
    {
        "id": "pr-review-to-changelog",
        "title": "Git Diff -> Structured Code Review -> Keep-a-Changelog Notes",
        "plugins": ["pr-diff-review", "changelog-gen"],
        "command": "slimharness pipe pr-diff-review changelog-gen --input diff.patch --workdir ./out",
    },
    {
        "id": "research-rigor-distill",
        "title": "Experiment Report -> Grounded Claims (V0-V3) -> Fail-Closed Blind Adjudication -> Method Card -> LaTeX Table",
        "plugins": ["claim-verifier", "blind-adjudicator", "method-card-distiller", "latex-table"],
        "command": "slimharness pipe claim-verifier blind-adjudicator method-card-distiller latex-table --input experiment.md --workdir ./out",
    },
    {
        "id": "research-postmortem-ledger",
        "title": "Failure Log -> Fail-Closed Adjudication -> Deduplicated Failure Memory Ledger",
        "plugins": ["blind-adjudicator", "failure-memory-ledger"],
        "command": "slimharness pipe blind-adjudicator failure-memory-ledger --input run_error.log --workdir ./out",
    },
    {
        "id": "ts-spec-to-tested-module",
        "title": "Idea -> SPEC.md -> TypeScript Module + Vitest Suite -> Code Review",
        "plugins": ["spec-normalizer", "ts-scaffold", "vitest-fixer", "pr-diff-review"],
        "command": "slimharness pipe spec-normalizer ts-scaffold vitest-fixer pr-diff-review --input idea.txt --workdir ./out",
    },
    {
        "id": "data-to-publication-figure",
        "title": "Raw CSV/JSONL -> Clean CSV (tabpeek-ready) -> figforge Publication Figure Spec -> LaTeX Table",
        "plugins": ["data-cleaner", "figforge-plotter", "latex-table"],
        "command": "slimharness pipe data-cleaner figforge-plotter latex-table --input raw.csv --workdir ./out",
    },
    {
        "id": "go-spec-to-tested-module",
        "title": "Idea -> SPEC.md -> Go Module + go test -> Code Review",
        "plugins": ["spec-normalizer", "go-scaffold", "go-test-fixer", "pr-diff-review"],
        "command": "slimharness pipe spec-normalizer go-scaffold go-test-fixer pr-diff-review --input idea.txt --workdir ./out",
    },
    {
        "id": "openapi-to-fastapi-and-client",
        "title": "API Brief -> OpenAPI 3.1 -> FastAPI Service + Typed Client + .env.example",
        "plugins": ["openapi-spec", "fastapi-scaffold", "api-client-gen", "env-example-gen"],
        "command": "slimharness pipe openapi-spec fastapi-scaffold api-client-gen env-example-gen --input api_brief.md --workdir ./out",
    },
]


def default_plugins_dir() -> Path:
    """Locate the built-in plugins/ directory (workspace, editable repo, or bundled wheel)."""
    candidates = [
        Path.cwd() / "plugins",
        Path(__file__).resolve().parents[2] / "plugins",
        Path(__file__).resolve().parent / "_bundled" / "plugins",
    ]
    for cand in candidates:
        if cand.is_dir() and any((sub / "plugin.yaml").exists() for sub in cand.iterdir() if sub.is_dir()):
            return cand.resolve()
    return candidates[-1].resolve()


def default_templates_dir() -> Path:
    """Locate the built-in templates/ directory (workspace, editable repo, or bundled wheel)."""
    candidates = [
        Path.cwd() / "templates",
        Path(__file__).resolve().parents[2] / "templates",
        Path(__file__).resolve().parent / "_bundled" / "templates",
    ]
    for cand in candidates:
        if cand.is_dir():
            return cand.resolve()
    return candidates[-1].resolve()


def discover_plugins(plugins_dir: str | Path | None = None) -> list[PluginSpec]:
    root = Path(plugins_dir).resolve() if plugins_dir else default_plugins_dir()
    if not root.exists():
        return []

    found: list[PluginSpec] = []
    for sub in sorted(root.iterdir()):
        manifest = sub / "plugin.yaml"
        if not sub.is_dir() or not manifest.exists():
            continue
        raw = yaml.safe_load(manifest.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            continue
        raw["plugin_dir"] = str(sub.resolve())
        found.append(PluginSpec.model_validate(raw))
    return found


def get_plugin(name: str, plugins_dir: str | Path | None = None) -> PluginSpec:
    for plugin in discover_plugins(plugins_dir):
        if plugin.name == name:
            return plugin
    available = ", ".join(p.name for p in discover_plugins(plugins_dir))
    raise ValueError(f"Unknown plugin '{name}'. Available plugins: {available}")


def _matches_any_pattern(filename: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(filename, pat) for pat in patterns)


def validate_pipe_compatibility(
    plugin_names: list[str],
    *,
    seed_files: list[str] | None = None,
    plugins_dir: str | Path | None = None,
) -> CompatibilityReport:
    """Deterministically verify that a plugin chain is conflict-free and artifact-compatible."""
    issues: list[CompatibilityIssue] = []
    if not plugin_names:
        issues.append(
            CompatibilityIssue(
                severity="error",
                step="pipe",
                code="empty-pipe",
                message="At least one plugin must be specified.",
            )
        )
        return CompatibilityReport(plugins=[], compatible=False, estimated_total_tokens=0, issues=issues)

    registry = {p.name: p for p in discover_plugins(plugins_dir)}
    resolved: list[PluginSpec] = []

    for pname in plugin_names:
        if pname not in registry:
            issues.append(
                CompatibilityIssue(
                    severity="error",
                    step=pname,
                    code="unknown-plugin",
                    message=f"Plugin '{pname}' not found in registry.",
                )
            )
            continue
        resolved.append(registry[pname])

    if issues:
        return CompatibilityReport(
            plugins=plugin_names,
            compatible=False,
            estimated_total_tokens=sum(p.estimated_tokens for p in resolved),
            issues=issues,
        )

    # Check explicit conflicts & output clobbering
    seen_names: set[str] = set()
    written_defaults: dict[str, str] = {}
    available_outputs: list[str] = [Path(f).name for f in (seed_files or [])]
    available_tags: set[str] = set()

    for idx, plugin in enumerate(resolved):
        # Explicit conflicts_with check
        for conflict in plugin.conflicts_with:
            if conflict in seen_names:
                issues.append(
                    CompatibilityIssue(
                        severity="error",
                        step=plugin.name,
                        code="explicit-conflict",
                        message=f"Plugin '{plugin.name}' explicitly conflicts with '{conflict}'.",
                    )
                )

        # Output file clobber check (unless the downstream plugin explicitly consumes that file)
        if plugin.default_output_file and plugin.default_output_file in written_defaults:
            prev_owner = written_defaults[plugin.default_output_file]
            if not _matches_any_pattern(plugin.default_output_file, plugin.inputs):
                issues.append(
                    CompatibilityIssue(
                        severity="error",
                        step=plugin.name,
                        code="output-collision",
                        message=(
                            f"Output collision on '{plugin.default_output_file}' between "
                            f"'{prev_owner}' and '{plugin.name}'."
                        ),
                    )
                )

        # Artifact/tag handoff check for step > 0
        if idx > 0 and plugin.requires_tags:
            missing_tags = [t for t in plugin.requires_tags if t not in available_tags]
            if missing_tags:
                # If seed files weren't provided, warn unless it's a strict missing code/test handoff
                has_matching_file = any(
                    _matches_any_pattern(f, plugin.inputs) for f in available_outputs
                )
                if not has_matching_file:
                    issues.append(
                        CompatibilityIssue(
                            severity="error",
                            step=plugin.name,
                            code="missing-upstream-contract",
                            message=(
                                f"Plugin '{plugin.name}' requires upstream tags {missing_tags} "
                                f"(or inputs {plugin.inputs}), which none of the preceding steps produce."
                            ),
                        )
                    )

        seen_names.add(plugin.name)
        if plugin.default_output_file:
            written_defaults[plugin.default_output_file] = plugin.name
            available_outputs.append(plugin.default_output_file)
        available_outputs.extend(plugin.outputs)
        available_tags.update(plugin.produces_tags)

    compatible = all(i.severity != "error" for i in issues)
    return CompatibilityReport(
        plugins=plugin_names,
        compatible=compatible,
        estimated_total_tokens=sum(p.estimated_tokens for p in resolved),
        issues=issues,
    )


def doctor_registry(plugins_dir: str | Path | None = None) -> DoctorReport:
    """Audit the entire plugin registry for self-consistency, zero conflicts, and valid verifiers."""
    plugins = discover_plugins(plugins_dir)
    issues: list[CompatibilityIssue] = []
    by_name: dict[str, PluginSpec] = {}
    default_outputs: dict[str, str] = {}

    for p in plugins:
        if p.name in by_name:
            issues.append(
                CompatibilityIssue(
                    severity="error",
                    step=p.name,
                    code="duplicate-plugin-name",
                    message=f"Duplicate plugin name '{p.name}'.",
                )
            )
        by_name[p.name] = p

        pdir = Path(p.plugin_dir)
        prompt_path = pdir / "prompt.md"
        verify_path = pdir / p.verify_script
        if not prompt_path.exists() or not prompt_path.read_text(encoding="utf-8").strip():
            issues.append(
                CompatibilityIssue(
                    severity="error",
                    step=p.name,
                    code="missing-prompt",
                    message=f"Plugin '{p.name}' is missing a non-empty prompt.md.",
                )
            )
        if not verify_path.exists():
            issues.append(
                CompatibilityIssue(
                    severity="error",
                    step=p.name,
                    code="missing-verifier",
                    message=f"Plugin '{p.name}' is missing verifier '{p.verify_script}'.",
                )
            )
        else:
            try:
                ast.parse(verify_path.read_text(encoding="utf-8"), filename=str(verify_path))
            except SyntaxError as exc:
                issues.append(
                    CompatibilityIssue(
                        severity="error",
                        step=p.name,
                        code="verifier-syntax-error",
                        message=f"Syntax error in {p.name}/{p.verify_script}: {exc}",
                    )
                )

        if p.default_output_file:
            if p.default_output_file in default_outputs:
                issues.append(
                    CompatibilityIssue(
                        severity="error",
                        step=p.name,
                        code="default-output-collision",
                        message=(
                            f"Default output file '{p.default_output_file}' collides between "
                            f"'{default_outputs[p.default_output_file]}' and '{p.name}'."
                        ),
                    )
                )
            default_outputs[p.default_output_file] = p.name

    # Validate cross-plugin references
    for p in plugins:
        for nxt in p.compatible_next:
            if nxt not in by_name:
                issues.append(
                    CompatibilityIssue(
                        severity="error",
                        step=p.name,
                        code="dangling-compatible-next",
                        message=f"Plugin '{p.name}' references unknown compatible_next '{nxt}'.",
                    )
                )
        for conf in p.conflicts_with:
            if conf not in by_name:
                issues.append(
                    CompatibilityIssue(
                        severity="error",
                        step=p.name,
                        code="dangling-conflict",
                        message=f"Plugin '{p.name}' references unknown conflicts_with '{conf}'.",
                    )
                )

    return DoctorReport(
        plugins_checked=len(plugins),
        healthy=all(i.severity != "error" for i in issues),
        issues=issues,
    )


def build_catalog(plugins_dir: str | Path | None = None) -> dict[str, Any]:
    """Build a machine-readable JSON catalog so external AI agents can auto-assemble pipelines."""
    plugins = discover_plugins(plugins_dir)
    return {
        "schema_version": "1.0",
        "tool": "slimharness",
        "purpose": (
            "Stateless one-shot + local deterministic verify + minimal-slice repair harness. "
            "Chain compatible plugins via `slimharness pipe <p1> <p2> ... --input <file>`."
        ),
        "plugin_count": len(plugins),
        "plugins": [
            {
                "name": p.name,
                "version": p.version,
                "category": p.category,
                "description": p.description,
                "estimated_tokens": p.estimated_tokens,
                "inputs": p.inputs,
                "outputs": p.outputs,
                "requires_tags": p.requires_tags,
                "produces_tags": p.produces_tags,
                "compatible_next": p.compatible_next,
                "conflicts_with": p.conflicts_with,
                "default_output_file": p.default_output_file,
            }
            for p in plugins
        ],
        "verified_recipes": VERIFIED_RECIPES,
    }


def plan_pipeline(goal: str, *, plugins_dir: str | Path | None = None) -> PlanResult:
    """Deterministically recommend a conflict-free, compatibility-verified plugin chain for a goal."""
    text = goal.lower()
    ordered_rules: list[tuple[str, tuple[str, ...]]] = [
        ("spec-normalizer", ("idea", "spec", "requirement", "normalize", "需求", "规格")),
        ("sql-migrator", ("sql", "sqlite", "postgres", "migration", "schema", "database", "数据库", "建表")),
        ("openapi-spec", ("openapi", "swagger", "rest api", "api spec", "接口文档")),
        ("doc-to-json", ("extract", "contract", "json", "parse doc", "抽取", "合同")),
        ("data-cleaner", ("clean csv", "clean data", "data cleaner", "dirty csv", "数据清洗", "清洗数据")),
        ("i18n-translator", ("translate", "i18n", "locale", "localize", "翻译", "国际化")),
        ("claim-verifier", ("claim", "evidence", "verify claim", "grounding", "验真", "证据对账")),
        ("blind-adjudicator", ("adjudicat", "blind review", "redline", "盲评", "裁决")),
        ("method-card-distiller", ("method card", "distill", "knowledge card", "招式卡", "闭环卡", "提炼")),
        ("failure-memory-ledger", ("failure memory", "postmortem", "failure log", "失败记忆", "复盘")),
        ("figforge-plotter", ("figforge", "publication figure", "nature figure", "neurips figure", "科研配图", "论文出图")),
        ("latex-table", ("latex", "booktabs", "paper table", "论文表格")),
        ("ts-scaffold", ("typescript", "ts module", "ts scaffold", "node module", "ts脚手架")),
        ("vitest-fixer", ("vitest", "fix ts test", "typescript test", "ts单测")),
        ("go-scaffold", ("golang", "go module", "go scaffold", "go语言", "go脚手架")),
        ("go-test-fixer", ("go test", "fix go test", "go单测")),
        ("fastapi-scaffold", ("fastapi", "web api", "rest server", "后端接口")),
        ("api-client-gen", ("api client", "sdk client", "httpx client", "接口客户端")),
        ("react-component-gen", ("react", "tsx", "ui component", "前端组件")),
        ("code-scaffold", ("scaffold", "python", "module", "implement", "feature", "code", "生成代码", "脚手架")),
        ("pytest-fixer", ("pytest", "test", "fix test", "unit test", "单测", "测试")),
        ("lint-fixer", ("lint", "ruff", "format", "clean code", "代码规范", "静态检查")),
        ("security-audit", ("security", "audit", "vuln", "secret", "cve", "安全", "漏洞")),
        ("pyproject-packager", ("pyproject", "package", "pip install", "wheel", "packaging", "打包")),
        ("github-actions-ci", ("github actions", "ci.yml", "ci/cd", "ci workflow", "actions workflow", "持续集成")),
        ("readme-doc-gen", ("readme", "documentation", "docs", "写文档", "生成文档")),
        ("pr-diff-review", ("review", "diff", "pull request", "pr review", "代码审查")),
        ("dockerfile-gen", ("docker", "container", "dockerfile", "容器")),
        ("env-example-gen", (".env.example", "env example", "env template", "环境变量模板")),
        ("changelog-gen", ("changelog", "release note", "commits", "发布日志", "更新日志")),
    ]

    available = {p.name for p in discover_plugins(plugins_dir)}
    selected: list[str] = []
    for pname, keywords in ordered_rules:
        if pname in available and any(kw in text for kw in keywords):
            selected.append(pname)

    # Auto-add upstream dependency if pytest-fixer is selected without code-scaffold and user asked to build
    if not selected:
        selected = ["code-scaffold", "pytest-fixer"]

    compat = validate_pipe_compatibility(selected, plugins_dir=plugins_dir)
    cmd = f"slimharness pipe {' '.join(selected)} --workdir ./out"
    return PlanResult(
        goal=goal,
        plugins=selected,
        command=cmd,
        estimated_tokens=compat.estimated_total_tokens,
        compatibility=compat,
    )


def select_plugin_artifacts(plugin: PluginSpec, carry_rel_paths: list[str]) -> list[str]:
    """Anti-context-snowball filter: pass ONLY workspace files matching plugin.inputs."""
    if not carry_rel_paths:
        return []
    if not plugin.inputs:
        return carry_rel_paths
    matched = [
        rel
        for rel in carry_rel_paths
        if _matches_any_pattern(Path(rel).name, plugin.inputs)
        or _matches_any_pattern(rel, plugin.inputs)
    ]
    # Fallback only when zero patterns match (e.g., step 1 seeded with a custom-named file)
    return matched if matched else carry_rel_paths[:2]


def _build_plugin_prompt(
    plugin: PluginSpec,
    workdir: Path,
    carry_rel_paths: list[str],
) -> str:
    prompt_file = Path(plugin.plugin_dir) / "prompt.md"
    base_prompt = prompt_file.read_text(encoding="utf-8").strip()

    selected = select_plugin_artifacts(plugin, carry_rel_paths)
    sections = [base_prompt]
    if selected:
        sections.append("\n## Input Artifacts (Filtered by Plugin Contract)")
        for rel in selected:
            fp = workdir / rel
            if fp.exists() and fp.is_file():
                content = fp.read_text(encoding="utf-8", errors="replace")
                if len(content) > 8000:
                    content = content[:8000] + "\n# ... [trimmed by slimharness]\n"
                sections.append(f'<artifact path="{rel}">\n{content}\n</artifact>')
    return "\n\n".join(sections)


def dry_run_plugin_pipe(
    plugin_names: list[str],
    *,
    input_files: list[str | Path] | None = None,
    plugins_dir: str | Path | None = None,
) -> DryRunReport:
    """Zero-API-key preview of a plugin pipe: validates contracts, anti-snowball filtering, and projected savings."""
    compat = validate_pipe_compatibility(
        plugin_names,
        seed_files=[str(f) for f in (input_files or [])],
        plugins_dir=plugins_dir,
    )
    if not compat.compatible:
        details = "; ".join(f"[{i.step}] {i.message}" for i in compat.issues)
        raise ValueError(f"Incompatible plugin pipe: {details}")

    carry_rel_paths: list[str] = [Path(f).name for f in (input_files or [])]
    steps: list[DryRunStep] = []

    for idx, pname in enumerate(plugin_names, start=1):
        plugin = get_plugin(pname, plugins_dir=plugins_dir)
        matched = select_plugin_artifacts(plugin, carry_rel_paths)
        steps.append(
            DryRunStep(
                step=idx,
                plugin_name=plugin.name,
                category=plugin.category,
                matched_inputs=matched,
                expected_outputs=list(plugin.outputs),
                estimated_tokens=plugin.estimated_tokens,
                verify_script=plugin.verify_script,
            )
        )
        for out_pat in plugin.outputs:
            rep_name = out_pat.replace("*.py", "module.py").replace("test_*.py", "test_module.py")
            if rep_name not in carry_rel_paths:
                carry_rel_paths.append(rep_name)

    baseline_turns = max(30, len(plugin_names) * 30)
    base_tokens, _ = simulate_snowball_baseline(turns=baseline_turns)
    est_tokens = compat.estimated_total_tokens
    savings_pct = round(((base_tokens - est_tokens) / base_tokens) * 100.0, 1) if base_tokens > 0 else 0.0

    return DryRunReport(
        plugins=plugin_names,
        compatible=True,
        estimated_total_tokens=est_tokens,
        baseline_agent_tokens=base_tokens,
        projected_savings_pct=max(0.0, savings_pct),
        steps=steps,
    )


STATE_FILENAME = ".slimharness_state.json"


def _load_pipe_state(work: Path) -> dict[str, Any]:
    state_path = work / STATE_FILENAME
    if not state_path.exists():
        return {}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _save_pipe_state(work: Path, completed: list[dict[str, Any]], carry_rel_paths: list[str]) -> None:
    state_path = work / STATE_FILENAME
    payload = {
        "completed_steps": completed,
        "carry_rel_paths": carry_rel_paths,
    }
    state_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run_plugin_pipe(
    plugin_names: list[str],
    *,
    workdir: str | Path,
    primary_tier: ModelTier,
    escalate_tier: ModelTier | None = None,
    input_files: list[str | Path] | None = None,
    plugins_dir: str | Path | None = None,
    caller: LLMCaller | None = None,
    strict_compatibility: bool = True,
    resume: bool = False,
) -> PipeOutcome:
    """Chain multiple plugins: each step's verified outputs automatically feed the next step."""
    if strict_compatibility:
        compat = validate_pipe_compatibility(
            plugin_names,
            seed_files=[str(f) for f in (input_files or [])],
            plugins_dir=plugins_dir,
        )
        if not compat.compatible:
            details = "; ".join(f"[{i.step}] {i.message}" for i in compat.issues)
            raise ValueError(f"Incompatible plugin pipe: {details}")

    work = Path(workdir).resolve()
    work.mkdir(parents=True, exist_ok=True)

    # Seed initial input files into workdir
    carry_rel_paths: list[str] = []
    for raw_in in input_files or []:
        src = Path(raw_in).resolve()
        if not src.exists():
            raise FileNotFoundError(f"Input file not found: {src}")
        dst = work / src.name
        if src != dst:
            shutil.copy2(src, dst)
        if src.name not in carry_rel_paths:
            carry_rel_paths.append(src.name)

    client: LLMCaller = caller or LLMClient()
    ledger = TokenLedger(" -> ".join(plugin_names))
    steps: list[PluginStepResult] = []
    completed_state: list[dict[str, Any]] = []
    overall_ok = True

    # Resume from checkpointed prefix when --resume is enabled
    resume_prefix_len = 0
    if resume:
        saved = _load_pipe_state(work)
        saved_steps = saved.get("completed_steps", [])
        if isinstance(saved_steps, list):
            for idx, entry in enumerate(saved_steps):
                if (
                    idx < len(plugin_names)
                    and isinstance(entry, dict)
                    and entry.get("plugin_name") == plugin_names[idx]
                ):
                    written_list = [str(x) for x in entry.get("written_files", [])]
                    steps.append(
                        PluginStepResult(
                            plugin_name=plugin_names[idx],
                            passed=True,
                            written_files=written_list,
                            verify=VerifyResult(
                                command="resume-checkpoint",
                                exit_code=0,
                                passed=True,
                                duration_ms=0,
                                stdout="",
                                stderr="",
                                summary="Resumed from checkpoint (.slimharness_state.json)",
                            ),
                        )
                    )
                    completed_state.append(
                        {"plugin_name": plugin_names[idx], "written_files": written_list}
                    )
                    resume_prefix_len += 1
                else:
                    break
        saved_carry = saved.get("carry_rel_paths", [])
        if resume_prefix_len > 0 and isinstance(saved_carry, list):
            for rel in saved_carry:
                rel_s = str(rel)
                if rel_s not in carry_rel_paths and (work / rel_s).exists():
                    carry_rel_paths.append(rel_s)

    for pname in plugin_names[resume_prefix_len:]:
        plugin = get_plugin(pname, plugins_dir=plugins_dir)
        verify_script = (Path(plugin.plugin_dir) / plugin.verify_script).resolve()
        verify_cmd = f'"{sys.executable}" "{verify_script}"'

        prompt = _build_plugin_prompt(plugin, work, carry_rel_paths)
        resp = client.complete(primary_tier, DEFAULT_SYSTEM_PROMPT, prompt)
        ledger.record(
            stage="one-shot",
            tier_name=resp.tier_name,
            model=resp.model,
            prompt_tokens=resp.prompt_tokens,
            completion_tokens=resp.completion_tokens,
            cost_usd=resp.cost_usd,
            latency_ms=resp.latency_ms,
            usage_estimated=resp.usage_estimated,
        )

        parsed = parse_structured_files(resp.content, default_filename=plugin.default_output_file)
        written_paths = safe_write_files(parsed, work)
        step_rel_paths = [p.path for p in parsed]
        for rel in step_rel_paths:
            if rel not in carry_rel_paths:
                carry_rel_paths.append(rel)

        verify = run_verifier(verify_cmd, work)

        for _ in range(plugin.max_repairs):
            if verify.passed:
                break
            slice_paths = extract_error_files(verify.summary, carry_rel_paths, max_files=2)
            repair_prompt = build_minimal_repair_prompt(
                goal_summary=f"Plugin {plugin.name}: {plugin.description}",
                error_summary=verify.summary,
                workdir=work,
                target_rel_paths=slice_paths,
            )
            rep_resp = client.complete(primary_tier, DEFAULT_SYSTEM_PROMPT, repair_prompt)
            ledger.record(
                stage="repair",
                tier_name=rep_resp.tier_name,
                model=rep_resp.model,
                prompt_tokens=rep_resp.prompt_tokens,
                completion_tokens=rep_resp.completion_tokens,
                cost_usd=rep_resp.cost_usd,
                latency_ms=rep_resp.latency_ms,
                usage_estimated=rep_resp.usage_estimated,
            )
            rep_files = parse_structured_files(
                rep_resp.content, default_filename=plugin.default_output_file
            )
            if rep_files:
                written_paths.extend(safe_write_files(rep_files, work))
                for item in rep_files:
                    if item.path not in carry_rel_paths:
                        carry_rel_paths.append(item.path)
            verify = run_verifier(verify_cmd, work)

        if not verify.passed and escalate_tier is not None:
            slice_paths = extract_error_files(verify.summary, carry_rel_paths, max_files=2)
            esc_prompt = build_minimal_repair_prompt(
                goal_summary=f"Plugin {plugin.name}: {plugin.description}",
                error_summary=verify.summary,
                workdir=work,
                target_rel_paths=slice_paths,
            )
            esc_resp = client.complete(escalate_tier, DEFAULT_SYSTEM_PROMPT, esc_prompt)
            ledger.record(
                stage="escalate",
                tier_name=esc_resp.tier_name,
                model=esc_resp.model,
                prompt_tokens=esc_resp.prompt_tokens,
                completion_tokens=esc_resp.completion_tokens,
                cost_usd=esc_resp.cost_usd,
                latency_ms=esc_resp.latency_ms,
                usage_estimated=esc_resp.usage_estimated,
            )
            esc_files = parse_structured_files(
                esc_resp.content, default_filename=plugin.default_output_file
            )
            if esc_files:
                written_paths.extend(safe_write_files(esc_files, work))
            verify = run_verifier(verify_cmd, work)

        unique_step_written = sorted({str(p.relative_to(work)) for p in written_paths if p.exists()})
        steps.append(
            PluginStepResult(
                plugin_name=plugin.name,
                passed=verify.passed,
                written_files=unique_step_written,
                verify=verify,
            )
        )

        if not verify.passed:
            overall_ok = False
            break

        completed_state.append(
            {"plugin_name": plugin.name, "written_files": unique_step_written}
        )
        _save_pipe_state(work, completed_state, carry_rel_paths)

    baseline_turns = max(30, len(plugin_names) * 30)
    report = ledger.build_report(success=overall_ok, baseline_turns=baseline_turns)

    return PipeOutcome(
        workdir=str(work),
        plugins=plugin_names,
        success=overall_ok,
        steps=steps,
        report=report,
    )

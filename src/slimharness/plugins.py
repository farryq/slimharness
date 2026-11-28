from __future__ import annotations

import shutil
import sys
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from .client import LLMCaller, LLMClient, ModelTier
from .ledger import SavingsReport, TokenLedger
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
    default_output_file: str | None = None
    verify_script: str = "verify.py"
    max_repairs: int = Field(default=2, ge=0, le=5)
    plugin_dir: str = ""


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


def default_plugins_dir() -> Path:
    """Locate the built-in plugins/ directory in the repository or package root."""
    candidates = [
        Path.cwd() / "plugins",
        Path(__file__).resolve().parents[2] / "plugins",
    ]
    for cand in candidates:
        if cand.is_dir():
            return cand.resolve()
    return candidates[1].resolve()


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


def _build_plugin_prompt(
    plugin: PluginSpec,
    workdir: Path,
    carry_rel_paths: list[str],
) -> str:
    prompt_file = Path(plugin.plugin_dir) / "prompt.md"
    base_prompt = prompt_file.read_text(encoding="utf-8").strip()

    sections = [base_prompt]
    if carry_rel_paths:
        sections.append("\n## Input Artifacts (From Workspace / Previous Step)")
        for rel in carry_rel_paths:
            fp = workdir / rel
            if fp.exists() and fp.is_file():
                content = fp.read_text(encoding="utf-8", errors="replace")
                if len(content) > 8000:
                    content = content[:8000] + "\n# ... [trimmed by slimharness]\n"
                sections.append(f'<artifact path="{rel}">\n{content}\n</artifact>')
    return "\n\n".join(sections)


def run_plugin_pipe(
    plugin_names: list[str],
    *,
    workdir: str | Path,
    primary_tier: ModelTier,
    escalate_tier: ModelTier | None = None,
    input_files: list[str | Path] | None = None,
    plugins_dir: str | Path | None = None,
    caller: LLMCaller | None = None,
) -> PipeOutcome:
    """Chain multiple plugins: each step's verified outputs automatically feed the next step."""
    if not plugin_names:
        raise ValueError("At least one plugin name must be provided to pipe.")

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
    overall_ok = True

    for pname in plugin_names:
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

    baseline_turns = max(30, len(plugin_names) * 30)
    report = ledger.build_report(success=overall_ok, baseline_turns=baseline_turns)

    return PipeOutcome(
        workdir=str(work),
        plugins=plugin_names,
        success=overall_ok,
        steps=steps,
        report=report,
    )

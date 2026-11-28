from __future__ import annotations

import shutil
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from .client import LLMCaller, LLMClient, ModelTier
from .ledger import SavingsReport, TokenLedger
from .parser import parse_structured_files, safe_write_files
from .repair import build_minimal_repair_prompt, extract_error_files
from .verifier import VerifyResult, run_verifier

DEFAULT_SYSTEM_PROMPT = (
    "You are a stateless, precision code and data generation engine. "
    "Output ALL requested files strictly wrapped in <file path=\"relative/path\">...</file> tags. "
    "Do not include conversational filler."
)


class PipelineConfig(BaseModel):
    name: str
    description: str = ""
    system_prompt: str = DEFAULT_SYSTEM_PROMPT
    prompt: str = ""
    prompt_file: str | None = None
    context_files: list[str] = Field(default_factory=list)
    seed_files: list[str] = Field(default_factory=list)
    default_output_file: str | None = None
    verify_command: str
    verify_timeout_s: float = 60.0
    max_repairs: int = Field(default=2, ge=0, le=6)
    max_repair_files: int = Field(default=2, ge=1, le=4)
    baseline_turns: int = Field(default=50, ge=5)
    primary_tier: ModelTier
    escalate_tier: ModelTier | None = None


class RunOutcome(BaseModel):
    workdir: str
    success: bool
    written_files: list[str]
    final_verify: VerifyResult
    report: SavingsReport


def load_pipeline_config(path: str | Path) -> PipelineConfig:
    cfg_path = Path(path)
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid pipeline YAML: {cfg_path}")
    return PipelineConfig.model_validate(data)


def _assemble_initial_prompt(cfg: PipelineConfig, base_dir: Path) -> str:
    parts: list[str] = []
    if cfg.prompt_file:
        pf = (base_dir / cfg.prompt_file).resolve()
        parts.append(pf.read_text(encoding="utf-8").strip())
    if cfg.prompt.strip():
        parts.append(cfg.prompt.strip())

    for rel in cfg.context_files:
        fp = (base_dir / rel).resolve()
        if fp.exists():
            parts.append(f'<context path="{rel}">\n{fp.read_text(encoding="utf-8")}\n</context>')

    return "\n\n".join(parts)


def run_pipeline(
    config_path: str | Path,
    *,
    workdir: str | Path | None = None,
    caller: LLMCaller | None = None,
) -> RunOutcome:
    """Execute: Stateless One-Shot -> Local Verify -> Minimal-Slice Repair -> Escalate -> Report."""
    cfg_path = Path(config_path).resolve()
    base_dir = cfg_path.parent
    cfg = load_pipeline_config(cfg_path)

    work = Path(workdir).resolve() if workdir else (base_dir / ".slimharness_run").resolve()
    work.mkdir(parents=True, exist_ok=True)

    # Copy any seed files (e.g., schemas, legacy files, test fixtures) into workdir
    tracked_rel_paths: list[str] = []
    for rel in cfg.seed_files:
        src = (base_dir / rel).resolve()
        dst = (work / rel).resolve()
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        tracked_rel_paths.append(rel.replace("\\", "/").lstrip("./"))

    client: LLMCaller = caller or LLMClient()
    ledger = TokenLedger(cfg.name)

    # 1. Stateless One-Shot
    initial_prompt = _assemble_initial_prompt(cfg, base_dir)
    resp = client.complete(cfg.primary_tier, cfg.system_prompt, initial_prompt)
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

    parsed = parse_structured_files(resp.content, default_filename=cfg.default_output_file)
    written = safe_write_files(parsed, work)
    for item in parsed:
        if item.path not in tracked_rel_paths:
            tracked_rel_paths.append(item.path)

    # 2. Local Deterministic Verify
    verify = run_verifier(cfg.verify_command, work, timeout_s=cfg.verify_timeout_s)

    # 3. Minimal-Slice Repair Loop (Tier 1)
    for _ in range(cfg.max_repairs):
        if verify.passed:
            break
        slice_paths = extract_error_files(
            verify.summary,
            tracked_rel_paths,
            max_files=cfg.max_repair_files,
        )
        repair_prompt = build_minimal_repair_prompt(
            goal_summary=cfg.description or cfg.name,
            error_summary=verify.summary,
            workdir=work,
            target_rel_paths=slice_paths,
        )
        rep_resp = client.complete(cfg.primary_tier, cfg.system_prompt, repair_prompt)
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
        rep_files = parse_structured_files(rep_resp.content, default_filename=cfg.default_output_file)
        if rep_files:
            written.extend(safe_write_files(rep_files, work))
            for item in rep_files:
                if item.path not in tracked_rel_paths:
                    tracked_rel_paths.append(item.path)
        verify = run_verifier(cfg.verify_command, work, timeout_s=cfg.verify_timeout_s)

    # 4. Escalate (Tier 2 stronger model, still minimal slice!)
    if not verify.passed and cfg.escalate_tier is not None:
        slice_paths = extract_error_files(
            verify.summary,
            tracked_rel_paths,
            max_files=cfg.max_repair_files,
        )
        esc_prompt = build_minimal_repair_prompt(
            goal_summary=cfg.description or cfg.name,
            error_summary=verify.summary,
            workdir=work,
            target_rel_paths=slice_paths,
        )
        esc_resp = client.complete(cfg.escalate_tier, cfg.system_prompt, esc_prompt)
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
        esc_files = parse_structured_files(esc_resp.content, default_filename=cfg.default_output_file)
        if esc_files:
            written.extend(safe_write_files(esc_files, work))
        verify = run_verifier(cfg.verify_command, work, timeout_s=cfg.verify_timeout_s)

    report = ledger.build_report(
        success=verify.passed,
        baseline_turns=cfg.baseline_turns,
    )
    unique_written = sorted({str(p.relative_to(work)) for p in written if p.exists()})

    return RunOutcome(
        workdir=str(work),
        success=verify.passed,
        written_files=unique_written,
        final_verify=verify,
        report=report,
    )

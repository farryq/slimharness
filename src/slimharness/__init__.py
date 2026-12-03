"""slimharness — Anti-context-snowball lightweight AI harness framework."""

from .client import LLMClient, LLMResponse, ModelTier
from .ledger import SavingsReport, TokenLedger
from .parser import ParsedFile, parse_structured_files, safe_write_files
from .plugins import (
    CompatibilityIssue,
    CompatibilityReport,
    DoctorReport,
    DryRunReport,
    DryRunStep,
    PipeOutcome,
    PlanResult,
    PluginSpec,
    build_catalog,
    default_plugins_dir,
    default_templates_dir,
    discover_plugins,
    doctor_registry,
    dry_run_plugin_pipe,
    get_plugin,
    plan_pipeline,
    run_plugin_pipe,
    validate_pipe_compatibility,
)
from .repair import build_minimal_repair_prompt, extract_error_files
from .runner import PipelineConfig, RunOutcome, run_pipeline
from .verifier import VerifyResult, run_verifier

__all__ = [
    "CompatibilityIssue",
    "CompatibilityReport",
    "DoctorReport",
    "DryRunReport",
    "DryRunStep",
    "LLMClient",
    "LLMResponse",
    "ModelTier",
    "ParsedFile",
    "PipeOutcome",
    "PipelineConfig",
    "PlanResult",
    "PluginSpec",
    "RunOutcome",
    "SavingsReport",
    "TokenLedger",
    "VerifyResult",
    "build_catalog",
    "build_minimal_repair_prompt",
    "default_plugins_dir",
    "default_templates_dir",
    "discover_plugins",
    "doctor_registry",
    "dry_run_plugin_pipe",
    "extract_error_files",
    "get_plugin",
    "parse_structured_files",
    "plan_pipeline",
    "run_pipeline",
    "run_plugin_pipe",
    "run_verifier",
    "safe_write_files",
    "validate_pipe_compatibility",
]
__version__ = "1.0.0"

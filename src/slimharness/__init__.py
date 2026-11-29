"""slimharness — Anti-context-snowball lightweight AI harness framework."""

from .client import LLMClient, LLMResponse, ModelTier
from .ledger import SavingsReport, TokenLedger
from .parser import ParsedFile, parse_structured_files, safe_write_files
from .plugins import PipeOutcome, PluginSpec, discover_plugins, get_plugin, run_plugin_pipe
from .repair import build_minimal_repair_prompt, extract_error_files
from .runner import PipelineConfig, RunOutcome, run_pipeline
from .verifier import VerifyResult, run_verifier

__all__ = [
    "LLMClient",
    "LLMResponse",
    "ModelTier",
    "ParsedFile",
    "PipeOutcome",
    "PipelineConfig",
    "PluginSpec",
    "RunOutcome",
    "SavingsReport",
    "TokenLedger",
    "VerifyResult",
    "build_minimal_repair_prompt",
    "discover_plugins",
    "extract_error_files",
    "get_plugin",
    "parse_structured_files",
    "run_pipeline",
    "run_plugin_pipe",
    "run_verifier",
    "safe_write_files",
]
__version__ = "0.3.0"

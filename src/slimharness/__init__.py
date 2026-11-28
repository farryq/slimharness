"""slimharness — Anti-context-snowball lightweight AI harness framework."""

from .client import LLMClient, LLMResponse, ModelTier
from .ledger import SavingsReport, TokenLedger
from .parser import ParsedFile, parse_structured_files, safe_write_files
from .repair import build_minimal_repair_prompt, extract_error_files
from .runner import PipelineConfig, RunOutcome, run_pipeline
from .verifier import VerifyResult, run_verifier

__all__ = [
    "LLMClient",
    "LLMResponse",
    "ModelTier",
    "ParsedFile",
    "PipelineConfig",
    "RunOutcome",
    "SavingsReport",
    "TokenLedger",
    "VerifyResult",
    "build_minimal_repair_prompt",
    "extract_error_files",
    "parse_structured_files",
    "run_pipeline",
    "run_verifier",
    "safe_write_files",
]
__version__ = "0.1.0"

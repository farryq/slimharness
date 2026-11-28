from __future__ import annotations

from typing import Literal

from pydantic import BaseModel
from rich.console import Console
from rich.panel import Panel
from rich.table import Table


class LedgerEntry(BaseModel):
    step: int
    stage: Literal["one-shot", "repair", "escalate"]
    tier_name: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    latency_ms: int
    usage_estimated: bool = False


class SavingsReport(BaseModel):
    pipeline_name: str
    success: bool
    calls: int
    slim_prompt_tokens: int
    slim_completion_tokens: int
    slim_total_tokens: int
    slim_cost_usd: float
    baseline_turns: int
    baseline_total_tokens: int
    baseline_cost_usd: float
    tokens_saved: int
    tokens_saved_pct: float
    cost_saved_usd: float
    cost_saved_pct: float
    entries: list[LedgerEntry]


def simulate_snowball_baseline(
    *,
    turns: int = 50,
    base_context_tokens: int = 12_000,
    tokens_added_per_turn: int = 900,
    completion_per_turn: int = 350,
    input_per_1m: float = 3.0,
    output_per_1m: float = 15.0,
) -> tuple[int, float]:
    """Compute realistic token and USD cost of a multi-turn context-snowballing agent.

    Each turn t re-sends: base_context + (t - 1) * tokens_added_per_turn.
    """
    total_input = sum(base_context_tokens + i * tokens_added_per_turn for i in range(turns))
    total_output = turns * completion_per_turn
    total_tokens = total_input + total_output
    cost_usd = (total_input / 1_000_000) * input_per_1m + (total_output / 1_000_000) * output_per_1m
    return total_tokens, round(cost_usd, 4)


class TokenLedger:
    def __init__(self, pipeline_name: str) -> None:
        self.pipeline_name = pipeline_name
        self.entries: list[LedgerEntry] = []

    def record(
        self,
        *,
        stage: Literal["one-shot", "repair", "escalate"],
        tier_name: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
        latency_ms: int,
        usage_estimated: bool = False,
    ) -> LedgerEntry:
        entry = LedgerEntry(
            step=len(self.entries) + 1,
            stage=stage,
            tier_name=tier_name,
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            cost_usd=cost_usd,
            latency_ms=latency_ms,
            usage_estimated=usage_estimated,
        )
        self.entries.append(entry)
        return entry

    def build_report(
        self,
        *,
        success: bool,
        baseline_turns: int = 50,
        baseline_input_per_1m: float = 3.0,
        baseline_output_per_1m: float = 15.0,
    ) -> SavingsReport:
        slim_prompt = sum(e.prompt_tokens for e in self.entries)
        slim_comp = sum(e.completion_tokens for e in self.entries)
        slim_total = slim_prompt + slim_comp
        slim_cost = round(sum(e.cost_usd for e in self.entries), 6)

        base_tokens, base_cost = simulate_snowball_baseline(
            turns=baseline_turns,
            input_per_1m=baseline_input_per_1m,
            output_per_1m=baseline_output_per_1m,
        )

        tokens_saved = max(0, base_tokens - slim_total)
        tokens_saved_pct = round((tokens_saved / base_tokens) * 100, 2) if base_tokens else 0.0
        cost_saved = round(max(0.0, base_cost - slim_cost), 4)
        cost_saved_pct = round((cost_saved / base_cost) * 100, 2) if base_cost else 0.0

        return SavingsReport(
            pipeline_name=self.pipeline_name,
            success=success,
            calls=len(self.entries),
            slim_prompt_tokens=slim_prompt,
            slim_completion_tokens=slim_comp,
            slim_total_tokens=slim_total,
            slim_cost_usd=slim_cost,
            baseline_turns=baseline_turns,
            baseline_total_tokens=base_tokens,
            baseline_cost_usd=base_cost,
            tokens_saved=tokens_saved,
            tokens_saved_pct=tokens_saved_pct,
            cost_saved_usd=cost_saved,
            cost_saved_pct=cost_saved_pct,
            entries=self.entries,
        )


def render_savings_console(report: SavingsReport, console: Console | None = None) -> None:
    out = console or Console()
    status = "[bold green]PASSED[/bold green]" if report.success else "[bold red]FAILED[/bold red]"
    out.print(
        Panel(
            f"[bold]Pipeline:[/bold] {report.pipeline_name}   "
            f"[bold]Status:[/bold] {status}   "
            f"[bold]LLM Calls:[/bold] {report.calls}\n"
            f"[bold]slimharness:[/bold] {report.slim_total_tokens:,} tokens (${report.slim_cost_usd:.4f})  "
            f"vs  [bold]{report.baseline_turns}-turn Agent:[/bold] {report.baseline_total_tokens:,} tokens (${report.baseline_cost_usd:.2f})\n"
            f"[bold green]Savings:[/bold green] -{report.tokens_saved:,} tokens ([bold green]{report.tokens_saved_pct:.1f}%[/bold green]) · "
            f"-${report.cost_saved_usd:.4f} ([bold green]{report.cost_saved_pct:.1f}%[/bold green])",
            title="slimharness Savings Report",
            border_style="green" if report.success else "red",
        )
    )

    table = Table(show_header=True)
    table.add_column("#", justify="right")
    table.add_column("Stage")
    table.add_column("Tier / Model")
    table.add_column("Prompt", justify="right")
    table.add_column("Completion", justify="right")
    table.add_column("Total", justify="right")
    table.add_column("Cost", justify="right")
    table.add_column("Latency", justify="right")
    for e in report.entries:
        table.add_row(
            str(e.step),
            e.stage,
            f"{e.tier_name} ({e.model})",
            f"{e.prompt_tokens:,}",
            f"{e.completion_tokens:,}",
            f"{e.total_tokens:,}",
            f"${e.cost_usd:.5f}",
            f"{e.latency_ms}ms",
        )
    out.print(table)


def render_savings_markdown(report: SavingsReport) -> str:
    lines = [
        f"## slimharness Savings Report — `{report.pipeline_name}`",
        "",
        f"| Metric | Traditional {report.baseline_turns}-Turn Agent | `slimharness` | Savings |",
        "| :--- | ---: | ---: | ---: |",
        f"| Total Tokens | {report.baseline_total_tokens:,} | **{report.slim_total_tokens:,}** | **-{report.tokens_saved_pct:.1f}%** |",
        f"| Estimated Cost | ${report.baseline_cost_usd:.2f} | **${report.slim_cost_usd:.4f}** | **-{report.cost_saved_pct:.1f}%** |",
        f"| LLM Calls | {report.baseline_turns} | **{report.calls}** | -{report.baseline_turns - report.calls} calls |",
        "",
    ]
    return "\n".join(lines)

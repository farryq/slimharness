from __future__ import annotations

import json
import shutil
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from . import __version__
from .client import ModelTier
from .ledger import (
    render_savings_console,
    render_savings_markdown,
    simulate_snowball_baseline,
)
from .plugins import (
    build_catalog,
    default_templates_dir,
    discover_plugins,
    doctor_registry,
    dry_run_plugin_pipe,
    get_plugin,
    plan_pipeline,
    run_plugin_pipe,
    validate_pipe_compatibility,
)
from .runner import run_pipeline

app = typer.Typer(
    name="slimharness",
    help="Anti-context-snowball lightweight AI harness: stateless one-shot + local verify + minimal-slice repair.",
    add_completion=False,
)
plugins_app = typer.Typer(help="Inspect built-in and custom composable slimharness plugins.")
app.add_typer(plugins_app, name="plugins")
console = Console()


@app.command()
def run(
    pipeline: Path = typer.Argument(..., help="Path to pipeline.yaml"),
    workdir: Path | None = typer.Option(None, "--workdir", "-w", help="Output workspace directory"),
    report_out: Path | None = typer.Option(None, "--report-out", help="Write Markdown savings report to file"),
    as_json: bool = typer.Option(False, "--json", help="Print full RunOutcome as JSON"),
) -> None:
    """Run a slimharness pipeline and print the token & cost savings report."""
    outcome = run_pipeline(pipeline, workdir=workdir)

    if report_out:
        report_out.parent.mkdir(parents=True, exist_ok=True)
        report_out.write_text(render_savings_markdown(outcome.report), encoding="utf-8")

    if as_json:
        console.print(json.dumps(outcome.model_dump(), indent=2))
    else:
        render_savings_console(outcome.report, console=console)
        if not outcome.success:
            console.print("[red]Final verification stderr/stdout:[/red]")
            console.print(outcome.final_verify.summary)

    if not outcome.success:
        raise typer.Exit(code=1)


@app.command()
def init(
    target: Path = typer.Argument(Path("./my-pipeline"), help="Directory to initialize"),
    template: str = typer.Option(
        "01_code_scaffold",
        "--template",
        "-t",
        help="Template name: 01_code_scaffold | 02_doc_extract | 03_legacy_migrate",
    ),
) -> None:
    """Scaffold a ready-to-run slimharness pipeline from a built-in template."""
    repo_templates = default_templates_dir() / template
    if not repo_templates.exists():
        console.print(f"[red]Template not found:[/red] {template}")
        raise typer.Exit(code=1)

    target.mkdir(parents=True, exist_ok=True)
    for item in repo_templates.iterdir():
        dst = target / item.name
        if item.is_dir():
            shutil.copytree(item, dst, dirs_exist_ok=True)
        else:
            shutil.copy2(item, dst)

    console.print(f"[green]✓[/green] Initialized [bold]{template}[/bold] in [bold]{target}[/bold]")
    console.print(f"  Next: export OPENAI_API_KEY=... && slimharness run {target / 'pipeline.yaml'}")


@app.command()
def benchmark() -> None:
    """Compare token & cost math: 50-turn snowballing agent vs slimharness across 3 workflows."""
    scenarios = [
        ("01_code_scaffold (Feature + Pytest)", 50, 12_000, 900, 4_200, 0.0025),
        ("02_doc_extract (Contract → JSON Schema)", 30, 10_000, 800, 2_100, 0.0012),
        ("03_legacy_migrate (Module Refactor)", 60, 14_000, 1_100, 6_800, 0.0041),
    ]

    table = Table(title="Context Snowball vs. slimharness (Token & Cost Benchmark)")
    table.add_column("Workflow", style="bold")
    table.add_column("Agent Turns", justify="right")
    table.add_column("Agent Tokens", justify="right")
    table.add_column("slimharness Tokens", justify="right", style="cyan")
    table.add_column("Token Savings", justify="right", style="bold green")
    table.add_column("Cost ($ Agent → $ Slim)", justify="right")

    for name, turns, base_ctx, growth, slim_tok, slim_cost in scenarios:
        base_tok, base_cost = simulate_snowball_baseline(
            turns=turns,
            base_context_tokens=base_ctx,
            tokens_added_per_turn=growth,
        )
        pct = ((base_tok - slim_tok) / base_tok) * 100
        table.add_row(
            name,
            str(turns),
            f"{base_tok:,}",
            f"{slim_tok:,}",
            f"-{pct:.1f}%",
            f"${base_cost:.2f} → ${slim_cost:.4f}",
        )

    console.print(table)


@plugins_app.command("list")
def plugins_list(
    category: str | None = typer.Option(None, "--category", "-c", help="Filter plugins by category"),
    plugins_dir: Path | None = typer.Option(None, "--plugins-dir", help="Optional custom plugins directory"),
) -> None:
    """List available composable plugins and their estimated per-run token cost."""
    items = discover_plugins(plugins_dir)
    if category:
        cat_low = category.strip().lower()
        items = [p for p in items if p.category.lower() == cat_low]
    if not items:
        console.print("[yellow]No plugins found.[/yellow]")
        return

    table = Table(title=f"slimharness Built-in Plugin Registry ({len(items)} plugins)")
    table.add_column("Plugin", style="bold cyan")
    table.add_column("Category")
    table.add_column("Est. Tokens", justify="right", style="green")
    table.add_column("Outputs")
    table.add_column("Description")
    for p in items:
        table.add_row(
            p.name,
            p.category,
            f"~{p.estimated_tokens:,}",
            ", ".join(p.outputs) or "-",
            p.description,
        )
    console.print(table)


@plugins_app.command("new")
def plugins_new(
    name: str = typer.Argument(..., help="New plugin slug (e.g. ts-type-fixer)"),
    category: str = typer.Option("general", "--category", "-c", help="Plugin category"),
    out_dir: Path = typer.Option(Path("plugins"), "--out-dir", "-o", help="Parent plugins directory"),
) -> None:
    """Scaffold a new 3-file slimharness plugin (plugin.yaml + prompt.md + verify.py)."""
    slug = name.strip().lower().replace("_", "-")
    dest = (out_dir / slug).resolve()
    if dest.exists():
        console.print(f"[red]Plugin directory already exists:[/red] {dest}")
        raise typer.Exit(code=1)

    dest.mkdir(parents=True, exist_ok=True)
    (dest / "plugin.yaml").write_text(
        f'name: {slug}\n'
        f'version: "0.1.0"\n'
        f'category: {category}\n'
        f'description: Describe what {slug} generates and verifies deterministically.\n'
        f'estimated_tokens: 1000\n'
        f'inputs:\n'
        f'  - "input.txt"\n'
        f'outputs:\n'
        f'  - "output.txt"\n'
        f'default_output_file: output.txt\n'
        f'verify_script: verify.py\n'
        f'max_repairs: 2\n',
        encoding="utf-8",
    )
    (dest / "prompt.md").write_text(
        f'Generate `output.txt` from the provided input artifact for `{slug}`.\n\n'
        f'Output ONLY `<file path="output.txt">...</file>`.\n',
        encoding="utf-8",
    )
    (dest / "verify.py").write_text(
        '"""Deterministic verifier for this plugin."""\n\n'
        'from pathlib import Path\n'
        'import sys\n\n'
        'out = Path("output.txt")\n'
        'if not out.exists() or not out.read_text(encoding="utf-8").strip():\n'
        '    print("ERROR: output.txt is missing or empty.", file=sys.stderr)\n'
        '    sys.exit(1)\n'
        'print("Verified output.txt successfully.")\n',
        encoding="utf-8",
    )
    console.print(f"[green]✓[/green] Created plugin scaffold [bold]{slug}[/bold] at {dest}")
    console.print("  Files: plugin.yaml, prompt.md, verify.py")


@plugins_app.command("doctor")
def plugins_doctor(
    plugins_dir: Path | None = typer.Option(None, "--plugins-dir", help="Optional custom plugins directory"),
) -> None:
    """Audit the entire plugin registry for self-consistency, zero conflicts, and valid verifiers."""
    rep = doctor_registry(plugins_dir)
    if rep.healthy:
        console.print(
            f"[green]✓[/green] Registry healthy: [bold]{rep.plugins_checked}[/bold] plugin(s) verified with 0 conflicts."
        )
        return
    console.print(f"[red]✗ Registry issues found ({len(rep.issues)}):[/red]")
    for issue in rep.issues:
        console.print(f"  - [{issue.severity.upper()}] ({issue.step}) {issue.code}: {issue.message}")
    raise typer.Exit(code=1)


@plugins_app.command("check")
def plugins_check(
    plugin_names: list[str] = typer.Argument(..., help="Ordered plugin names to validate for compatibility"),
    input_file: list[Path] = typer.Option([], "--input", "-i", help="Seed input file(s) for step 1"),
    plugins_dir: Path | None = typer.Option(None, "--plugins-dir", help="Optional custom plugins directory"),
) -> None:
    """Verify that a sequence of plugins is conflict-free and artifact-compatible before running."""
    rep = validate_pipe_compatibility(
        plugin_names,
        seed_files=[str(p) for p in input_file],
        plugins_dir=plugins_dir,
    )
    if rep.compatible:
        console.print(
            f"[green]✓[/green] Compatible pipe: [bold]{' → '.join(rep.plugins)}[/bold] "
            f"(est. ~{rep.estimated_total_tokens:,} tokens)"
        )
        return
    console.print(f"[red]✗ Incompatible pipe ({len(rep.issues)} issue(s)):[/red]")
    for issue in rep.issues:
        console.print(f"  - [{issue.severity.upper()}] ({issue.step}) {issue.code}: {issue.message}")
    raise typer.Exit(code=1)


@app.command()
def catalog(
    as_json: bool = typer.Option(True, "--json/--summary", help="Output machine-readable JSON catalog for AI agents"),
    plugins_dir: Path | None = typer.Option(None, "--plugins-dir", help="Optional custom plugins directory"),
) -> None:
    """Export the machine-readable Plugin Kingdom manifest so any AI agent can auto-assemble pipelines."""
    data = build_catalog(plugins_dir)
    if as_json:
        typer.echo(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        console.print(
            f"[bold]slimharness catalog[/bold]: {data['plugin_count']} plugins, "
            f"{len(data['verified_recipes'])} verified recipes"
        )
        for r in data["verified_recipes"]:
            console.print(f"  • [cyan]{r['id']}[/cyan]: {r['command']}")


@app.command()
def plan(
    goal: str = typer.Argument(..., help="Natural-language goal (English or Chinese) to auto-assemble a plugin pipe"),
    as_json: bool = typer.Option(False, "--json", help="Output plan as JSON"),
    plugins_dir: Path | None = typer.Option(None, "--plugins-dir", help="Optional custom plugins directory"),
) -> None:
    """Auto-assemble a conflict-free, compatibility-verified `slimharness pipe` command for your goal."""
    res = plan_pipeline(goal, plugins_dir=plugins_dir)
    if as_json:
        typer.echo(json.dumps(res.model_dump(), indent=2, ensure_ascii=False))
        return
    status = "[green]COMPATIBLE[/green]" if res.compatibility.compatible else "[red]NEEDS INPUT[/red]"
    console.print(f"[bold]Goal:[/bold] {res.goal}")
    console.print(f"[bold]Chain:[/bold] {' → '.join(res.plugins)}  ({status}, ~{res.estimated_tokens:,} tokens)")
    console.print(f"[bold cyan]Command:[/bold cyan] {res.command}")


@plugins_app.command("info")
def plugins_info(
    name: str = typer.Argument(..., help="Plugin name to inspect"),
    plugins_dir: Path | None = typer.Option(None, "--plugins-dir", help="Optional custom plugins directory"),
) -> None:
    """Inspect a plugin's manifest, inputs, outputs, and prompt preview."""
    p = get_plugin(name, plugins_dir=plugins_dir)
    prompt_preview = (Path(p.plugin_dir) / "prompt.md").read_text(encoding="utf-8").strip()
    console.print(f"[bold cyan]{p.name}[/bold cyan] v{p.version} ({p.category}) · ~{p.estimated_tokens:,} tokens/run")
    console.print(f"Description: {p.description}")
    console.print(f"Inputs: {', '.join(p.inputs) or '-'}  →  Outputs: {', '.join(p.outputs) or '-'}")
    console.print(f"Verifier: {p.verify_script} (max_repairs={p.max_repairs})\n")
    console.print(prompt_preview)


@app.command()
def pipe(
    plugin_names: list[str] = typer.Argument(..., help="Ordered plugin names to chain (e.g. code-scaffold pytest-fixer)"),
    workdir: Path = typer.Option(Path("./.slimharness_pipe"), "--workdir", "-w", help="Shared artifact workspace"),
    input_file: list[Path] = typer.Option([], "--input", "-i", help="Seed input file(s) for step 1"),
    plugins_dir: Path | None = typer.Option(None, "--plugins-dir", help="Optional custom plugins directory"),
    base_url: str = typer.Option("${SLIMHARNESS_BASE_URL}", "--base-url", help="OpenAI-compatible base URL"),
    api_key: str = typer.Option("${SLIMHARNESS_API_KEY}", "--api-key", help="API key or ${ENV_VAR}"),
    model: str = typer.Option("${SLIMHARNESS_MODEL}", "--model", help="Model name or ${ENV_VAR}"),
    report_out: Path | None = typer.Option(None, "--report-out", help="Write Markdown savings report to file"),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Zero-API-key preview: verify compatibility, show per-step filtered inputs & projected token savings",
    ),
    resume: bool = typer.Option(
        False,
        "--resume",
        help="Resume from .slimharness_state.json in workdir, skipping already-passed prefix steps",
    ),
    as_json: bool = typer.Option(False, "--json", help="Output dry-run plan as JSON"),
) -> None:
    """Chain multiple plugins so verified outputs from step N feed directly into step N+1."""
    if dry_run:
        plan_rep = dry_run_plugin_pipe(
            plugin_names,
            input_files=input_file,
            plugins_dir=plugins_dir,
        )
        if as_json:
            typer.echo(json.dumps(plan_rep.model_dump(), indent=2, ensure_ascii=False))
            return
        table = Table(title=f"slimharness pipe --dry-run ({len(plan_rep.steps)} steps · 0 API calls)")
        table.add_column("#", justify="right", style="bold")
        table.add_column("Plugin", style="bold cyan")
        table.add_column("Filtered Inputs")
        table.add_column("Outputs")
        table.add_column("Est. Tokens", justify="right", style="green")
        for s in plan_rep.steps:
            table.add_row(
                str(s.step),
                s.plugin_name,
                ", ".join(s.matched_inputs) or "(prompt only)",
                ", ".join(s.expected_outputs) or "-",
                f"~{s.estimated_tokens:,}",
            )
        console.print(table)
        console.print(
            f"[green]✓ Compatible[/green] · Est. total: [bold]~{plan_rep.estimated_total_tokens:,}[/bold] tokens "
            f"vs. multi-turn agent ~{plan_rep.baseline_agent_tokens:,} tokens "
            f"([bold green]-{plan_rep.projected_savings_pct:.1f}%[/bold green])"
        )
        return

    tier = ModelTier(name="pipe-tier", base_url=base_url, api_key=api_key, model=model)
    outcome = run_plugin_pipe(
        plugin_names,
        workdir=workdir,
        primary_tier=tier,
        input_files=input_file,
        plugins_dir=plugins_dir,
        resume=resume,
    )
    if report_out:
        report_out.parent.mkdir(parents=True, exist_ok=True)
        report_out.write_text(render_savings_markdown(outcome.report), encoding="utf-8")

    render_savings_console(outcome.report, console=console)
    if not outcome.success:
        last = outcome.steps[-1]
        console.print(f"[red]Plugin '{last.plugin_name}' failed verification:[/red]")
        console.print(last.verify.summary)
        raise typer.Exit(code=1)


@app.command()
def version() -> None:
    """Print slimharness version."""
    console.print(f"slimharness {__version__}")


if __name__ == "__main__":
    app()

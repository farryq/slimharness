<div align="center">

# ⚡ slimharness

**Stop paying the context-snowball tax. Turn repetitive multi-turn AI agent workflows into stateless one-shot + local verification + minimal-slice repair — cutting 90%–99% of your token bill.**

[![CI](https://github.com/farryq/slimharness/actions/workflows/ci.yml/badge.svg)](https://github.com/farryq/slimharness/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python >= 3.11](https://img.shields.io/badge/Python-%3E%3D3.11-3776AB?logo=python&logoColor=white)](https://python.org)
[![OpenAI Compatible](https://img.shields.io/badge/API-Any%20OpenAI--Compatible%20Endpoint-16a34a)](#quick-start-30-seconds)
[![Zero Heavy Deps](https://img.shields.io/badge/Design-Stateless%20%C2%B7%20Zero%20Framework%20Bloat-0ea5e9)](#architecture)

[English](README.md) · [简体中文](README_CN.md) · [Real Benchmark](#real-verified-benchmark) · [Quick Start](#quick-start-30-seconds) · [Templates](#built-in-templates) · [Architecture](#architecture)

<br/>

<img src="assets/demo-savings.svg" alt="slimharness live token savings report" width="840"/>

</div>

---

## Why Your AI Agent Bill Explodes (The Context-Snowball Tax)

When you run a general-purpose multi-turn coding/data agent on a repeatable engineering task (scaffolding modules + tests, extracting structured JSON from documents, migrating legacy code), every tool call appends file reads, stack traces, and reasoning back into the conversation history.

By turn 50, you are re-sending **30k–60k tokens on every single step** — easily burning **1.5M–2.5M tokens ($4–$8+)** for a task that only needed **2,000–5,000 tokens** of actual signal.

**`slimharness` replaces chat loops with a deterministic engineering pipeline:**

```text
  SPEC / Input Files
         │
         ▼
  ┌──────────────────────────┐
  │ 1. Stateless One-Shot    │  Tier-1 fast model, zero chat history
  └────────────┬─────────────┘
               ▼
  ┌──────────────────────────┐
  │ 2. Structured Parse      │  <file path="..."> + path-traversal guard
  └────────────┬─────────────┘
               ▼
  ┌──────────────────────────┐
  │ 3. Deterministic Verify  │  Local pytest / ruff / tsc / JSON Schema
  └─────┬──────────────┬─────┘
   PASS │              │ FAIL
        │              ▼
        │   ┌──────────────────────────┐
        │   │ 4. Minimal-Slice Repair  │  ONLY error summary + 1–2 failing files
        │   └────────────┬─────────────┘  (optional Tier-2 escalate on exhaustion)
        │                │
        ▼                ▼
  ┌──────────────────────────┐
  │ 5. Token Savings Ledger  │  Exact tokens, USD cost & % saved vs. agent loop
  └──────────────────────────┘
```

---

## Real Verified Benchmark

Measured live with `slimharness run` on included templates (passing `pytest -q` and `jsonschema` local verification end-to-end):

| Workflow | Traditional Multi-Turn Agent | `slimharness` (Live Run) | LLM Calls | Token Savings |
| :--- | ---: | ---: | :---: | :---: |
| **`01_code_scaffold`** (Token-bucket rate limiter + full `pytest` suite) | 1,720,000 tokens (50 turns) | **2,618 tokens** (`342` in / `2,276` out) | **1** | **-99.8%** |
| **`02_doc_extract`** (Contract → strict `jsonschema` JSON) | 762,000 tokens (30 turns) | **603 tokens** (`495` in / `108` out) | **1** | **-99.9%** |
| **`03_legacy_migrate`** (Untyped module → typed Python 3.11 + regression tests) | 2,808,000 tokens (60 turns) | **~6,800 tokens** (projected 1–2 calls) | **1–2** | **-99.8%** |

> **What about prompt caching?** Prompt caching discounts repeated input tokens by ~75%–90% in dollars, **but it does not eliminate context-window latency, attention dilution, or multi-turn orchestration overhead**. Cutting 1.7M tokens down to 2.6k tokens slashes **both** wall-clock time and API spend—even when compared against cached multi-turn runs.

### Real CLI Output (`01_code_scaffold`)

```text
╭───────────────────────── slimharness Savings Report ─────────────────────────╮
│ Pipeline: 01_code_scaffold   Status: PASSED   LLM Calls: 1                   │
│ slimharness: 2,618 tokens ($0.0019)  vs  50-turn Agent: 1,720,000 tokens     │
│ ($5.37)                                                                      │
│ Savings: -1,717,382 tokens (99.8%) · -$5.3681 (100.0%)                       │
╰──────────────────────────────────────────────────────────────────────────────╯
```

---

## Quick Start (30 Seconds)

Works with **any OpenAI-compatible endpoint** (OpenAI, Anthropic proxy, DeepSeek, Groq, Together, OpenRouter, Ollama, vLLM):

```bash
# 1. Install
git clone https://github.com/farryq/slimharness.git
cd slimharness
pip install -e .

# 2. See the mathematical & cost benchmark immediately (no API key needed)
slimharness benchmark

# 3. Scaffold a pipeline from a built-in template
slimharness init ./my-scaffold --template 01_code_scaffold

# 4. Run end-to-end with your OpenAI-compatible API key
export SLIMHARNESS_BASE_URL="https://api.openai.com/v1"
export SLIMHARNESS_API_KEY="YOUR_API_KEY"
export SLIMHARNESS_MODEL="gpt-4o-mini"

slimharness run ./my-scaffold/pipeline.yaml --report-out savings.md
```

---

## Composable Plugin Registry (`plugins/`)

Compose stateless AI building blocks like Unix pipes — every plugin ships its own `plugin.yaml` + `prompt.md` + deterministic `verify.py`. Verified artifacts from Step N automatically feed into Step N+1 with **zero chat-history bloat**:

```bash
# List all 30 built-in plugins (or filter with --category)
slimharness plugins list

# Inspect any plugin's manifest, inputs, outputs & prompt
slimharness plugins info code-scaffold

# Scaffold your own custom 3-file plugin in 1 second
slimharness plugins new my-custom-plugin --category coding

# Preview any pipeline with ZERO API key (shows filtered inputs, contracts & projected savings)
slimharness pipe spec-normalizer code-scaffold pytest-fixer lint-fixer security-audit pyproject-packager github-actions-ci readme-doc-gen pr-diff-review --dry-run

# Chain plugins with --resume checkpointing (skips already-passed steps if interrupted)
slimharness pipe code-scaffold pytest-fixer lint-fixer --input SPEC.md --workdir ./out --resume
```

### Built-in Plugins (30 Ready-to-Compose Blocks)

Flagship 9-stage **Idea → Shippable Open-Source Repo** Lifecycle (`idea.txt` → `SPEC` → `Code` → `Pytest` → `Ruff Lint` → `Security Audit` → `pyproject.toml` → `GitHub Actions CI` → `README` → `Code Review`):

```bash
slimharness pipe spec-normalizer code-scaffold pytest-fixer lint-fixer security-audit pyproject-packager github-actions-ci readme-doc-gen pr-diff-review --input idea.txt --workdir ./out
```

| Plugin | Category | Est. Tokens / Run | Deterministic Verifier (`verify.py`) |
| :--- | :--- | :---: | :--- |
| [`spec-normalizer`](plugins/spec-normalizer) | `planning` | ~800 | Verifies standalone `Requirements`, `Edge Cases`, `Acceptance` sections |
| [`code-scaffold`](plugins/code-scaffold) | `coding` | ~2,500 | AST syntax check + verifies `test_*.py` presence |
| [`pytest-fixer`](plugins/pytest-fixer) | `testing` | ~1,200 | Runs `pytest -q` and applies minimal-slice fixes |
| [`lint-fixer`](plugins/lint-fixer) | `quality` | ~950 | Runs `ruff check` + re-verifies `pytest -q` so lint never breaks tests |
| [`security-audit`](plugins/security-audit) | `security` | ~1,000 | AST + regex scan for secrets, `eval`/`exec`, `shell=True`, `pickle`, SQLi + `pytest` |
| [`pyproject-packager`](plugins/pyproject-packager) | `packaging` | ~750 | `tomllib` validation + anti-hallucination check on workspace modules/scripts |
| [`github-actions-ci`](plugins/github-actions-ci) | `devops` | ~750 | Validates `.github/workflows/ci.yml` YAML, checkout/python, `ruff` & `pytest` |
| [`readme-doc-gen`](plugins/readme-doc-gen) | `docs` | ~900 | Verifies H1, code blocks, and real workspace module references |
| [`pr-diff-review`](plugins/pr-diff-review) | `review` | ~1,100 | Validates structured `review.json` (`severity`, `file`, `issue`, `fix`) |
| [`changelog-gen`](plugins/changelog-gen) | `release` | ~650 | Validates Keep-a-Changelog Markdown headings & bullet items |
| [`doc-to-json`](plugins/doc-to-json) | `data` | ~700 | Validates JSON syntax & optional `schema.json` via `jsonschema` |
| [`i18n-translator`](plugins/i18n-translator) | `localization` | ~900 | Enforces 100% key parity & `{placeholder}` preservation |
| [`sql-migrator`](plugins/sql-migrator) | `database` | ~900 | Executes `migration.sql` twice in SQLite to prove validity & idempotency |
| [`dockerfile-gen`](plugins/dockerfile-gen) | `devops` | ~800 | Lints pinned base tags, non-root `USER`, `CMD`, and zero secrets |
| [`openapi-spec`](plugins/openapi-spec) | `api` | ~1,400 | Validates OpenAPI 3.x YAML structure (`info`, `paths`, operations) |
| [`claim-verifier`](plugins/claim-verifier) | `research` | ~950 | Grounds `V0`–`V3` claims in verbatim workspace evidence (blocks self-certification) |
| [`blind-adjudicator`](plugins/blind-adjudicator) | `research` | ~950 | Fail-closed protected-path redline guard + consensus consistency check |
| [`method-card-distiller`](plugins/method-card-distiller) | `research` | ~850 | Low-signal circuit breaker (requires `V2`/`V3` claims) + failure-mode sections |
| [`failure-memory-ledger`](plugins/failure-memory-ledger) | `research` | ~800 | Deduplicates failure postmortems & enforces anti-fake-consumption tracking |
| [`data-cleaner`](plugins/data-cleaner) | `data` | ~900 | Executes `clean_data.py` & verifies header-aligned, non-empty `clean.csv` (`tabpeek`-ready) |
| [`figforge-plotter`](plugins/figforge-plotter) | `research` | ~800 | Validates `figure.fig.yaml` against 8 `figforge` journal presets & real CSV columns |
| [`ts-scaffold`](plugins/ts-scaffold) | `coding` | ~2,400 | Validates TS module + Vitest file + `package.json`/`tsconfig.json` + optional `tsc --noEmit` |
| [`vitest-fixer`](plugins/vitest-fixer) | `testing` | ~1,150 | Runs local `vitest run` & blocks `.skip` / unimplemented stubs |
| [`go-scaffold`](plugins/go-scaffold) | `coding` | ~2,300 | Validates `go.mod`, `*.go`, `*_test.go` + optional `go vet` |
| [`go-test-fixer`](plugins/go-test-fixer) | `testing` | ~1,100 | Runs `go test ./...` when installed & blocks `t.Skip` / panic stubs |
| [`fastapi-scaffold`](plugins/fastapi-scaffold) | `api` | ~2,400 | AST + FastAPI `/health` + pytest `TestClient` suite verification |
| [`api-client-gen`](plugins/api-client-gen) | `api` | ~1,200 | Verifies typed `httpx` client covers 100% of `openapi.yaml` paths |
| [`react-component-gen`](plugins/react-component-gen) | `frontend` | ~1,400 | Verifies typed `*Props`, `<img alt>` a11y, and blocks `dangerouslySetInnerHTML` |
| [`env-example-gen`](plugins/env-example-gen) | `devops` | ~650 | Verifies 100% coverage of code env vars with zero real secrets |
| [`latex-table`](plugins/latex-table) | `research` | ~700 | Verifies balanced `table`/`tabular` environments & `booktabs` rules |

> **AI Auto-Assembly (`llms.txt` + `catalog --json` + `plugins doctor`)**: Every plugin declares typed `inputs`, `outputs`, `requires_tags`, `produces_tags`, and `compatible_next` contracts. Let **your own AI** (Claude Code / Cursor / Codex / ChatGPT) auto-assemble a verified, conflict-free pipeline in one click:
> ```bash
> # Point your AI to llms.txt or run:
> slimharness catalog --json
> slimharness plan "generate python module, fix pytest, and build a Dockerfile"
> slimharness plugins check code-scaffold pytest-fixer dockerfile-gen
> slimharness plugins doctor
> ```
>
> **Community Plugins & Enterprise Custom Plugins**: Adding a new plugin takes 3 tiny files (`plugin.yaml`, `prompt.md`, `verify.py`). PRs for TypeScript, Go, Rust, SQL, and CI plugins are welcome — and we also build **custom internal plugin suites for enterprise teams**!

---

## Built-in Templates

| Template | Use Case | Local Verifier |
| :--- | :--- | :--- |
| [`templates/01_code_scaffold`](templates/01_code_scaffold) | Generate a complete Python module + pytest suite from `SPEC.md` | `pytest -q` |
| [`templates/02_doc_extract`](templates/02_doc_extract) | Extract structured contract fields into strict JSON | `jsonschema` validator |
| [`templates/03_legacy_migrate`](templates/03_legacy_migrate) | Migrate legacy untyped code to typed Python 3.11+ | Regression `pytest -q` |

---

## Security & Engineering Guarantees

- **Path-Traversal Guard**: `safe_write_files()` strictly blocks `..`, absolute paths, and symlink escapes outside the target workspace.
- **Deterministic Local Verification**: Verifiers run with `PYTHONDONTWRITEBYTECODE=1` to eliminate stale `.pyc` false negatives during sub-second repair loops, and trim verbose output so repair prompts stay lean.
- **Zero Hardcoded Secrets**: All configs expand `${ENV_VAR}` at runtime; never commit keys into `pipeline.yaml`.

---

## Enterprise Consulting & Sponsorship

Running high-volume AI coding, document extraction, or legacy migration pipelines and burning \$5k–\$50k+/month on multi-turn agent loops?

- ⭐ **Star this repo** if `slimharness` saved your team tokens.
- 💖 **GitHub Sponsors** — Fund new templates (TypeScript/Go/Rust verifiers, batch parallel fan-out, CI PR bots).
- 🏢 **Custom Harness Engineering & Agent Cost Audit** — Open a [GitHub Discussion](https://github.com/farryq/slimharness/discussions) to inquire about migrating your team's repetitive agent workflows to deterministic `slimharness` pipelines.

---

## License

[MIT](LICENSE) © 2026 slimharness contributors

# slimharness v0.1.0 Launch Kit

All numbers below come directly from verified end-to-end runs of `slimharness`.

---

## 1. Hacker News (Show HN)

**Title**: `Show HN: slimharness – Cut 90%+ of AI agent token bills by replacing chat loops with stateless pipelines`

**Body**:
```text
Hi HN,

I noticed that a huge chunk of my team's LLM coding & data-extraction spend wasn't going to "hard reasoning" — it was going to context snowballing. On repeatable tasks (scaffolding a module + tests from a spec, extracting strict JSON from contracts, migrating legacy files), a 50-turn tool-calling agent easily re-sends 1.5M–2.5M input tokens just carrying old tool outputs and stack traces around.

So I built `slimharness` (MIT, Python 3.11+, zero heavy framework deps, works with any OpenAI-compatible API):

  pip install -e .
  slimharness run templates/01_code_scaffold/pipeline.yaml

How it works instead of a chat loop:
1. Stateless One-Shot (Tier-1 fast model) outputs files in `<file path="...">` tags.
2. Safe writer validates paths (blocks `..` / absolute traversal).
3. Local deterministic verifier runs (`pytest`, `ruff`, `tsc`, `jsonschema`, etc.) for 0 tokens.
4. On failure, Minimal-Slice Repair extracts ONLY the 1–2 files referenced in the traceback + a trimmed error summary — zero conversation history — and optionally escalates to a Tier-2 model if Tier-1 exhausts retries.
5. Prints a Token Ledger comparing actual tokens/cost against a multi-turn snowball baseline.

Real end-to-end runs on the included templates:
- `01_code_scaffold` (token-bucket rate limiter + full pytest suite): 2,618 tokens in 1 call (vs ~1.72M tokens in a 50-turn agent loop).
- `02_doc_extract` (contract → strict JSON Schema validation): 603 tokens in 1 call.

(Even with 90% prompt caching on multi-turn agents, eliminating 99% of input volume still dramatically cuts latency and attention drift.)

Repo: https://github.com/farryq/slimharness

Curious which repetitive workflows people are still burning multi-turn agent tokens on that could be turned into deterministic verify-and-slice loops.
```

---

## 2. Reddit (`r/LocalLLaMA` / `r/ClaudeAI` / `r/programming`)

**Title**: `I replaced 50-turn coding agent loops with a stateless one-shot + local verify + minimal-slice repair CLI (slimharness) — 2,618 tokens instead of 1.7M`

**Body**:
```markdown
Multi-turn coding agents are great for open-ended exploration, but terrible for repeatable engineering tasks (scaffolding from a spec, contract → JSON Schema extraction, legacy file migrations) because context snowballs on every tool call.

I open-sourced **slimharness** (MIT, pure Python 3.11+, works with any OpenAI-compatible endpoint including Ollama/vLLM/OpenRouter/OpenAI):

1. **One-Shot**: Fast model outputs structured `<file path="...">` blocks.
2. **Local Verify**: Runs `pytest` / `jsonschema` / any shell command locally (0 tokens).
3. **Minimal-Slice Repair**: If verification fails, sends *only* the trimmed error + the 1–2 implicated files (zero chat history). Escalates to a stronger Tier-2 model only if needed.
4. **Savings Report**: Prints exact tokens, USD cost, and savings vs a snowballing multi-turn agent.

Real end-to-end runs on the built-in templates:
- `01_code_scaffold` (module + pytest): **2,618 tokens** (1 call, passed pytest)
- `02_doc_extract` (contract → JSON Schema): **603 tokens** (1 call, passed jsonschema)

Repo + 3 ready-to-run templates: https://github.com/farryq/slimharness
```

---

## 3. X (Twitter) Launch Thread

**Tweet 1:**
```text
Most AI agent token bills aren't paying for intelligence — they're paying for context snowballing.

A 50-turn agent re-sends ~1.7M tokens just to scaffold a module + tests.

I open-sourced `slimharness` (MIT): stateless one-shot + local verify + minimal-slice repair.

Same task, verified by pytest: 2,618 tokens (-99.8%). 🧵👇
```

**Tweet 2:**
```text
Instead of carrying 50 turns of chat history:
1. One-shot generate `<file path="...">` blocks
2. Run local verifier (`pytest`, `jsonschema`, `tsc`) — 0 tokens
3. On failure, slice ONLY the 1–2 failing files + trimmed traceback (no history!)
4. Escalate to Tier-2 model only if Tier-1 can't fix it
```

**Tweet 3:**
```text
Works with any OpenAI-compatible API (OpenAI, DeepSeek, OpenRouter, Ollama, vLLM).

Includes 3 ready-to-run templates (code scaffold, contract JSON Schema extraction, legacy code migration) + real token ledger.

https://github.com/farryq/slimharness
```

---

## 4. V2EX / 掘金 首发技术分享帖

**标题**：`开源了反上下文滚雪球轻量 Harness 框架 slimharness：用无状态直出 + 本地校验 + 最小切片修复，砍掉 90%+ Agent Token 账单`

**正文**：
```markdown
用通用多轮 Agent 跑重复性工程任务（按 SPEC 写模块+单测、合同结构化抽取、老代码迁移）时，最烧钱的其实不是推理本身，而是**上下文滚雪球**：跑到四五十轮，每一轮都在把历史工具输出和报错日志反复重发一遍，动辄烧掉 150 万+ Token。

周末写了个极简开源 Python CLI 框架 **slimharness**（MIT 协议，零重依赖，支持任意 OpenAI 兼容接口）：

核心执行链路只有 4 步：
1. **无状态直出（One-Shot）**：Tier-1 便宜快模型直接按 `<file path="...">` 输出多文件并安全落盘（带路径穿越防护）；
2. **本地确定性校验（Verify）**：直接跑本地 `pytest` / `jsonschema` / `ruff`（0 Token 消耗）；
3. **最小切片修复（Minimal-Slice Repair）**：校验失败时，**完全丢弃历史对话**，只提取报错涉及的 1–2 个文件 + 精简报错摘要发起修复；修不通再自动升级 Tier-2 强模型；
4. **实时省钱战报（Ledger）**：输出本次真实 Token/美元消耗与传统 50 轮 Agent 的对比。

实测内置模板端到端跑通数据：
- `01_code_scaffold`（令牌桶限流器 + 完整 pytest 单测）：**1 次调用、2,618 tokens** 跑通全套单测；
- `02_doc_extract`（合同抽取 + 严格 JSON Schema 校验）：**1 次调用、603 tokens** 校验通过。

项目内置 3 套模板（代码脚手架、文档 Schema 抽取、老代码迁移）与完整 pytest 单测，欢迎试用拍砖：
https://github.com/farryq/slimharness
```

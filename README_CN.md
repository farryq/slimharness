<div align="center">

# ⚡ slimharness

**拒绝上下文滚雪球！把重复性多轮 AI Agent 工作流固化为「无状态直出 + 本地确定性校验 + 最小切片修复」，直省 90%–99% Token 账单。**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python >= 3.11](https://img.shields.io/badge/Python-%3E%3D3.11-3776AB?logo=python&logoColor=white)](https://python.org)
[![任意 OpenAI 兼容接口](https://img.shields.io/badge/API-任意%20OpenAI%20兼容端点-16a34a)](#30-秒极速上手)

[English](README.md) · [简体中文](README_CN.md) · [真实实测战报](#真实端到端实测战报) · [30 秒上手](#30-秒极速上手) · [内置模板](#内置-3-套开箱模板)

</div>

---

## 为什么你的 AI Agent 账单会爆炸？

用通用多轮对话 Agent 去跑高度重复的工程任务（按 SPEC 批产模块与单测、合同/文档结构化抽取、老代码批量迁移），每调用一次工具、每读一次文件、每报一次错，都会全部追加进对话历史。

跑到第 50 轮时，每一轮都在重复发送 **30k–60k tokens** —— 一个原本只需 **2,000–5,000 tokens** 的任务，硬生生烧掉 **150 万–250 万 tokens（\$4–\$8+）**。

**`slimharness` 把「多轮聊天」降维成「确定性工程流水线」：**
1. **无状态直出（One-Shot）**：Tier-1 高性价比模型直接按 `<file path="...">` 吐出全部目标文件；
2. **安全落盘（Path-Traversal Guard）**：防路径穿越、防越权写入；
3. **本地确定性校验（Verify）**：跑本地 `pytest` / `ruff` / `tsc` / `jsonschema`，零 Token 消耗；
4. **最小切片修复（Minimal-Slice Repair）**：如果校验失败，**不带任何历史对话**，只截取报错摘要 + 报错涉及的 1–2 个文件发起无状态修复，耗尽后自动升级到 Tier-2 强模型兜底；
5. **省钱战报（Token Ledger）**：精准记录每次调用的 Token 与美元成本，实时对比传统 50 轮 Agent 账单。

---

## 真实端到端实测战报

以下为 `slimharness run` 在内置模板上**真实端到端跑通并校验通过**的实测数据：

| 模板场景 | 传统多轮 Agent 基准 | `slimharness` 实测 | LLM 调用次数 | Token 节省 |
| :--- | ---: | ---: | :---: | :---: |
| **`01_code_scaffold`**（令牌桶限流器 + 完整 `pytest` 单测） | 1,720,000 tokens（50 轮） | **2,618 tokens**（342 入 / 2,276 出） | **1 次** | **-99.8%** |
| **`02_doc_extract`**（合同抽取 + 严格 `jsonschema` 校验） | 762,000 tokens（30 轮） | **603 tokens**（495 入 / 108 出） | **1 次** | **-99.9%** |
| **`03_legacy_migrate`**（无类型老代码重构 + 回归测试） | 2,808,000 tokens（60 轮） | **~6,800 tokens**（1–2 次） | **1–2 次** | **-99.8%** |

---

## 30 秒极速上手

支持 **任意 OpenAI 兼容端点**（OpenAI、DeepSeek、OpenRouter、Groq、Ollama、vLLM 等）：

```bash
# 1. 安装
git clone https://github.com/farryq/slimharness.git
cd slimharness
pip install -e .

# 2. 无需 API Key，立即查看多轮 Agent vs slimharness 账单对比
slimharness benchmark

# 3. 从内置模板初始化一条流水线
slimharness init ./my-scaffold --template 01_code_scaffold

# 4. 配置环境变量并端到端运行
export SLIMHARNESS_BASE_URL="https://api.openai.com/v1"
export SLIMHARNESS_API_KEY="YOUR_API_KEY"
export SLIMHARNESS_MODEL="gpt-4o-mini"

slimharness run ./my-scaffold/pipeline.yaml --report-out savings.md
```

---

## 可自由拼装的插件库（Plugin Registry）

像 Unix 管道一样按需拼装无状态 AI 积木 —— 每个插件自带 `plugin.yaml` + `prompt.md` + 确定性本地校验脚本 `verify.py`，上一步校验通过的产物自动喂给下一步，**全程 0 历史对话膨胀**：

```bash
# 查看全部 10 个内置插件（支持 --category 按分类筛选）
slimharness plugins list

# 1 秒创建自定义 3 文件插件脚手架
slimharness plugins new my-custom-plugin --category coding

# 按需串接多个插件：先按 SPEC 生成代码与单测，再自动跑 pytest 切片修复
slimharness pipe code-scaffold pytest-fixer --input SPEC.md --workdir ./out
```

| 插件名 | 分类 | 预估单次 Token | 本地确定性校验（`verify.py`） |
| :--- | :--- | :---: | :--- |
| [`code-scaffold`](plugins/code-scaffold) | `coding` | ~2,500 | AST 语法校验生成的 `.py` 模块与 `test_*.py` |
| [`pytest-fixer`](plugins/pytest-fixer) | `testing` | ~1,200 | 运行 `pytest -q` 并对失败文件最小切片修复 |
| [`doc-to-json`](plugins/doc-to-json) | `data` | ~700 | 严格校验 JSON 与 `schema.json` |
| [`i18n-translator`](plugins/i18n-translator) | `localization` | ~900 | 强制校验 100% Key 一致与 `{placeholder}` 占位符完整 |
| [`pr-diff-review`](plugins/pr-diff-review) | `review` | ~1,100 | 校验结构化 `review.json`（严重级/文件/问题/修复建议） |
| [`sql-migrator`](plugins/sql-migrator) | `database` | ~900 | 在内存 SQLite 连跑两次验证 SQL 语法与幂等性 |
| [`dockerfile-gen`](plugins/dockerfile-gen) | `devops` | ~800 | 静态检查固定镜像版本、非 root `USER`、无明文密钥 |
| [`openapi-spec`](plugins/openapi-spec) | `api` | ~1,400 | 校验 OpenAPI 3.x YAML 规范与接口路径结构 |
| [`latex-table`](plugins/latex-table) | `research` | ~700 | 校验 LaTeX `booktabs` 表格环境与花括号平衡 |
| [`changelog-gen`](plugins/changelog-gen) | `release` | ~650 | 校验 Keep-a-Changelog 标准标题与条目格式 |

> **让你自己的 AI 一键自动拼装（`llms.txt` + `catalog --json` + 兼容性自检）**：所有插件均声明强类型输入/输出契约与下游兼容关系，运行前自动拦截冲突与断链：
> ```bash
> slimharness plugins doctor                  # 全局体检：确认插件王国 0 冲突、全自洽
> slimharness catalog --json                  # 导出机器可读插件清单，直接喂给 Claude / Cursor / Codex
> slimharness plan "抽取合同为JSON并翻译成中文"  # 自动规划零冲突拼装命令
> slimharness plugins check doc-to-json i18n-translator
> ```
> 把仓库根目录的 [`llms.txt`](llms.txt) 扔给你的 AI，它就能直接按需为你一键拼出省 95%+ Token 的流水线！
>
> 欢迎社区提交新插件 PR（只需 `plugin.yaml` + `prompt.md` + `verify.py` 3 个文件），同时也承接**企业内部专属无状态插件库定制开发**！

---

## 内置 3 套开箱模板

- [`templates/01_code_scaffold`](templates/01_code_scaffold)：按 `SPEC.md` 批量生成代码 + 单测，自动修通 `pytest`
- [`templates/02_doc_extract`](templates/02_doc_extract)：文档/合同结构化抽取 + 本地 `jsonschema` 严格校验
- [`templates/03_legacy_migrate`](templates/03_legacy_migrate)：无类型老代码迁移至 Python 3.11+ 类型安全实现 + 回归测试

---

## 开源协议与企业定制合作

- 协议：[MIT](LICENSE)
- 如果你的团队正在跑大批量 AI 编程、文档抽取或老代码迁移，月度 Token 账单居高不下，欢迎在 [GitHub Discussions](https://github.com/farryq/slimharness/discussions) 联系定制无状态 Harness 流水线与成本审计。

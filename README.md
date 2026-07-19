# AgentSLR-Extended

一个面向**系统性文献综述（Systematic Literature Review, SLR）自动化**的两层框架：

1. **`agentslr_core/`** — 基于 [OxRML/AgentSLR](https://github.com/OxRML/AgentSLR)（论文 *"Evaluating AI-based Scientific Knowledge Synthesis with Epidemiological Systematic Reviews"* 的配套代码）二次开发的检索—筛选—抽取—写作流水线，针对 **AI 风险治理与伦理评估框架**这一主题做了检索式、筛选标准、抽取范围等定制。
2. **`prisma_coding_extension/`** — 在全文获取完成后，独立新增的**双模型 PRISMA 结构化编码流水线**（主 AI 编码 + 辅助 AI 交叉复核），用于把非结构化全文转成可分析的结构化编码表（Table 1-3），并配套一套面向"政策/法规文本"的平行流水线（`policy_pipeline/`）。

> 本仓库是研究项目工作区的一份**脱敏发布版**：已移除全部真实 API Key、个人邮箱、本机绝对路径等隐私/凭据信息，仅保留可复用的代码框架、Prompt 模板与文档。原始工作区（含检索数据、PDF、OCR 产出等）不在本仓库中。

---

## 目录结构

```
AgentSLR-Extended/
├── agentslr_core/                 # AgentSLR 核心流水线（源自 OxRML/AgentSLR，含本项目定制）
│   ├── main.py                    # 入口：按 --stage 调度各阶段
│   ├── args.py / config.py        # CLI 参数与配置加载（config.json，需自行创建）
│   ├── config.example.json        # 配置模板（复制为 config.json 后填入自己的 Key）
│   ├── src/
│   │   ├── harvest/                # 检索：Scopus / WoS / ScienceDirect / OpenAlex / PubMed
│   │   ├── screening/               # 摘要/全文筛选（多模型独立判断 + 仲裁）
│   │   ├── ocr/                     # PDF → Markdown（Mistral OCR 等）
│   │   ├── extraction/              # 结构化数据抽取（parameters / models / outbreaks 三类模板）
│   │   └── analysis/                # 自动写作 / 结果汇总
│   ├── scripts/ utils/ eval/ notebooks/ assets/
│   └── 操作手册.md                  # 详细中文操作手册（环境搭建、各阶段运行、故障排查）
│
├── prisma_coding_extension/       # 独立扩展：PRISMA 结构化编码流水线（本项目新增）
│   ├── step1_fill_table1.py … step6_secondary_review_table3.py   # 分步编码脚本
│   ├── llm_client.py               # 统一 LLM 调用封装（主 AI / 辅助 AI 双角色）
│   ├── common.py                   # 路径、索引、空值口径等公共工具
│   ├── coding_config.json          # 编码流水线配置（模型选择、token 上限等，无密钥）
│   ├── prompts/                    # 文献编码 Prompt 模板（Table 1-3 编码 + 复核）
│   └── policy_pipeline/            # 平行流水线：政策/法规文本编码（结构与上面一致）
│
└── .gitignore
```

## 架构与流程

```
   Scopus / WoS / ScienceDirect        （检索）
              │
              ▼
        harvest  ──────────────────────  agentslr_core/src/harvest
              │  (元数据 + PDF)
              ▼
   abstract_screen  ─────────────────  多模型独立判断 + 仲裁 (screening)
              │  (纳入的摘要)
              ▼
            ocr  ────────────────────  PDF → Markdown 全文 (src/ocr)
              │
              ▼
    fulltext_screen  ─────────────────  全文二次筛选 (screening)
              │  (最终纳入文献)
              ▼
   data_extraction_*  ─────────────────  结构化字段抽取 (extraction)
              │
      ┌───────┴────────┐
      ▼                ▼
  write_up_*      prisma_coding_extension/
 (自动写作)         PRISMA Table1-3 双模型编码 + 交叉复核
                   （文献 + 平行的政策文本编码）
```

- **`agentslr_core`** 每个阶段都可通过 `main.py --stage <stage>` 单独运行，也可以 `--stage run_all` 串联，支持 `--resume-from` 断点续跑。
- **`prisma_coding_extension`** 在全文 Markdown 产出后接入：先用主模型（如 Claude）逐字段编码，再用辅助模型（如 GPT）对照原文做批判性复核，两者意见都落盘，人工只需处理有分歧的字段，大幅减少全量人工编码的工作量。

## 快速开始

### 1. 环境

```bash
cd agentslr_core
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# 如需 OCR 阶段的额外依赖：
pip install -r requirements-ocr.txt
```

### 2. 配置密钥

```bash
cp config.example.json config.json   # Windows 下用 copy 代替 cp
```

按需填入：

| 配置项 | 用途 | 获取方式 |
|---|---|---|
| `openrouter_api_key` | 各阶段 LLM 调用（筛选/抽取/写作） | https://openrouter.ai/keys |
| `scopus_api_key` | Scopus + ScienceDirect 检索 | https://dev.elsevier.com/ |
| `wos_api_key` | Web of Science 检索 | https://developer.clarivate.com/ |
| `mistral_api_key` | OCR（PDF → Markdown） | https://console.mistral.ai/ |

`config.json` 已在 `.gitignore` 中排除，不会被提交。详细说明见 [`agentslr_core/操作手册.md`](agentslr_core/操作手册.md)。

### 3. 运行流水线

```bash
python main.py --topic ai_ethics --stage run_all
# 或单阶段：
python main.py --topic ai_ethics --stage harvest
python main.py --topic ai_ethics --stage abstract_screen
```

`--topic` 需对应 `src/harvest/queries/*.toml` 中的检索式，以及 `src/screening/criteria/` 下的纳入/排除标准（本仓库附带 `ai_ethics_*` 作为完整示例，`example_topic_*` 作为空白模板）。

### 4. PRISMA 结构化编码（可选扩展）

在 `fulltext_screen` / `data_extraction` 产出全文 Markdown 后：

```bash
cd ../prisma_coding_extension
pip install openai openpyxl pandas
python step1_fill_table1.py
python step1b_ai_table1.py
python step2_code_table2.py
python step3_code_table3.py
python step4_export_to_excel.py      # 导出为 Excel 供人工复核
python step5_secondary_review.py     # 辅助 AI 交叉复核
python step6_secondary_review_table3.py
```

`coding_config.json` 默认从 `../agentslr_core/config.json` 读取 `openrouter_api_key`（单一密钥来源，避免重复配置）。政策文本编码流程完全平行，位于 `policy_pipeline/` 子目录下。

## 主要特性

- **多模型摘要筛选**：同一篇摘要交给多个独立模型（如 GPT / Gemini / Kimi）分别判断，再自动仲裁分歧，降低单模型偏差。
- **分阶段、可续跑**：每个阶段产出可独立复用，中断后可用 `--resume-from` 从任意阶段继续。
- **双模型交叉复核编码**：结构化编码不依赖单一模型的一次性输出，而是"主编码 + 批判性复核"两轮，复核意见与原编码并存，人工聚焦分歧点。
- **文献与政策文本双轨复用**：同一套 Prompt 设计模式（`common.py` + `llm_client.py` + 分步 `stepN_*.py`）通过目录隔离，同时服务于学术文献编码与政策/法规文本编码两条流水线。

## 致谢与来源说明

- 核心流水线架构与部分抽取/写作模块源自 [OxRML/AgentSLR](https://github.com/OxRML/AgentSLR)（原仓库未附带 LICENSE 文件）。本仓库在此基础上针对"AI 风险治理与伦理评估框架"这一主题的检索式、筛选标准、抽取范围做了定制，并新增了独立的 PRISMA 结构化编码扩展模块。
- 本仓库仅用于**学术研究与方法学展示**，不包含原始检索数据、PDF 全文或任何受版权限制的内容。若需引用或复用，请同时注明原始 AgentSLR 项目及其对应论文。
- 版权与使用限制请参考上游 [OxRML/AgentSLR](https://github.com/OxRML/AgentSLR) 仓库的最新说明；本仓库不额外主张许可证。

## 免责声明

使用本框架调用第三方文献数据库（Scopus / Web of Science / ScienceDirect）及 LLM API 需自行申请密钥并遵守对应服务条款；产生的 API 调用费用由使用者自行承担。示例中的检索式、筛选标准、Prompt 模板均针对特定研究主题设计，用于其他主题前需自行调整。

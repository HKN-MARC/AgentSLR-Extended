# PRISMA 政策/法规编码流水线 · 项目说明

**项目**：AI 伦理治理风险评估系统评价（AgentSLR）—— 120 篇政策/法规/标准/伦理规范/企业自律文件扩展
**对镜对象**：`..\PRISMA_编码流水线_项目说明.md`（254 篇学术文献流水线）
**状态**：代码/模板已同步 20260710 修订版字段结构（表2 39字段/表3 28字段，与文献侧逐字段一致），模型配置已与文献侧统一为主AI `claude-sonnet-4.6`+辅AI `gpt-5.4-mini`；**尚未运行全量 AI 编码**（2026-07-11 曾对 P001 做过单份连通性测试，2026-07-12 复查后已清空该测试痕迹，恢复到干净的"仅表1基础字段"状态，费用留待人工决定何时全量跑）
**最后更新**：2026-07-12（复查同步：确认模板/字段/模型与文献侧一致，修复 `step1_fill_table1.py` 重复运行导致行数翻倍的 bug，清理测试痕迹）

> **2026-07-12 复查说明**：对照文献侧 2026-07-11 的模板修订与模型调整，逐项核对本流水线：
> 1. `政策_PRISMA_数据编码表_模板.xlsx` 的 02/03 sheet 字段数已是 39/28（与文献侧新模板逐列一致，见第3节），`step2`/`step3`/`step4`/prompts 均已同步（创新收益4字段、四类模型纳入层级提示）——**这部分此前已经改好，无需再动**。
> 2. `coding_config.json` 的 `primary_model`/`secondary_model` 已与文献侧一致（`claude-sonnet-4.6` / `gpt-5.4-mini`），`table3_max_tokens` 同为 24000——**模型配置本身已一致**。
> 3. 但 `PRISMA_output_policy\` 下残留了 2026-07-11 对 P001 做的单份测试数据（表1AI字段/表2/表1复核各1行，表3为空、表2复核和表3复核未跑），是不完整的半成品痕迹；已于 2026-07-12 清空重置为空表（不含数据行），避免真正全量跑时因断点续跑机制误跳过 P001 而残留一份不完整/不一致的记录。
> 4. 复查中发现并修复一个真实 bug：`step1_fill_table1.py`（文献侧、政策侧均有）用的是追加写入器，重复运行会导致 `table1_auto.csv` 行数成倍膨胀（政策侧曾从 120 行变 240 行）；已改为每次覆盖重建，并验证连续两次运行后仍稳定为 120 行。

---

## 1. 一句话概述

把文献流水线（254 篇学术论文 → PRISMA 三张子表 AI 编码）的整套方法**平行复制一份**，
应用到 `policy_stage3_120_markdown\markdown\` 下的 **120 篇政策/法规/标准/伦理规范/
企业自律文件**，产出结构与文献流水线**逐字段对齐**的编码结果，便于未来把"学术研究提出的
治理框架"与"实际生效/发布的政策法规"合并进同一个风险指标候选池，共同支撑本项目的风险模型构建。

两条流水线**完全独立**（各自的输出目录、索引文件、模板、CSV、Excel 互不覆盖），互不干扰。

---

## 2. 与文献流水线的关键差异

| 维度 | 文献流水线（254篇） | 政策流水线（120篇，本说明） |
|---|---|---|
| 输入全文 | `new_work\DOI_*.md` | `policy_stage3_120_markdown\markdown\Pxxx_标题.md` |
| ID 规则 | `article_id`（如 DOI_xxxx） | `policy_id`（如 P001，取自文件名前缀，正好对应检索记录表「Stage3纳入清单_120」的「序号」列） |
| 元数据来源 | `articles_complete.xlsx`（作者/期刊/摘要/DOI等结构化字段） | `政策文献检索记录表_120篇.xlsx`「Stage3纳入清单_120」sheet（仅有来源渠道/检索路径/核查结论，**没有**作者/期刊/摘要），元数据靠 AI 从标题+全文提取 |
| 表1 字段 | 作者年份/第一作者/通讯作者/期刊/DOI 等学术元数据 | **发布机构/发文字号/发布日期/施行日期/政策文件类型-效力位阶/规制对象**等法规元数据（11个AI字段，多于文献表1的7个，因为政策元数据更依赖AI从全文提取） |
| 表2（RQ1-4） | 字段与受控词表 | **与文献表2完全一致**（同一套 XML 标签/下拉选项），仅 prompt 措辞改为"政策/法规/条款" |
| 表3（风险维度） | 字段与受控词表 | **与文献表3完全一致**（同一套 XML 标签/下拉选项/二级类别表/归一化术语表），**目的是让两批风险项可以直接 UNION 合并**，共同聚类统计 |
| "中国情境推断"标注规则 | 原文基本不讨论中国情境 → 几乎总是要标"（推断）" | **按文件来源区分**：中国大陆发布的法规（网信办/科技部/国务院/地方政府等）本身讨论的就是中国场景，**不算推断**；境外/国际组织/跨国企业文件（NIST/OECD/欧盟AI法案/OpenAI/Anthropic等）判断"移植到中国地方政府"**仍需标"（推断）"** |
| Excel 模板 | 外部提供的 `AI_PRISMA_数据编码表_风险模型构建模板(1).xlsx` | 无现成模板，由 `build_policy_template.py` 程序化生成 `policy_stage3_120_markdown\政策_PRISMA_数据编码表_模板.xlsx`（02/03 sheet 与文献模板逐列对齐） |
| 配置/密钥 | `技术细节\coding_config.json` | `policy_pipeline\coding_config.json`（独立配置，可单独调模型，共用同一份 OpenRouter 密钥来源） |

---

## 3. 数据资产

| 资产 | 路径 | 说明 |
|---|---|---|
| 政策全文 Markdown | `new_work\policy_stage3_120_markdown\markdown\Pxxx_标题.md` | 120 份，文件名前缀 `Pxxx` 与检索记录表「序号」一一对应（已验证：1~120 无缺号无重号） |
| 检索记录表 | `new_work\政策文献检索记录表_120篇.xlsx` | 用其中「Stage3纳入清单_120」sheet：序号/路径A-B/来源/Path-Query/纳入标题/核查结论/备注 |
| 政策索引 | `policy_pipeline\policy_markdown_index.json` | 由 `build_policy_index.py` 生成，`policy_id → primary_path` + 检索记录字段（**自动生成，可重复运行覆盖**） |
| 政策 PRISMA 模板 | `policy_stage3_120_markdown\政策_PRISMA_数据编码表_模板.xlsx` | 由 `build_policy_template.py` 生成（5 sheet，结构见下） |
| API 密钥 | `work\AgentSLR-main\config.json` | 与文献流水线共用同一份 `openrouter_api_key`（已验证文件存在） |

**政策 PRISMA 模板结构**（表头第4行，数据从第5行开始，与文献模板同一约定）：

| sheet | 内容 | 粒度 | 字段数 |
|---|---|---|---|
| `00_填写说明` | 使用说明（含与文献流水线差异提示） | — | — |
| `01_政策基本信息_RQ映射` | 政策专属基本信息 | 一份一行 | 21 |
| `02_核心编码表` | RQ1–RQ4 编码（**与文献表2逐字段一致**） | 一份一行 | 39（含 2026-07-10 新增的4个创新收益字段） |
| `03_风险维度指标拆解` | 风险项（**与文献表3逐字段一致**） | **一份多行** | 28 |
| `04_编码手册与选项` | 政策版取值口径定义 | — | — |

> 字段数已随 2026-07-10 模板修订同步更新（原文写的 25/35/31 是修订前的旧数字，2026-07-12 复查更正）；02/03 两张表已用脚本逐列比对，与 `..\PRISMA_编码表_模板_20260710修订版.xlsx` 完全一致。

---

## 4. 目录结构

```
new_work\
├── policy_stage3_120_markdown\
│   ├── markdown\Pxxx_标题.md              ← 120 份全文（已有，不要改）
│   └── 政策_PRISMA_数据编码表_模板.xlsx     ← build_policy_template.py 生成
├── 政策文献检索记录表_120篇.xlsx            ← 已有，只读
├── PRISMA_output_policy\                   ← 本流水线所有输出（自动创建）
│   ├── v1_primary\
│   │   ├── table1_auto.csv                 ← step1 产出（已跑，无AI）
│   │   ├── table1_ai_fields.csv            ← step1b 产出（未跑）
│   │   ├── table2_ai_draft.csv             ← step2 产出（未跑）
│   │   └── table3_ai_draft.csv             ← step3 产出（未跑）
│   ├── v2_secondary\                       ← step1c/5/6 产出（未跑）
│   └── 政策_PRISMA_编码表_AI草稿版.xlsx     ← step4 产出（已跑一次，仅含表1基础字段）
└── 技术细节\
    ├── （文献流水线原有文件，未改动）
    └── policy_pipeline\                    ← 本次新增，完全独立目录
        ├── common.py                       ← 政策版公共工具（路径/索引/CSV/XML解析）
        ├── llm_client.py                   ← OpenRouter封装（与文献版内容一致，独立文件）
        ├── coding_config.json              ← 政策流水线独立配置
        ├── build_policy_index.py           ← 生成 policy_markdown_index.json（已跑）
        ├── build_policy_template.py        ← 生成政策 Excel 模板（已跑）
        ├── policy_markdown_index.json      ← 索引产出（已生成）
        ├── policy_markdown_index.md        ← 人类可读索引表（已生成）
        ├── step1_fill_table1.py            ← 表1基础字段，无AI（已跑）
        ├── step1b_ai_table1.py             ← 表1 AI字段，主AI（未跑）
        ├── step1c_secondary_review_table1.py ← 表1辅AI复核（未跑）
        ├── step2_code_table2.py            ← 表2主AI编码（未跑）
        ├── step3_code_table3.py            ← 表3主AI编码（未跑）
        ├── step5_secondary_review.py       ← 表2辅AI复核（未跑）
        ├── step6_secondary_review_table3.py ← 表3辅AI复核（未跑）
        ├── step4_export_to_excel.py        ← 汇总写回Excel（已跑一次）
        ├── qc_report.py                    ← 质检报告（已跑，当前全部"无数据"因AI步骤未跑）
        └── prompts\
            ├── table1_ai_prompt.md
            ├── table1_secondary_review_prompt.md
            ├── table2_coding_prompt.md
            ├── table2_secondary_review_prompt.md
            ├── table3_coding_prompt.md
            └── table3_secondary_review_prompt.md
```

---

## 5. 当前进度（本次会话已完成 / 未完成）

**已完成（无 API 调用，零费用）：**
- ✅ 全部代码：`policy_pipeline\` 下 common/llm_client/config/build_index/build_template/8 个 step 脚本/qc_report
- ✅ 全部 6 份政策版 prompt（对齐文献版结构，调整了元数据字段、"中国情境推断"标注规则），已同步 2026-07-10 创新收益字段与四类模型纳入层级提示
- ✅ `build_policy_index.py` 已运行：120 篇全部匹配成功，无缺号无重号
- ✅ `build_policy_template.py` 已运行：生成了政策 Excel 模板，02/03 sheet 与文献 20260710 修订版模板逐列核对一致（39/28 字段）
- ✅ `step1_fill_table1.py` 已运行：120 行基础字段（政策ID/标题/来源渠道/检索路径/检索记录备注）写入 CSV；2026-07-12 修复了重复运行导致行数翻倍的 bug，现每次运行均全量覆盖重建、幂等可重复
- ✅ `step4_export_to_excel.py` 已运行验证链路：`政策_PRISMA_编码表_AI草稿版.xlsx` 已生成并含 120 行表1基础数据（AI字段留空，待 step1b/2/3 跑完后自动填入）
- ✅ 全部脚本 `py_compile` 语法检查通过
- ✅ 2026-07-11 曾用 P001（NIST AI 100-1）做过 step1b/step2/step1c 单份连通性测试，确认 API 调用、XML 解析、Excel 写回链路均正常；2026-07-12 复查后已清空该测试数据（详见文首"2026-07-12 复查说明"），当前 CSV 均为空表，无残留半成品

**未完成（涉及 API 调用/费用，由你决定何时运行）：**
- ⬜ `step1b_ai_table1.py`（主AI提取表1的9个AI字段：发布机构/发文字号/发布日期/施行日期/国家地区/规制对象/应用场景/文件类型/核心贡献）
- ⬜ `step1c_secondary_review_table1.py`（辅AI复核表1）
- ⬜ `step2_code_table2.py`（主AI编码表2 RQ1-4）
- ⬜ `step3_code_table3.py`（主AI提取表3风险维度）
- ⬜ `step5_secondary_review.py` / `step6_secondary_review_table3.py`（辅AI复核表2/表3）
- ⬜ 上述任一步跑完后需重新运行 `step4_export_to_excel.py` 把新结果写回Excel

---

## 6. 如何运行（建议顺序，与文献流水线一致）

```bash
cd new_work\技术细节\policy_pipeline

# 0. 连通性自检（可选，用极小 token 验证 API key 有效）
python llm_client.py

# 1. 小样本验证（推荐先跑 3 篇，确认 prompt 输出符合预期再全量）
python step1b_ai_table1.py --limit 3
python step2_code_table2.py --limit 3
python step3_code_table3.py --limit 3
python step1c_secondary_review_table1.py --limit 3
python step5_secondary_review.py --limit 3
python step6_secondary_review_table3.py --limit 3
python step4_export_to_excel.py
python qc_report.py

# 2. 确认小样本质量后，去掉 --limit 全量跑（120篇）
python step1b_ai_table1.py
python step2_code_table2.py
python step3_code_table3.py
python step1c_secondary_review_table1.py
python step5_secondary_review.py
python step6_secondary_review_table3.py
python step4_export_to_excel.py
python qc_report.py
```

**注意**：全量跑之前，如果小样本验证阶段的 3 篇已经写入了 CSV（断点续跑机制），全量运行会自动
跳过这 3 篇（视为已完成）。如果想让全量结果完全一致地重新覆盖，可先删除
`PRISMA_output_policy\v1_primary\` 和 `v2_secondary\` 下的 CSV 后再跑（`table1_auto.csv` 由
step1 无AI生成，不受影响，无需删除）。

**费用参考**：文献流水线 254 篇（全文平均更长）全量约 $95~100（sonnet-4.6 主编码 + gpt-5.4-mini
复核）。120 篇政策/法规全文通常短于学术论文全文，实际成本请在小样本验证后用
`llm.print_usage()` 的 token 统计估算全量费用，再决定是否继续。

---

## 7. 后续：与文献流水线风险指标池合并（未来工作，非本次范围）

由于表3（风险维度指标拆解）字段与受控词表**逐字段对齐**，未来可以：
1. 分别导出两条流水线的 `table3_ai_draft.csv`（及人工确认版）；
2. 按相同表头 UNION 成一张总表；
3. 用 `normalized_cn_name` 做跨来源（学术文献 vs 政策法规）的指标聚类统计，
   观察"学术界建议的风险维度"与"实际法规已规定的风险维度"的重合度和空白区（呼应 RQ3）。

本次代码未实现自动合并脚本（人工决定何时、以何种粒度合并更合适），仅确保了字段结构兼容。

---

*文档版本 1.0 | 2026-07-08 | 对镜 `..\PRISMA_编码流水线_项目说明.md`*

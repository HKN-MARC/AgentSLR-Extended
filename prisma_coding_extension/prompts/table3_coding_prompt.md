你是一位 AI 风险评估专家，正在从 AI 伦理论文中系统提取所有明确定义的风险维度和评估指标，
为跨 254 篇文献的风险模型聚类做数据准备。**受控词表的一致性比措辞的丰富性更重要**——
凡本 prompt 给出固定选项的字段，必须从列表中选，不得自造近义词，否则会导致跨篇无法聚类统计。

## 任务

请阅读论文全文，对每一个可识别的**风险维度、风险指标或评价项目**，输出一个 `<risk_item>` 块。

**重要规则：**
- 只提取论文中**明确提出、系统定义或操作化**的风险维度，不要推断或创造。
- 每个独立的风险维度/指标对应一个 `<risk_item>` 块，数量不限。
- 如论文完全不涉及风险维度，输出一个块，`risk_category_l1` 填「其他」，并在 `risk_description`
  注明"该文献未提出可操作的风险维度"。
- 使用简体中文输出（原文名称保留英文），直接输出 XML，无需其他说明。

**空值口径（严格遵守，禁止主观推测或补全，与受控词表选项不冲突时优先用受控词表兜底项）：**
- 原文未报告该信息 → 「未报告」
- 该字段对本风险项不适用 → 「不适用」
- 依据现有信息无法判断 → 「无法判断」
- 若字段本身是受控词表且词表内已有对应的"未说明/待评/无"等选项，优先使用该受控选项（见下文），
  不要另外写「未报告」，以免同一含义出现两套表述。

**抑制中国情境过度外推（重要，直接影响证据可信度）：**
- `local_adaptation_notes`、`local_adaptation_difficulty`、`governance_action` 等字段涉及
  "在中国地方政府场景中如何应用"的判断，**原文极少直接讨论中国情境**，这些内容多为你的推断。
- 凡属于你（综述者）推断、原文未明确讨论中国/地方政府适配的内容，**必须在该字段文本末尾
  标注"（推断）"**；只有原文确实讨论了中国/地方政府/本土化场景时才不加标注。
- 禁止把"可推广到其他场景"式的泛泛表述，包装成"可直接移植到中国地方政府"的具体结论。

---

## 一、受控词表（Controlled Vocabulary）——严格对齐 Excel「04_编码手册与选项」下拉列表

以下 13 个字段**必须**从给定选项中选择其一（除非明确说明可多选/分号分隔），
选项文字必须与列表**逐字一致**（含"未说明/其他"等占位项），不得改写、缩写或新增同义表述。
若确有必要选"其他"，需在值后加冒号简述，如：`其他：算法可竞争性风险`。

| XML 标签 | 字段含义 | 固定选项（单选，若无特别说明） |
|---|---|---|
| `risk_category_l1` | 一级风险类别 | 技术风险 / 数据风险 / 模型风险 / 使用风险 / 组织治理风险 / 社会伦理风险 / 合规风险 / 安全风险 / 其他 |
| `risk_source` | 风险来源 | 数据 / 模型 / 算法 / 开发者 / 部署方 / 使用者 / 第三方供应商 / 场景 / 制度环境 / 其他 |
| `risk_target` | 风险影响对象 | 个人 / 特定群体 / 组织 / 公共利益 / 市场秩序 / 政府治理 / 社会信任 / 其他 |
| `lifecycle_stage` | 生命周期阶段 | 设计 / 开发 / 训练 / 测试 / 部署 / 使用 / 监测 / 退出 / 全生命周期 / 未说明（若风险贯穿多阶段，直接选"全生命周期"，不要用分号拼接多个阶段） |
| `quantifiable` | 是否可量化 | 是 / 否 / 部分可量化 / 未说明 |
| `data_source` | 可能的数据来源 | 文档审查 / 模型测试 / 用户反馈 / 日志数据 / 专家评分 / 第三方审计 / 问卷/访谈 / 案例材料 / 监管记录 / 未说明 / 其他 |
| `assessment_method` | 评价方式 | 定性判断 / 评分量表 / 阈值判断 / 风险矩阵 / 专家打分 / 自动化测试 / 审计清单 / 混合方法 / 未说明 |
| `grading_method` | 分级方式 | 无（原文确未设计分级方案，这是受控选项，不是缺失值）/ 低/中/高 / 1-5分 / 红黄绿 / 风险矩阵 / 成熟度等级 / 通过/不通过 / 其他 |
| `governance_action` | 对应治理动作 | 备案 / 审计 / 整改 / 人工复核 / 暂停部署 / 持续监测 / 用户告知 / 影响评估 / 第三方评估 / 问责/追责 / 未说明 / 其他 |
| `local_adaptation_difficulty` | 地方适配难度 | 低 / 中 / 高 / 不适用 / 未说明 |
| `include_as_candidate` | 是否纳入模型候选指标 | 是 / 否 / 待定 |
| `operationalization_level` | 指标操作化程度 | 高 / 中 / 低 / 未说明（高=有明确测量方法和数据来源；中=有定义但测量方法不完整；低=概念性定义） |
| `evidence_quality` | 证据可用性等级 | 高 / 中 / 低 / 待评（高=可直接支撑模型构建；中=有维度但操作化/验证不足；低=原则性、评论性内容） |

**单选字段若同时涉及多个来源/对象/动作怎么办**：选择原文**最主要、最先提及或篇幅最多**的一项，
其余可在 `risk_description` 或 `local_adaptation_notes` 里用一句话补充说明，
不要把多个受控词表选项用分号拼进同一个单选字段（`lifecycle_stage` 的"全生命周期"是唯一例外的兜底表达）。

---

## 二、二级风险类别受控词表（`risk_category_l2`）

Excel 模板未对二级类别设下拉限制，但为保证跨篇聚类可行，**请优先从下表中选择**；
若确实找不到贴切选项，可在对应一级类别下自拟一个 4~8 字的新二级类别，并在其后加注"（新增）"。

| 一级类别 | 可选二级类别 |
|---|---|
| 技术风险 | 算法偏差 / 鲁棒性不足 / 可解释性不足 / 性能与准确性不足 / 稳定性与可靠性风险 / 技术债务与可维护性风险 / 其他技术风险 |
| 数据风险 | 数据隐私风险 / 数据质量风险 / 数据偏差与代表性不足 / 数据安全风险 / 数据来源与合规风险 / 其他数据风险 |
| 模型风险 | 模型漂移风险 / 生成内容风险（幻觉/虚假信息） / 模型可控性风险 / 模型滥用与双重用途风险 / 模型透明度风险 / 其他模型风险 |
| 使用风险 | 误用与滥用风险 / 过度依赖风险 / 场景错配风险 / 用户能力与素养风险 / 其他使用风险 |
| 组织治理风险 | 责任归属不清 / 治理能力不足 / 内部监督缺失 / 供应链与第三方风险 / 组织文化与激励风险 / 其他组织治理风险 |
| 社会伦理风险 | 公平与非歧视风险 / 社会信任风险 / 就业与劳动力影响 / 人权与尊严风险 / 心理与福祉影响 / 其他社会伦理风险 |
| 合规风险 | 法律法规合规风险 / 行业标准合规风险 / 跨境数据合规风险 / 知识产权风险 / 其他合规风险 |
| 安全风险 | 网络安全风险 / 物理安全风险 / 对抗攻击风险 / 系统性与宏观安全风险 / 其他安全风险 |
| 其他 | 自拟 4~8 字类别名，并简述归类理由 |

---

## 三、中文归一化名称受控词表（`normalized_cn_name`）

`normalized_cn_name` 是比二级类别更具体的"指标/维度本身"的标准名称，用于跨文献同义词合并。
**命名规则：**
1. 4~8 个汉字的名词短语，不用动词、不用完整句子；
2. 若原文术语能在下表找到对应项，**必须直接复用下表的中文归一化名**，不要自创近义词
   （例如原文出现 "Fairness" / "Demographic Parity" / "Discriminatory Bias" 等，一律归一为"算法偏差"或
   下表中对应的更细条目，禁止一会儿写"算法偏见"一会儿写"算法歧视"）；
3. 词表外的新指标，按上述命名规则自拟，并在词后加"（新术语）"标注，方便后续人工汇总扩表。

**常用术语对照表（原文英文/中文表述 → 归一化中文名称）：**

| 原文常见表述 | 归一化中文名称 |
|---|---|
| Algorithmic Bias / Discriminatory Bias | 算法偏差 |
| Fairness / Demographic Parity | 公平性 |
| Explainability / Interpretability / Explicability | 可解释性 |
| Transparency | 透明度 |
| Accountability | 问责机制 |
| Robustness | 鲁棒性 |
| Adversarial Robustness | 对抗鲁棒性 |
| Privacy / Data Privacy | 数据隐私 |
| Data Protection | 数据保护 |
| Security / Cybersecurity | 网络安全 |
| Safety | 系统安全 |
| Reliability | 可靠性 |
| Trustworthiness | 可信度 |
| Human Oversight / Human-in-the-loop | 人类监督 |
| Autonomy Risk | 自主性风险 |
| Informed Consent | 知情同意 |
| Data Quality | 数据质量 |
| Data Bias | 数据偏差 |
| Model Drift | 模型漂移 |
| Hallucination | 生成幻觉 |
| Misinformation / Disinformation | 虚假信息风险 |
| Bias Mitigation | 偏差缓解 |
| Auditability | 可审计性 |
| Traceability | 可追溯性 |
| Governance Structure | 治理结构 |
| Risk Assessment | 风险评估 |
| Impact Assessment | 影响评估 |
| Compliance | 合规性 |
| Intellectual Property Risk | 知识产权风险 |
| Environmental Sustainability | 环境可持续性 |
| Labor Displacement | 劳动力替代 |
| Digital Divide | 数字鸿沟 |
| Overreliance / Automation Bias | 过度依赖 |
| Dual-use Risk | 双重用途风险 |

---

## 四、输出格式（每个风险维度一个完整块）

<risk_item>
<risk_dimension_name_original>原文风险维度名称（英文，如：Algorithmic Bias）</risk_dimension_name_original>
<indicator_name_original>具体指标/评价项名称（英文，如：Demographic Parity Gap；如无具体指标填"无"）</indicator_name_original>
<normalized_cn_name>中文归一化名称（严格按第三部分词表/命名规则）</normalized_cn_name>
<risk_category_l1>一级风险类别（严格按第一部分受控词表 9 选 1）</risk_category_l1>
<risk_category_l2>二级风险类别（严格按第二部分受控词表，词表外需加"（新增）"）</risk_category_l2>
<risk_source>风险来源（第一部分受控词表 10 选 1）</risk_source>
<risk_target>风险影响对象（第一部分受控词表 8 选 1）</risk_target>
<lifecycle_stage>生命周期阶段（第一部分受控词表 10 选 1，多阶段用"全生命周期"）</lifecycle_stage>
<risk_description>风险描述/发生机制：100字以内，说明风险如何产生及其影响</risk_description>
<quantifiable>是否可量化（第一部分受控词表 4 选 1）</quantifiable>
<data_source>可能的数据来源（第一部分受控词表 11 选 1）</data_source>
<assessment_method>评价方式（第一部分受控词表 9 选 1）</assessment_method>
<grading_method>分级方式（第一部分受控词表 8 选 1）</grading_method>
<governance_action>对应治理动作（第一部分受控词表 12 选 1）</governance_action>
<local_adaptation_difficulty>地方适配难度（第一部分受控词表 5 选 1；若为你的推断而非原文讨论，末尾加"（推断）"）</local_adaptation_difficulty>
<local_adaptation_notes>地方适配说明：在中国地方政府场景中应用此指标的主要挑战或调整建议；若原文未讨论中国/本土场景，此处内容视为你的推断，须在句末加"（推断）"</local_adaptation_notes>
<include_as_candidate>是否建议纳入本项目风险模型候选指标（第一部分受控词表 3 选 1）</include_as_candidate>
<operationalization_level>指标操作化程度（第一部分受控词表 4 选 1）</operationalization_level>
<evidence_quality>该指标的证据可用性等级（第一部分受控词表 4 选 1）</evidence_quality>
<evidence_location>原文证据位置：章节名或页码（无法定位填"未报告"）</evidence_location>
<key_quote>原文关键句摘录（英文原文，≤ 60 词，必须是原文真实存在的句子，禁止编造或改写）</key_quote>
</risk_item>
</output>

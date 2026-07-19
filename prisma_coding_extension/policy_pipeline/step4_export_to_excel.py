# -*- coding: utf-8 -*-
"""
step4_export_to_excel.py — 汇总所有 CSV 产出，导出为最终 Excel 编码表（政策/法规侧）

以 政策_PRISMA_数据编码表_模板.xlsx 为底（保留 00/04 说明与手册两个静态 sheet
及 01/02/03 三张数据表的表头/说明/格式），从各 step 产出的 CSV 读取数据写入对应数据行，
并新增 3 个「辅助AI复核意见」sheet（模板中没有，每次运行按 CSV 重新生成）。

字段结构与文献侧 step4 完全镜像（表2/表3 字段与文献侧字段名完全一致，便于两批数据
后续合并分析），仅 id 列改为 policy_id，表1 字段改为政策专属的 21 字段。

产出：PRISMA_output_policy/政策_PRISMA_编码表_AI草稿版.xlsx（每次运行整体重新生成）。

运行：python step4_export_to_excel.py
"""
import os
import shutil

import openpyxl
from openpyxl.styles import Font, PatternFill

import common
from step1_fill_table1 import OUTPUT_CSV as T1_AUTO_CSV, T1_FIELDS
from step1b_ai_table1 import OUTPUT_CSV as T1AI_CSV
from step2_code_table2 import OUTPUT_CSV as T2_CSV
from step3_code_table3 import OUTPUT_CSV as T3_CSV
from step5_secondary_review import OUTPUT_CSV as T2_REV_CSV
from step6_secondary_review_table3 import OUTPUT_CSV as T3_REV_CSV
from step1c_secondary_review_table1 import OUTPUT_CSV as T1_REV_CSV

OUTPUT_XLSX = os.path.join(common.OUTPUT_DIR, '政策_PRISMA_编码表_AI草稿版.xlsx')

HEADER_ROW = 4
DATA_START_ROW = 5
HEADER_FILL = PatternFill('solid', fgColor='FFE7B3')
HEADER_FONT = Font(bold=True)

# 表2 数据列顺序（与文献侧字段结构完全一致，对应 Excel「02_核心编码表」第 4 行表头，39 列）
T2_COL_SOURCE = [
    'policy_id', 'title_short',
    'rq_support', 'core_contribution_type',
    'rq1_governance_logic', 'rq1_analysis_unit', 'rq1_assumptions', 'rq1_framework_structure',
    'rq1_risk_scope', 'rq1_lifecycle_coverage', 'rq1_operationalization', 'rq1_classification_mechanism',
    'rq2_direct_transfer', 'rq2_contextualization', 'rq2_transfer_limits', 'rq2_local_adaptability',
    'rq3_normative_gap', 'rq3_structural_gap', 'rq3_unexplored',
    'rq4_methods', 'rq4_indicator_systems', 'rq4_validation', 'rq4_model_insights',
    'evidence_quality', 'is_core_reference', 'evidence_location',
    'ai_model',
    None, None, None, None, None, None, None, None,
    'innovation_benefit_mentioned', 'innovation_benefit_description',
    'innovation_evidence_location', 'innovation_stage_treatment',
]

# 表3 数据列顺序（与文献侧字段结构完全一致，28 列；含 include_as_candidate /
# evidence_quality / model_priority_hint 三字段不写入 Excel，仅保留在 CSV）
T3_COL_SOURCE = [
    'policy_id', 'title_short', 'indicator_row_id',
    'risk_dimension_name_original', 'indicator_name_original', 'normalized_cn_name',
    'risk_category_l1', 'risk_category_l2', 'risk_source', 'risk_target', 'lifecycle_stage',
    'risk_description', 'quantifiable', 'data_source', 'assessment_method', 'grading_method',
    'governance_action', 'local_adaptation_difficulty', 'local_adaptation_notes',
    'operationalization_level', 'evidence_location', 'key_quote',
    None, None, None, None, None, None,
]

T2_REVIEW_COLS = [
    'policy_id', 'title_short', 'secondary_ai_model', 'run_timestamp',
    'found_hallucination', 'found_omission', 'found_insufficient_evidence',
    'found_overreach', 'evidence_location_issue', 'controlled_vocab_violation',
    'fields_need_human_review', 'revision_suggestion', 'review_basis', 'overall_reliability',
]

T3_REVIEW_COLS = [
    'policy_id', 'title_short', 'secondary_ai_model', 'run_timestamp', 'primary_item_count',
    'risk_item_count_expected', 'found_fabricated_items', 'found_omission',
    'found_classification_error', 'controlled_vocab_violation', 'found_overreach',
    'quote_issue', 'items_need_human_review', 'revision_suggestion', 'overall_reliability',
]

T1_REVIEW_COLS = [
    'policy_id', 'title_short', 'secondary_ai_model', 'run_timestamp',
    'controlled_vocab_violation', 'subject_scenario_accurate', 'contribution_hallucination',
    'fields_need_human_review', 'revision_suggestion', 'overall_reliability',
]

T2_REVIEW_HEADERS = [
    '政策ID', '标题简写', '辅助AI模型/版本', '复核时间', '是否发现幻觉', '是否发现遗漏',
    '是否发现证据不足', '是否发现过度推断', '证据位置问题', '受控词表违规', '需人工重点核验字段',
    '建议修订内容', '复核依据', '整体可靠性评级',
]
T3_REVIEW_HEADERS = [
    '政策ID', '标题简写', '辅助AI模型/版本', '复核时间', '主AI抽取项数', '应有风险项数(复核判断)',
    '是否发现捏造项', '是否发现遗漏', '是否分类/归一化错误', '受控词表违规', '是否过度判断',
    '引用/证据不实', '需人工重点核验项', '建议修订内容', '整体可靠性评级',
]
T1_REVIEW_HEADERS = [
    '政策ID', '标题简写', '辅助AI模型/版本', '复核时间', '受控词表违规',
    '规制对象/应用场景是否准确', '核心贡献是否捏造', '需人工重点核验字段', '建议修订内容', '整体可靠性评级',
]


def write_data_rows(ws, col_source, rows):
    for r_idx, row in enumerate(rows, start=DATA_START_ROW):
        for c_idx, key in enumerate(col_source, start=1):
            ws.cell(row=r_idx, column=c_idx, value=(row.get(key, '') if key else ''))


def add_review_sheet(wb, sheet_name, title, headers, col_source, rows):
    ws = wb.create_sheet(sheet_name)
    ws.cell(row=1, column=1, value=title).font = Font(bold=True)
    for c_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=HEADER_ROW, column=c_idx, value=h)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
    write_data_rows(ws, col_source, rows)
    for i in range(1, len(headers) + 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = 20
    return ws


def main():
    common.ensure_dirs()
    if not os.path.exists(common.TEMPLATE_XLS):
        raise FileNotFoundError(f'模板不存在：{common.TEMPLATE_XLS}')

    shutil.copy(common.TEMPLATE_XLS, OUTPUT_XLSX)
    wb = openpyxl.load_workbook(OUTPUT_XLSX)

    # ── 01：政策基本信息 + RQ映射（table1_auto + table1_ai_fields 合并）──
    auto_rows = common.read_csv_rows(T1_AUTO_CSV)
    ai_rows   = {r['policy_id']: r for r in common.read_csv_rows(T1AI_CSV)}
    t1_rows = []
    for r in auto_rows:
        merged = dict(r)
        ai = ai_rows.get(r.get('政策ID', ''))
        if ai:
            merged['发布机构']          = ai.get('issuing_authority', '')
            merged['发文字号']          = ai.get('document_number', '')
            merged['发布日期']          = ai.get('promulgation_date', '')
            merged['施行日期']          = ai.get('effective_date', '')
            merged['国家/地区/适用范围'] = ai.get('country_region', '')
            merged['规制对象']          = ai.get('research_subject', '')
            merged['应用场景']          = ai.get('application_scenario', '')
            merged['政策文件类型/效力位阶'] = ai.get('doc_type', '')
            merged['核心贡献一句话']     = ai.get('core_contribution', '')
        t1_rows.append(merged)
    ws1 = wb['01_政策基本信息_RQ映射']
    for r_idx, row in enumerate(t1_rows, start=DATA_START_ROW):
        for c_idx, field in enumerate(T1_FIELDS, start=1):
            ws1.cell(row=r_idx, column=c_idx, value=row.get(field, ''))
    print(f'写入/更新 {len(t1_rows)} 份 → 01_政策基本信息_RQ映射')

    # ── 02：核心编码表 ────────────────────────────────────────────────
    t2_rows = common.read_csv_rows(T2_CSV)
    write_data_rows(wb['02_核心编码表'], T2_COL_SOURCE, t2_rows)
    print(f'写入/更新 {len(t2_rows)} 份 → 02_核心编码表')

    # ── 03：风险维度指标拆解 ──────────────────────────────────────────
    t3_rows = common.read_csv_rows(T3_CSV)
    write_data_rows(wb['03_风险维度指标拆解'], T3_COL_SOURCE, t3_rows)
    print(f'写入 {len(t3_rows)} 行 → 03_风险维度指标拆解')

    # ── 05/06/07：辅助AI复核意见（模板中没有，全新生成）────────────────
    t2rev = common.read_csv_rows(T2_REV_CSV)
    add_review_sheet(wb, '05_辅助AI复核意见_表2',
                     '表2 辅助 AI 批判性复核意见（版本留痕，供人类编码员核验参考）',
                     T2_REVIEW_HEADERS, T2_REVIEW_COLS, t2rev)
    print(f'写入 {len(t2rev)} 行 → 05_辅助AI复核意见_表2（新增）')

    t3rev = common.read_csv_rows(T3_REV_CSV)
    add_review_sheet(wb, '06_辅助AI复核意见_表3',
                     '表3 辅助 AI 批判性复核意见（版本留痕，供人类编码员核验参考）',
                     T3_REVIEW_HEADERS, T3_REVIEW_COLS, t3rev)
    print(f'写入 {len(t3rev)} 行 → 06_辅助AI复核意见_表3（新增）')

    t1rev = common.read_csv_rows(T1_REV_CSV)
    add_review_sheet(wb, '07_辅助AI复核意见_表1',
                     '表1 辅助 AI 批判性复核意见（版本留痕，供人类编码员核验参考）',
                     T1_REVIEW_HEADERS, T1_REVIEW_COLS, t1rev)
    print(f'写入 {len(t1rev)} 行 → 07_辅助AI复核意见_表1（新增）')

    wb.save(OUTPUT_XLSX)
    print(f'\n✓ 导出完成 → {OUTPUT_XLSX}')


if __name__ == '__main__':
    main()

# -*- coding: utf-8 -*-
"""
qc_report.py — 政策编码结果质控报告（无 API 调用）

对已产出的 CSV 做自动质检，帮助定位 prompt/模型问题：
  - 表1AI/表2：各字段空缺率（空定义见 common.EMPTY_VALUES）
  - 表2：evidence_quality 等级分布
  - 表3：每份平均风险维度数、占位行数
  - 复核：辅助 AI 命中问题（幻觉/遗漏/证据不足...）的份数统计

运行：python qc_report.py
"""
import common
from step2_code_table2 import OUTPUT_CSV as T2_CSV, FIELDS_T2
from step3_code_table3 import OUTPUT_CSV as T3_CSV
from step1b_ai_table1 import OUTPUT_CSV as T1AI_CSV, FIELDS_T1AI
from step5_secondary_review import OUTPUT_CSV as T2_REV_CSV
from step6_secondary_review_table3 import OUTPUT_CSV as T3_REV_CSV


def field_fill_report(rows, fields, title):
    print(f'\n== {title}（共 {len(rows)} 行）==')
    if not rows:
        print('  （无数据）')
        return
    for f in fields:
        empty = sum(1 for r in rows if common.is_empty_value(r.get(f)))
        rate = empty / len(rows) * 100
        flag = ' ⚠' if rate > 20 else ''
        print(f'  {f:32s}: 空 {empty:3d}/{len(rows)} ({rate:4.0f}%){flag}')


def dist_report(rows, field, title):
    print(f'\n== {title} ==')
    if not rows:
        print('  （无数据）')
        return
    import collections
    c = collections.Counter()
    for r in rows:
        v = (r.get(field) or '').strip()
        key = v[:2] if v else '(空)'
        c[key] += 1
    for k, n in c.most_common():
        print(f'  {k}: {n}')


def yes_count_report(rows, fields, title):
    print(f'\n== {title}（共 {len(rows)} 份）==')
    if not rows:
        print('  （无数据）')
        return
    for f in fields:
        yes = sum(1 for r in rows if (r.get(f) or '').strip().startswith('是'))
        print(f'  {f:32s}: 命中"是" {yes}/{len(rows)}')


def table3_report(rows):
    print(f'\n== 表3 风险维度统计（共 {len(rows)} 行）==')
    if not rows:
        print('  （无数据）')
        return
    import collections
    per_policy = collections.Counter(r['policy_id'] for r in rows)
    n_policies = len(per_policy)
    placeholder = sum(1 for r in rows if 'AI未抽取到' in (r.get('risk_description') or ''))
    avg = len(rows) / n_policies if n_policies else 0
    print(f'  覆盖政策/法规数: {n_policies}')
    print(f'  平均每份风险维度数: {avg:.1f}')
    print(f'  占位行数（未抽到 risk_item）: {placeholder}')
    c1 = collections.Counter((r.get('risk_category_l1') or '(空)').strip()[:6] for r in rows)
    print('  一级风险类别分布:')
    for k, n in c1.most_common():
        print(f'    {k}: {n}')
    c2 = collections.Counter((r.get('model_priority_hint') or '(空)').strip() for r in rows)
    print('  模型纳入层级（四类自动提示，2026-07-10 起不再写入 Excel，仅存 CSV）分布:')
    for k, n in c2.most_common():
        print(f'    {k}: {n}')


def main():
    print('=' * 60)
    print('政策/法规 PRISMA 编码质控报告')
    print('=' * 60)

    t1ai = common.read_csv_rows(T1AI_CSV)
    field_fill_report(t1ai, FIELDS_T1AI, '表1 AI字段 空缺率')

    t2 = common.read_csv_rows(T2_CSV)
    field_fill_report(t2, FIELDS_T2, '表2 字段空缺率')
    dist_report(t2, 'evidence_quality', '表2 证据可用性等级分布')
    dist_report(t2, 'innovation_benefit_mentioned', '表2 创新收益/公共价值提及情况分布（2026-07-10新增，不进入风险评分）')

    t3 = common.read_csv_rows(T3_CSV)
    table3_report(t3)

    t2rev = common.read_csv_rows(T2_REV_CSV)
    yes_count_report(t2rev,
                     ['found_hallucination', 'found_omission',
                      'found_insufficient_evidence', 'found_overreach',
                      'evidence_location_issue'],
                     '表2 辅助AI复核 命中统计')

    t3rev = common.read_csv_rows(T3_REV_CSV)
    yes_count_report(t3rev,
                     ['found_fabricated_items', 'found_omission',
                      'found_classification_error', 'found_overreach', 'quote_issue'],
                     '表3 辅助AI复核 命中统计')

    print('\n完成。⚠ 标记表示空缺率 > 20%，建议检查 prompt 或模型。')


if __name__ == '__main__':
    main()

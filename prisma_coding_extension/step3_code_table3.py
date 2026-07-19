# -*- coding: utf-8 -*-
"""
step3_code_table3.py — 表3「风险维度/指标拆解」主 AI 初始编码（一篇→多行）

主 AI（claude）逐篇阅读全文，输出多个 <risk_item> 块，每块解析为一行，写入：
    PRISMA_output/v1_primary/table3_ai_draft.csv

- 每行分配 indicator_row_id = {article_id}_R01, _R02 ...
- 论文无风险维度时写 1 行占位（risk_description 注明）
- 自动生成「模型纳入层级」四类自动提示（辅助判断，非最终结论）
- 断点续跑（按 article_id）、API 错误跳过

【2026-07-10 模板修订】表3 Excel 表头移除了「是否纳入模型候选指标」「证据可用性等级」
「模型优先级自动提示」3 个列（原 31 字段→28 字段）。编码手册第 6 条改为要求"模型纳入
层级（四类自动提示）"：核心指标/场景化指标/方法参考/背景缺口。本脚本仍照旧向 AI 请求
`include_as_candidate`/`evidence_quality`，用于计算该四类提示并保留在 CSV 中供人工筛选
参考，但这三个字段不再写入 Excel（Excel 已无对应列，见 step4 的 T3_FIELD_MAP）。

运行：
    python step3_code_table3.py
    python step3_code_table3.py --limit 3
    python step3_code_table3.py --ids DOI_xxxx,DOI_yyyy   # 只处理指定文献
"""
import os
import argparse
import datetime

import common
from llm_client import LLMClient

PROMPT_FILE = os.path.join(common.PROMPTS_DIR, 'table3_coding_prompt.md')
OUTPUT_CSV  = os.path.join(common.V1_DIR, 'table3_ai_draft.csv')

FIELDS_T3 = [
    'risk_dimension_name_original', 'indicator_name_original',
    'normalized_cn_name', 'risk_category_l1', 'risk_category_l2',
    'risk_source', 'risk_target', 'lifecycle_stage',
    'risk_description', 'quantifiable', 'data_source',
    'assessment_method', 'grading_method', 'governance_action',
    'local_adaptation_difficulty', 'local_adaptation_notes',
    'include_as_candidate', 'operationalization_level',
    'evidence_quality', 'evidence_location', 'key_quote',
]

META_COLS = ['article_id', 'title_short', 'indicator_row_id', 'ai_model',
             'run_timestamp', 'model_priority_hint']
ALL_COLS  = META_COLS + FIELDS_T3


def compute_priority_hint(row):
    """
    「模型纳入层级」四类自动提示（2026-07-10 编码手册第 6 条修订）：
    核心指标 / 场景化指标 / 方法参考 / 背景缺口。
    基于可量化(quantifiable)、适配难度(local_adaptation_difficulty)、
    操作化程度(operationalization_level)、证据等级(evidence_quality)、
    是否建议纳入候选(include_as_candidate) 五项启发式计算。
    仅作辅助判断（供人工按此四类筛选最终模型候选指标），最终由人工/负责人研判；
    该提示不写入 Excel（新模板已移除对应列），仅保留在 CSV 中。
    """
    inc   = (row.get('include_as_candidate') or '')
    quant = (row.get('quantifiable') or '')
    op    = (row.get('operationalization_level') or '')
    eq    = (row.get('evidence_quality') or '')
    diff  = (row.get('local_adaptation_difficulty') or '')

    if inc.startswith('否'):
        return '背景缺口'

    core_score = sum([
        quant.startswith('是'),
        op.startswith('高'),
        eq.startswith('高'),
        diff.startswith('低'),
    ])
    if core_score >= 3:
        return '核心指标'

    # 可量化/可操作但地方适配尚需调整 → 场景化指标（需转译后使用）
    if (quant.startswith('是') or quant.startswith('部分')) and not op.startswith('低'):
        return '场景化指标'

    # 概念性/证据不足，但仍提供方法或治理动作参考价值
    return '方法参考'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--ids', type=str, default='', help='只处理指定 article_id（逗号分隔），优先于 --limit')
    args = ap.parse_args()

    common.ensure_dirs()
    if not os.path.exists(PROMPT_FILE):
        raise FileNotFoundError(f'Prompt 文件不存在：{PROMPT_FILE}')
    system_prompt = open(PROMPT_FILE, encoding='utf-8').read()

    cfg = common.load_coding_config()
    max_chars = cfg.get('max_input_chars', 240000)
    t3_max_tokens = cfg.get('table3_max_tokens', 6000)
    llm = LLMClient(cfg)

    index = common.load_index()
    articles = index['articles']
    ids_filter = common.parse_ids_arg(args.ids)
    if ids_filter:
        articles = [a for a in articles if a['article_id'] in ids_filter]
    elif args.limit:
        articles = articles[:args.limit]

    done_ids = common.load_done_ids(OUTPUT_CSV)
    total = len(articles)
    print(f'表3 主AI编码 | 模型={llm.primary_model}')
    print(f'共 {total} 篇，已完成 {len(done_ids)} 篇\n')

    with common.CsvAppendWriter(OUTPUT_CSV, ALL_COLS) as writer:
        for i, rec in enumerate(articles, 1):
            aid = rec['article_id']
            if aid in done_ids:
                print(f'[{i}/{total}] 跳过（已完成）: {aid}')
                continue

            fulltext = common.read_fulltext(rec['primary_path'])
            if fulltext is None:
                print(f'[{i}/{total}] 警告：找不到 MD 文件，跳过: {aid}')
                continue
            fulltext = common.truncate_fulltext(fulltext, max_chars)
            user_msg = common.build_user_message(rec, fulltext)

            try:
                raw = llm.primary_code(system_prompt, user_msg, max_tokens=t3_max_tokens)
            except Exception as e:
                print(f'[{i}/{total}] 错误: {aid} -> {type(e).__name__}: {e}')
                continue

            items = common.parse_repeated_blocks(raw, 'risk_item', FIELDS_T3, default='')
            title = common.title_short(rec.get('title', ''))
            ts    = datetime.datetime.now().isoformat(timespec='seconds')

            if not items:
                # 未抽到任何 risk_item：写占位行
                items = [{f: '' for f in FIELDS_T3}]
                items[0]['risk_description'] = '该文献未提出可操作的风险维度（AI未抽取到 risk_item）'

            for idx, item in enumerate(items, 1):
                row = dict(item)
                row['article_id']       = aid
                row['title_short']      = title
                row['indicator_row_id'] = f'{aid}_R{idx:02d}'
                row['ai_model']         = llm.primary_model
                row['run_timestamp']    = ts
                row['model_priority_hint'] = compute_priority_hint(row)
                writer.write(row)

            print(f'[{i}/{total}] 完成: {aid} | 抽取 {len(items)} 个风险维度')

    llm.print_usage()
    print(f'\n✓ 表3 主AI编码完成 → {OUTPUT_CSV}')


if __name__ == '__main__':
    main()

# -*- coding: utf-8 -*-
"""
step2_code_table2.py — 表2「核心编码表（RQ1-RQ4）」主 AI 初始编码（一篇→一行）

主 AI（claude）逐篇阅读全文，按统一编码手册提取 RQ1-RQ4 核心编码字段 + 创新收益轻量
补充编码，写入：
    PRISMA_output/v1_primary/table2_ai_draft.csv

【2026-07-10 模板修订】新增 4 个创新收益/公共价值字段（innovation_*，不进入风险评分），
FIELDS_T2 由 24 个扩为 28 个；primary_max_tokens 因此从 4096 上调至 6144 避免截断。

运行：
    python step2_code_table2.py
    python step2_code_table2.py --limit 3
    python step2_code_table2.py --ids DOI_xxxx,DOI_yyyy   # 只处理指定文献
"""
import os
import argparse
import datetime

import common
from llm_client import LLMClient

PROMPT_FILE = os.path.join(common.PROMPTS_DIR, 'table2_coding_prompt.md')
OUTPUT_CSV  = os.path.join(common.V1_DIR, 'table2_ai_draft.csv')

FIELDS_T2 = [
    'rq_support', 'core_contribution_type',
    'rq1_governance_logic', 'rq1_analysis_unit', 'rq1_assumptions', 'rq1_framework_structure',
    'rq1_risk_scope', 'rq1_lifecycle_coverage', 'rq1_operationalization', 'rq1_classification_mechanism',
    'rq2_direct_transfer', 'rq2_contextualization', 'rq2_transfer_limits', 'rq2_local_adaptability',
    'rq3_normative_gap', 'rq3_structural_gap', 'rq3_unexplored',
    'rq4_methods', 'rq4_indicator_systems', 'rq4_validation', 'rq4_model_insights',
    'evidence_quality', 'is_core_reference', 'evidence_location',
    'innovation_benefit_mentioned', 'innovation_benefit_description',
    'innovation_evidence_location', 'innovation_stage_treatment',
]

META_COLS = ['article_id', 'title_short', 'ai_model', 'run_timestamp', 'ai_raw_response']
ALL_COLS  = META_COLS + FIELDS_T2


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
    print(f'表2 主AI编码 | 模型={llm.primary_model}')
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
                raw = llm.primary_code(system_prompt, user_msg)
            except Exception as e:
                print(f'[{i}/{total}] 错误: {aid} -> {type(e).__name__}: {e}')
                continue

            parsed = common.parse_xml_fields(raw, FIELDS_T2)
            parsed['article_id']       = aid
            parsed['title_short']      = common.title_short(rec.get('title', ''))
            parsed['ai_model']         = llm.primary_model
            parsed['run_timestamp']    = datetime.datetime.now().isoformat(timespec='seconds')
            parsed['ai_raw_response']  = (raw or '')[:2000]
            writer.write(parsed)
            print(f'[{i}/{total}] 完成: {aid} | 证据等级: {parsed.get("evidence_quality","?")[:20]}')

    llm.print_usage()
    print(f'\n✓ 表2 主AI编码完成 → {OUTPUT_CSV}')


if __name__ == '__main__':
    main()

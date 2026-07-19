# -*- coding: utf-8 -*-
"""
step5_secondary_review.py — 表2 辅助 AI 批判性复核

辅助 AI（gpt）读取「政策/法规全文 + 主 AI 表2编码结果」，进行审稿式批判复核，
输出复核意见（幻觉/遗漏/证据不足/过度推断/需人工重点核验字段等），写入：
    PRISMA_output_policy/v2_secondary/table2_secondary_review.csv

前置：需先运行 step2_code_table2.py 生成 v1_primary/table2_ai_draft.csv。

运行：
    python step5_secondary_review.py
    python step5_secondary_review.py --limit 3
    python step5_secondary_review.py --ids P001,P002   # 只处理指定政策文件
"""
import os
import argparse
import datetime

import common
from llm_client import LLMClient
from step2_code_table2 import FIELDS_T2, OUTPUT_CSV as T2_PRIMARY_CSV

PROMPT_FILE = os.path.join(common.PROMPTS_DIR, 'table2_secondary_review_prompt.md')
OUTPUT_CSV  = os.path.join(common.V2_DIR, 'table2_secondary_review.csv')

REVIEW_FIELDS = [
    'found_hallucination', 'found_omission', 'found_insufficient_evidence',
    'found_overreach', 'evidence_location_issue', 'controlled_vocab_violation',
    'fields_need_human_review', 'revision_suggestion', 'review_basis',
    'overall_reliability',
]

META_COLS = ['policy_id', 'title_short', 'secondary_ai_model', 'run_timestamp',
             'secondary_raw_response']
ALL_COLS  = META_COLS + REVIEW_FIELDS


def render_primary_coding(prow):
    """把主 AI 的表2编码结果重新渲染成 XML，供辅助 AI 逐字段核对。"""
    lines = []
    for f in FIELDS_T2:
        val = prow.get(f, '')
        lines.append(f'<{f}>{val}</{f}>')
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--ids', type=str, default='', help='只处理指定 policy_id（逗号分隔），优先于 --limit')
    args = ap.parse_args()

    common.ensure_dirs()
    if not os.path.exists(PROMPT_FILE):
        raise FileNotFoundError(f'Prompt 文件不存在：{PROMPT_FILE}')
    if not os.path.exists(T2_PRIMARY_CSV):
        raise FileNotFoundError(f'主AI表2结果不存在，请先运行 step2：{T2_PRIMARY_CSV}')
    system_prompt = open(PROMPT_FILE, encoding='utf-8').read()

    cfg = common.load_coding_config()
    max_chars = cfg.get('max_input_chars', 240000)
    llm = LLMClient(cfg)

    primary_rows = common.read_csv_rows(T2_PRIMARY_CSV)
    ids_filter = common.parse_ids_arg(args.ids)
    if ids_filter:
        primary_rows = [r for r in primary_rows if r['policy_id'] in ids_filter]
    elif args.limit:
        primary_rows = primary_rows[:args.limit]

    index = common.load_index()
    rec_by_id = {r['policy_id']: r for r in index['policies']}

    done_ids = common.load_done_ids(OUTPUT_CSV)
    total = len(primary_rows)
    print(f'表2 辅助AI复核 | 模型={llm.secondary_model}')
    print(f'待复核 {total} 份，已完成 {len(done_ids)} 份\n')

    with common.CsvAppendWriter(OUTPUT_CSV, ALL_COLS) as writer:
        for i, prow in enumerate(primary_rows, 1):
            pid = prow['policy_id']
            if pid in done_ids:
                print(f'[{i}/{total}] 跳过（已复核）: {pid}')
                continue

            rec = rec_by_id.get(pid)
            if rec is None:
                print(f'[{i}/{total}] 警告：索引缺 {pid}，跳过')
                continue
            fulltext = common.read_fulltext(rec['primary_path'])
            if fulltext is None:
                print(f'[{i}/{total}] 警告：找不到 MD 文件，跳过: {pid}')
                continue
            fulltext = common.truncate_fulltext(fulltext, max_chars)

            user_msg = (
                f'## 政策/法规文件信息\n**policy_id**: {pid}\n**标题**: {rec.get("title","")}\n\n'
                f'## 主 AI 的表2编码结果（待复核）\n{render_primary_coding(prow)}\n\n'
                f'## 文件全文\n{fulltext}'
            )

            try:
                raw = llm.secondary_review(system_prompt, user_msg)
            except Exception as e:
                print(f'[{i}/{total}] 错误: {pid} -> {type(e).__name__}: {e}')
                continue

            parsed = common.parse_xml_fields(raw, REVIEW_FIELDS)
            parsed['policy_id']     = pid
            parsed['title_short']   = prow.get('title_short', '')
            parsed['secondary_ai_model'] = llm.secondary_model
            parsed['run_timestamp'] = datetime.datetime.now().isoformat(timespec='seconds')
            parsed['secondary_raw_response'] = (raw or '')[:2000]
            writer.write(parsed)
            print(f'[{i}/{total}] 复核完成: {pid} | 整体可靠性: '
                  f'{parsed.get("overall_reliability", "?")[:20]}')

    llm.print_usage()
    print(f'\n✓ 表2 辅助AI复核完成 → {OUTPUT_CSV}')


if __name__ == '__main__':
    main()

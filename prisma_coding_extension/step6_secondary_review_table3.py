# -*- coding: utf-8 -*-
"""
step6_secondary_review_table3.py — 表3 辅助 AI 批判性复核（按文献汇总复核）

辅助 AI（gpt）读取「论文全文 + 主 AI 抽取的全部 risk_item」，对该篇的整批风险项
做审稿式批判复核（捏造/遗漏/分类错误/过度判断/引用不实），每篇输出一行，写入：
    PRISMA_output/v2_secondary/table3_secondary_review.csv

前置：需先运行 step3_code_table3.py。

运行：
    python step6_secondary_review_table3.py
    python step6_secondary_review_table3.py --limit 3
    python step6_secondary_review_table3.py --ids DOI_xxxx,DOI_yyyy   # 只处理指定文献
"""
import os
import argparse
import datetime
import collections

import common
from llm_client import LLMClient
from step3_code_table3 import FIELDS_T3, OUTPUT_CSV as T3_PRIMARY_CSV

PROMPT_FILE = os.path.join(common.PROMPTS_DIR, 'table3_secondary_review_prompt.md')
OUTPUT_CSV  = os.path.join(common.V2_DIR, 'table3_secondary_review.csv')

REVIEW_FIELDS = [
    'risk_item_count_expected', 'found_fabricated_items', 'found_omission',
    'found_classification_error', 'controlled_vocab_violation', 'found_overreach',
    'quote_issue', 'items_need_human_review', 'revision_suggestion', 'overall_reliability',
]

META_COLS = ['article_id', 'title_short', 'secondary_ai_model', 'run_timestamp',
             'primary_item_count', 'secondary_raw_response']
ALL_COLS  = META_COLS + REVIEW_FIELDS


def render_risk_items(rows):
    """把某篇的全部 risk_item 行重新渲染成 XML 列表，供辅助 AI 核对。"""
    blocks = []
    for r in rows:
        lines = [f'<!-- {r.get("indicator_row_id","")} -->', '<risk_item>']
        for f in FIELDS_T3:
            lines.append(f'<{f}>{r.get(f, "")}</{f}>')
        lines.append('</risk_item>')
        blocks.append('\n'.join(lines))
    return '\n\n'.join(blocks)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--ids', type=str, default='', help='只处理指定 article_id（逗号分隔），优先于 --limit')
    args = ap.parse_args()

    common.ensure_dirs()
    if not os.path.exists(PROMPT_FILE):
        raise FileNotFoundError(f'Prompt 文件不存在：{PROMPT_FILE}')
    if not os.path.exists(T3_PRIMARY_CSV):
        raise FileNotFoundError(f'主AI表3结果不存在，请先运行 step3：{T3_PRIMARY_CSV}')
    system_prompt = open(PROMPT_FILE, encoding='utf-8').read()

    cfg = common.load_coding_config()
    max_chars = cfg.get('max_input_chars', 240000)
    llm = LLMClient(cfg)

    # 按 article_id 归并主 AI 的风险项行（保持顺序）
    primary_rows = common.read_csv_rows(T3_PRIMARY_CSV)
    grouped = collections.OrderedDict()
    for r in primary_rows:
        grouped.setdefault(r['article_id'], []).append(r)

    aids = list(grouped.keys())
    ids_filter = common.parse_ids_arg(args.ids)
    if ids_filter:
        aids = [a for a in aids if a in ids_filter]
    elif args.limit:
        aids = aids[:args.limit]

    index = common.load_index()
    rec_by_id = {r['article_id']: r for r in index['articles']}

    done_ids = common.load_done_ids(OUTPUT_CSV)
    total = len(aids)
    print(f'表3 辅助AI复核 | 模型={llm.secondary_model}')
    print(f'待复核 {total} 篇，已完成 {len(done_ids)} 篇\n')

    with common.CsvAppendWriter(OUTPUT_CSV, ALL_COLS) as writer:
        for i, aid in enumerate(aids, 1):
            if aid in done_ids:
                print(f'[{i}/{total}] 跳过（已复核）: {aid}')
                continue
            rows = grouped[aid]
            rec = rec_by_id.get(aid)
            if rec is None:
                print(f'[{i}/{total}] 警告：索引缺 {aid}，跳过')
                continue
            fulltext = common.read_fulltext(rec['primary_path'])
            if fulltext is None:
                print(f'[{i}/{total}] 警告：找不到 MD 文件，跳过: {aid}')
                continue
            fulltext = common.truncate_fulltext(fulltext, max_chars)

            user_msg = (
                f'## 文献信息\n**article_id**: {aid}\n**标题**: {rec.get("title","")}\n\n'
                f'## 主 AI 抽取的全部风险项（共 {len(rows)} 个，待复核）\n'
                f'{render_risk_items(rows)}\n\n'
                f'## 论文全文\n{fulltext}'
            )

            try:
                raw = llm.secondary_review(system_prompt, user_msg)
            except Exception as e:
                print(f'[{i}/{total}] 错误: {aid} -> {type(e).__name__}: {e}')
                continue

            parsed = common.parse_xml_fields(raw, REVIEW_FIELDS)
            parsed['article_id']         = aid
            parsed['title_short']        = rows[0].get('title_short', '')
            parsed['secondary_ai_model'] = llm.secondary_model
            parsed['run_timestamp']      = datetime.datetime.now().isoformat(timespec='seconds')
            parsed['primary_item_count'] = len(rows)
            parsed['secondary_raw_response'] = (raw or '')[:2000]
            writer.write(parsed)
            print(f'[{i}/{total}] 复核完成: {aid} | 主AI抽取 {len(rows)} 项 | '
                  f'可靠性: {parsed.get("overall_reliability", "?")[:20]}')

    llm.print_usage()
    print(f'\n✓ 表3 辅助AI复核完成 → {OUTPUT_CSV}')


if __name__ == '__main__':
    main()

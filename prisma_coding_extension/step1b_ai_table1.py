# -*- coding: utf-8 -*-
"""
step1b_ai_table1.py — 表1 的 AI 提取字段（主 AI）

对每篇文献用主 AI（claude）从摘要+全文头部提取表1 的 4 个 AI 字段：
研究对象/应用场景/国家/核心贡献一句话。
输出：PRISMA_output/v1_primary/table1_ai_fields.csv

【2026-07-10 模板修订】原 7 个 AI 字段中的 doc_type（文献类型）/rq_support（支持RQ）/
evidence_quality（证据可用性等级）已从表1 移除（rq_support、evidence_quality 由表2
统一承担，doc_type 整体从模板移除），表1 AI 字段收窄为 4 个。

前置：建议先运行 step1_fill_table1.py（基础字段）。二者在 step4 合并写回同一 sheet。

运行：
    python step1b_ai_table1.py
    python step1b_ai_table1.py --limit 3
    python step1b_ai_table1.py --ids DOI_xxxx,DOI_yyyy   # 只处理指定文献
"""
import os
import argparse
import datetime

import common
from llm_client import LLMClient

PROMPT_FILE = os.path.join(common.PROMPTS_DIR, 'table1_ai_prompt.md')
OUTPUT_CSV  = os.path.join(common.V1_DIR, 'table1_ai_fields.csv')

# 表1 AI 字段（XML 标签，对齐 prompts/table1_ai_prompt.md，2026-07-10 修订版）
FIELDS_T1AI = [
    'research_subject', 'application_scenario', 'country_region', 'core_contribution',
]

META_COLS = ['article_id', 'title_short', 'ai_model', 'run_timestamp', 'ai_raw_response']
ALL_COLS  = META_COLS + FIELDS_T1AI

# 表1 AI 字段主要基于摘要，附全文头部辅助（控制成本）
ABSTRACT_HEAD_CHARS = 15000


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
    llm = LLMClient(cfg)

    index = common.load_index()
    meta  = common.load_articles_meta()
    articles = index['articles']
    ids_filter = common.parse_ids_arg(args.ids)
    if ids_filter:
        articles = [a for a in articles if a['article_id'] in ids_filter]
    elif args.limit:
        articles = articles[:args.limit]

    done_ids = common.load_done_ids(OUTPUT_CSV)
    total = len(articles)
    print(f'表1 AI字段提取 | 模型={llm.primary_model}')
    print(f'共 {total} 篇，已完成 {len(done_ids)} 篇\n')

    with common.CsvAppendWriter(OUTPUT_CSV, ALL_COLS) as writer:
        for i, rec in enumerate(articles, 1):
            aid = rec['article_id']
            if aid in done_ids:
                print(f'[{i}/{total}] 跳过（已完成）: {aid}')
                continue

            a = meta.get(aid, {})
            abstract = str(a.get('abstract', '') or '')
            fulltext = common.read_fulltext(rec['primary_path']) or ''
            head = fulltext[:ABSTRACT_HEAD_CHARS]

            user_msg = (
                f'## 文献信息\n'
                f'**标题**: {rec.get("title","")}\n'
                f'**年份**: {rec.get("year","")}\n'
                f'**期刊/来源**: {rec.get("journal","")}\n\n'
                f'## 摘要\n{abstract or "（无摘要）"}\n\n'
                f'## 全文头部（辅助判断）\n{head}'
            )

            try:
                raw = llm.primary_code(system_prompt, user_msg)
            except Exception as e:
                print(f'[{i}/{total}] 错误: {aid} -> {type(e).__name__}: {e}')
                continue

            parsed = common.parse_xml_fields(raw, FIELDS_T1AI)
            parsed['article_id']      = aid
            parsed['title_short']     = common.title_short(rec.get('title', ''))
            parsed['ai_model']        = llm.primary_model
            parsed['run_timestamp']   = datetime.datetime.now().isoformat(timespec='seconds')
            parsed['ai_raw_response'] = (raw or '')[:1500]
            writer.write(parsed)
            print(f'[{i}/{total}] 完成: {aid} | 研究对象: {parsed.get("research_subject","?")[:14]} | '
                  f'场景: {parsed.get("application_scenario","?")[:12]}')

    llm.print_usage()
    print(f'\n✓ 表1 AI字段提取完成 → {OUTPUT_CSV}')


if __name__ == '__main__':
    main()

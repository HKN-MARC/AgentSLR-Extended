# -*- coding: utf-8 -*-
"""
step1c_secondary_review_table1.py — 表1 辅助 AI 批判性复核

辅助 AI（gpt）读取「论文全文 + 主 AI 的表1 AI 字段提取结果」，
对主 AI 使用摘要+全文头部提取的 4 个 AI 字段进行全文级批判性复核，
重点检查：研究对象/应用场景准确性、核心贡献真实性、受控词表合规性。

【2026-07-10 模板修订】随表1 AI 字段收窄（doc_type/rq_support/evidence_quality 已移除），
复核字段同步移除 doc_type_correct / rq_mapping_issue / evidence_quality_justified。

输出：
    PRISMA_output/v2_secondary/table1_secondary_review.csv

前置：需先运行 step1b_ai_table1.py 生成 v1_primary/table1_ai_fields.csv。

运行：
    python step1c_secondary_review_table1.py
    python step1c_secondary_review_table1.py --limit 3
    python step1c_secondary_review_table1.py --ids DOI_xxxx,DOI_yyyy   # 只处理指定文献
"""
import os
import argparse
import datetime

import common
from llm_client import LLMClient
from step1b_ai_table1 import FIELDS_T1AI, OUTPUT_CSV as T1AI_PRIMARY_CSV

PROMPT_FILE = os.path.join(common.PROMPTS_DIR, 'table1_secondary_review_prompt.md')
OUTPUT_CSV  = os.path.join(common.V2_DIR, 'table1_secondary_review.csv')

REVIEW_FIELDS = [
    'controlled_vocab_violation',
    'subject_scenario_accurate',
    'contribution_hallucination',
    'fields_need_human_review',
    'revision_suggestion',
    'overall_reliability',
]

META_COLS = ['article_id', 'title_short', 'secondary_ai_model', 'run_timestamp',
             'secondary_raw_response']
ALL_COLS  = META_COLS + REVIEW_FIELDS


def render_primary_t1(prow):
    """把主 AI 的表1 AI 字段重新渲染成 XML，供辅助 AI 逐字段核对。"""
    lines = []
    for f in FIELDS_T1AI:
        val = prow.get(f, '')
        lines.append(f'<{f}>{val}</{f}>')
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(
        description='表1 辅助AI批判性复核：检查主AI的表1 AI字段提取质量'
    )
    ap.add_argument('--limit', type=int, default=0,
                    help='只处理前 N 篇，用于测试（默认 0=全部）')
    ap.add_argument('--ids', type=str, default='', help='只处理指定 article_id（逗号分隔），优先于 --limit')
    args = ap.parse_args()

    common.ensure_dirs()

    if not os.path.exists(PROMPT_FILE):
        raise FileNotFoundError(f'Prompt 文件不存在：{PROMPT_FILE}')
    if not os.path.exists(T1AI_PRIMARY_CSV):
        raise FileNotFoundError(
            f'主AI表1 AI字段结果不存在，请先运行 step1b：{T1AI_PRIMARY_CSV}'
        )

    system_prompt = open(PROMPT_FILE, encoding='utf-8').read()
    cfg      = common.load_coding_config()
    max_chars = cfg.get('max_input_chars', 240000)
    llm      = LLMClient(cfg)

    # 加载主 AI 表1 AI 字段提取结果
    primary_rows = common.read_csv_rows(T1AI_PRIMARY_CSV)
    ids_filter = common.parse_ids_arg(args.ids)
    if ids_filter:
        primary_rows = [r for r in primary_rows if r['article_id'] in ids_filter]
    elif args.limit:
        primary_rows = primary_rows[:args.limit]

    # 建立 article_id → 索引 rec 的映射（获取全文路径）
    index      = common.load_index()
    rec_by_id  = {r['article_id']: r for r in index['articles']}

    done_ids = common.load_done_ids(OUTPUT_CSV)
    total    = len(primary_rows)
    print(f'表1 辅助AI复核 | 模型={llm.secondary_model}')
    print(f'待复核 {total} 篇，已完成 {len(done_ids)} 篇\n')

    with common.CsvAppendWriter(OUTPUT_CSV, ALL_COLS) as writer:
        for i, prow in enumerate(primary_rows, 1):
            aid = prow['article_id']
            if aid in done_ids:
                print(f'[{i}/{total}] 跳过（已复核）: {aid}')
                continue

            rec = rec_by_id.get(aid)
            if rec is None:
                print(f'[{i}/{total}] 警告：索引缺 {aid}，跳过')
                continue

            # 辅助AI复核使用完整全文（主AI提取时只用了摘要+头部，此处补全）
            fulltext = common.read_fulltext(rec['primary_path'])
            if fulltext is None:
                print(f'[{i}/{total}] 警告：找不到 MD 文件，跳过: {aid}')
                continue
            fulltext = common.truncate_fulltext(fulltext, max_chars)

            user_msg = (
                f'## 文献信息\n'
                f'**article_id**: {aid}\n'
                f'**标题**: {rec.get("title", "")}\n'
                f'**年份**: {rec.get("year", "")}\n'
                f'**期刊/来源**: {rec.get("journal", "")}\n\n'
                f'## 主 AI 的表1 AI 字段提取结果（待复核）\n'
                f'注意：主AI提取时仅使用了摘要和全文头部 ~15000 字，'
                f'你现在可以看到完整全文进行核对。\n\n'
                f'{render_primary_t1(prow)}\n\n'
                f'## 论文完整全文\n{fulltext}'
            )

            try:
                raw = llm.secondary_review(system_prompt, user_msg)
            except Exception as e:
                print(f'[{i}/{total}] 错误: {aid} -> {type(e).__name__}: {e}')
                continue

            parsed = common.parse_xml_fields(raw, REVIEW_FIELDS)
            parsed['article_id']              = aid
            parsed['title_short']             = prow.get('title_short', '')
            parsed['secondary_ai_model']      = llm.secondary_model
            parsed['run_timestamp']           = datetime.datetime.now().isoformat(timespec='seconds')
            parsed['secondary_raw_response']  = (raw or '')[:2000]
            writer.write(parsed)

            reliability = parsed.get('overall_reliability', '?')[:8]
            accurate    = parsed.get('subject_scenario_accurate', '?')[:12]
            print(f'[{i}/{total}] 复核完成: {aid} | 可靠性: {reliability} | 研究对象/场景: {accurate}')

    llm.print_usage()
    print(f'\n✓ 表1 辅助AI复核完成 → {OUTPUT_CSV}')


if __name__ == '__main__':
    main()

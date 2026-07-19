# -*- coding: utf-8 -*-
"""
step1b_ai_table1.py — 表1 的 AI 提取字段（主 AI）

对每份政策/法规用主 AI（claude）从标题+全文头部提取表1 的 9 个 AI 字段：
发布机构/发文字号/发布日期/施行日期/国家地区/规制对象/应用场景/政策文件类型/
核心贡献一句话。
输出：PRISMA_output_policy/v1_primary/table1_ai_fields.csv

【2026-07-10 模板修订】原 11 个 AI 字段中的 rq_support（支持RQ）/evidence_quality（证据
可用性等级）已从表1 移除（改由表2 统一承担，与文献流水线一致）；doc_type（政策文件类型/
效力位阶）是政策专属字段（无文献侧等价物，非文献流水线里被整体移除的"文献类型"），继续保留。

前置：建议先运行 step1_fill_table1.py（基础字段）。二者在 step4 合并写回同一 sheet。

运行：
    python step1b_ai_table1.py
    python step1b_ai_table1.py --limit 3
    python step1b_ai_table1.py --ids P001,P002   # 只处理指定政策文件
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
    'issuing_authority', 'document_number', 'promulgation_date', 'effective_date',
    'country_region', 'research_subject', 'application_scenario', 'doc_type',
    'core_contribution',
]

META_COLS = ['policy_id', 'title_short', 'ai_model', 'run_timestamp', 'ai_raw_response']
ALL_COLS  = META_COLS + FIELDS_T1AI

# 表1 AI 字段主要基于标题+全文头部（控制成本），政策文件的关键元信息通常在开头/落款
HEAD_CHARS = 15000


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--ids', type=str, default='', help='只处理指定 policy_id（逗号分隔），优先于 --limit')
    args = ap.parse_args()

    common.ensure_dirs()
    if not os.path.exists(PROMPT_FILE):
        raise FileNotFoundError(f'Prompt 文件不存在：{PROMPT_FILE}')
    system_prompt = open(PROMPT_FILE, encoding='utf-8').read()

    cfg = common.load_coding_config()
    llm = LLMClient(cfg)

    index = common.load_index()
    policies = index['policies']
    ids_filter = common.parse_ids_arg(args.ids)
    if ids_filter:
        policies = [p for p in policies if p['policy_id'] in ids_filter]
    elif args.limit:
        policies = policies[:args.limit]

    done_ids = common.load_done_ids(OUTPUT_CSV)
    total = len(policies)
    print(f'表1 AI字段提取 | 模型={llm.primary_model}')
    print(f'共 {total} 份，已完成 {len(done_ids)} 份\n')

    with common.CsvAppendWriter(OUTPUT_CSV, ALL_COLS) as writer:
        for i, rec in enumerate(policies, 1):
            pid = rec['policy_id']
            if pid in done_ids:
                print(f'[{i}/{total}] 跳过（已完成）: {pid}')
                continue

            fulltext = common.read_fulltext(rec['primary_path']) or ''
            head = fulltext[:HEAD_CHARS]

            user_msg = (
                f'## 政策/法规文件信息\n'
                f'**标题**: {rec.get("title","")}\n'
                f'**来源渠道**: {rec.get("source_org","") or "未报告"}\n'
                f'**检索路径**: {rec.get("path_query","") or "未报告"}\n\n'
                f'## 全文头部（含标题、开篇声明、通常也含落款/发文字号）\n{head}'
            )

            try:
                raw = llm.primary_code(system_prompt, user_msg)
            except Exception as e:
                print(f'[{i}/{total}] 错误: {pid} -> {type(e).__name__}: {e}')
                continue

            parsed = common.parse_xml_fields(raw, FIELDS_T1AI)
            parsed['policy_id']       = pid
            parsed['title_short']     = common.title_short(rec.get('title', ''))
            parsed['ai_model']        = llm.primary_model
            parsed['run_timestamp']   = datetime.datetime.now().isoformat(timespec='seconds')
            parsed['ai_raw_response'] = (raw or '')[:1500]
            writer.write(parsed)
            print(f'[{i}/{total}] 完成: {pid} | 类型: {parsed.get("doc_type","?")[:12]} | '
                  f'发布机构: {parsed.get("issuing_authority","?")[:15]}')

    llm.print_usage()
    print(f'\n✓ 表1 AI字段提取完成 → {OUTPUT_CSV}')


if __name__ == '__main__':
    main()

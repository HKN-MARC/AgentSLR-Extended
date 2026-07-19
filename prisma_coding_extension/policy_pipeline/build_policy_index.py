# -*- coding: utf-8 -*-
"""
build_policy_index.py — 生成 policy_markdown_index.json / .md

将 120 篇政策/法规 Markdown 文件（policy_stage3_120_markdown\markdown\Pxxx_标题.md）
与检索记录表（政策文献检索记录表_120篇.xlsx 的「Stage3纳入清单_120」sheet）按
文件名前缀数字 = 清单「序号」列一一对应，产出统一索引，供后续 step 脚本使用。

文件名约定：`P{三位数字}_{标题}.md`，标题部分允许包含下划线（只按第一个下划线切分）。

不需要 API，无费用。可重复运行（幂等，直接覆盖旧索引）。

运行：python build_policy_index.py
"""
import os
import re
import json

import openpyxl

import common

SHEET_NAME = 'Stage3纳入清单_120'


def load_search_log():
    """按「序号」列建立 dict：seq(int) -> 检索记录信息。"""
    wb = openpyxl.load_workbook(common.SEARCH_LOG_XLS, read_only=True, data_only=True)
    ws = wb[SHEET_NAME]
    rows = list(ws.iter_rows(values_only=True))
    header = [str(h).strip() if h else '' for h in rows[0]]
    idx = {h: i for i, h in enumerate(header)}
    out = {}
    for row in rows[1:]:
        seq = row[idx.get('序号', 0)]
        if seq is None:
            continue
        try:
            seq = int(seq)
        except (ValueError, TypeError):
            continue
        out[seq] = {
            'path_ab':               str(row[idx.get('路径', 1)] or ''),
            'source_org':            str(row[idx.get('来源', 3)] or ''),
            'path_query':            str(row[idx.get('Path/Query', 4)] or ''),
            'screening_title':       str(row[idx.get('纳入文件标题/标识', 5)] or ''),
            'verification_result':   str(row[idx.get('核查结论', 6)] or ''),
            'search_log_note':       str(row[idx.get('备注', 7)] or ''),
        }
    wb.close()
    return out


def scan_markdown_files():
    """扫描 policy_stage3_120_markdown\markdown 下的 Pxxx_*.md 文件。"""
    files = [f for f in os.listdir(common.POLICY_MD_DIR) if f.lower().endswith('.md')]
    records = []
    for f in files:
        stem = f[:-3]
        m = re.match(r'^(P(\d+))_(.+)$', stem)
        if not m:
            print(f'  警告：文件名不符合 Pxxx_标题.md 约定，跳过: {f}')
            continue
        policy_id = m.group(1)
        seq = int(m.group(2))
        title = m.group(3)
        path = os.path.join(common.POLICY_MD_DIR, f)
        records.append({
            'policy_id': policy_id,
            'seq': seq,
            'title': title,
            'primary_md': f,
            'primary_path': path,
            'size_bytes': os.path.getsize(path),
        })
    records.sort(key=lambda r: r['seq'])
    return records


def main():
    search_log = load_search_log()
    records = scan_markdown_files()

    missing_log = []
    index = []
    for rec in records:
        log = search_log.get(rec['seq'])
        if log is None:
            missing_log.append(rec['policy_id'])
            log = {}
        merged = dict(rec)
        merged.update(log)
        index.append(merged)

    print(f'扫描到 {len(records)} 个政策 Markdown 文件')
    print(f'检索记录表匹配缺失: {len(missing_log)} 个 {missing_log if missing_log else ""}')

    out_json = common.INDEX_JSON
    with open(out_json, 'w', encoding='utf-8') as f:
        json.dump({'total': len(index), 'policies': index}, f, ensure_ascii=False, indent=2)
    print(f'JSON 索引写入完成: {out_json}')

    out_md = os.path.join(common.THIS_DIR, 'policy_markdown_index.md')
    lines = [
        '# 120 篇政策/法规 Markdown 索引',
        '',
        f'**总数：** {len(index)}  ',
        f'**Markdown 文件夹：** `policy_stage3_120_markdown\\markdown\\`  ',
        f'**检索记录来源：** 政策文献检索记录表_120篇.xlsx（{SHEET_NAME}）  ',
        '',
        '| # | policy_id | 标题（前50字） | 路径 | 来源渠道 | primary_md |',
        '|---|-----------|---------------|------|---------|-----------|',
    ]
    for rec in index:
        title_short = rec['title'][:50].replace('|', '/')
        lines.append(
            f"| {rec['seq']} | `{rec['policy_id']}` | {title_short} | "
            f"{rec.get('path_ab','')} | {rec.get('source_org','')} | `{rec['primary_md']}` |"
        )
    with open(out_md, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    print(f'Markdown 索引写入完成: {out_md}')


if __name__ == '__main__':
    main()

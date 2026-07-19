# -*- coding: utf-8 -*-
"""
_dump_batch.py — 将指定编号区间的文献在各表中的字段导出为可读文本，
供人工（或代为核验的AI）逐篇核对使用（一次性辅助脚本，非流水线正式组成部分）。

用法：python _dump_batch.py <起始篇号> <结束篇号（含）>
输出：new_work/技术细节/_review_dumps/batch_<start>_<end>.txt
"""
import os
import sys
import json
import openpyxl

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

SRC_XLSX = r'<path-to-your-PRISMA-draft-workbook>.xlsx'
OUT_DIR = os.path.join(common.THIS_DIR, '_review_dumps')

SHEETS = ['01_文献基本信息_RQ映射', '02_核心编码表', '03_风险维度指标拆解',
          '05_辅助AI复核意见_表2', '06_辅助AI复核意见_表3', '07_辅助AI复核意见_表1']


def sheet_rows_by_article(ws, header_row=4):
    header = [c.value for c in next(ws.iter_rows(min_row=header_row, max_row=header_row))]
    by_article = {}
    for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
        aid = row[0]
        if aid is None:
            continue
        by_article.setdefault(aid, []).append(dict(zip(header, row)))
    return by_article


def main():
    start_n = int(sys.argv[1])
    end_n = int(sys.argv[2])
    os.makedirs(OUT_DIR, exist_ok=True)

    idx = common.load_index()
    arts = idx['articles']
    target = arts[start_n - 1:end_n]

    wb = openpyxl.load_workbook(SRC_XLSX, read_only=True)
    data = {name: sheet_rows_by_article(wb[name]) for name in SHEETS}

    out_path = os.path.join(OUT_DIR, f'batch_{start_n}_{end_n}.txt')
    with open(out_path, 'w', encoding='utf-8') as f:
        for offset, art in enumerate(target):
            n = start_n + offset
            aid = art['article_id']
            f.write('=' * 100 + '\n')
            f.write(f'【第{n}篇】 article_id={aid}\n')
            f.write(f'标题: {art["title"]}\n')
            f.write(f'年份/第一作者: {art.get("year")}/{art.get("first_author")}\n')
            f.write(f'原文markdown路径: {art.get("primary_path")}\n')
            if art.get('has_duplicates'):
                f.write(f'注意-存在重复文件: {art.get("all_md_files")}\n')
            f.write('\n')

            for sheet_name in SHEETS:
                rows = data[sheet_name].get(aid, [])
                if not rows:
                    f.write(f'--- {sheet_name}: 无数据 ---\n')
                    continue
                f.write(f'--- {sheet_name} ({len(rows)}行) ---\n')
                for ri, row in enumerate(rows):
                    if len(rows) > 1:
                        f.write(f'  [行{ri+1}]\n')
                    for k, v in row.items():
                        if k in ('文献ID', '标题简写'):
                            continue
                        if v is None or v == '':
                            continue
                        f.write(f'  {k}: {v}\n')
                f.write('\n')
            f.write('\n')

    print(f'✓ 已导出 {len(target)} 篇（第{start_n}-{end_n}篇）→ {out_path}')


if __name__ == '__main__':
    main()

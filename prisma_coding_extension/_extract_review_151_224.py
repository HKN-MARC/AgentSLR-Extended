# -*- coding: utf-8 -*-
"""
_extract_review_151_224.py — 从文献最终 Excel 中筛选出第151-224篇文献的全部条目，
用于人工复核（一次性运行脚本，非流水线正式组成部分）。

文献编号规则：按 articles_markdown_index.json 中 articles 列表的顺序（与 Excel
01_文献基本信息_RQ映射 表的行顺序一致），第1篇 = 索引0，第151篇 = 索引150，
第224篇 = 索引223（含）。

用法：python _extract_review_151_224.py
"""
import os
import sys
import openpyxl

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

SRC_XLSX = r'<path-to-your-PRISMA-draft-workbook>.xlsx'
DST_XLSX = os.path.join(common.OUTPUT_DIR, 'PRISMA_编码表_人工复核_第151-224篇_v3.xlsx')

START_N = 151
END_N = 224  # 含

DATA_SHEETS = [
    '01_文献基本信息_RQ映射',
    '02_核心编码表',
    '03_风险维度指标拆解',
    '05_辅助AI复核意见_表2',
    '06_辅助AI复核意见_表3',
    '07_辅助AI复核意见_表1',
]


def main():
    idx = common.load_index()
    arts = idx['articles']
    target = arts[START_N - 1:END_N]
    target_ids = {a['article_id'] for a in target}
    print(f'目标文献数：{len(target)}（第{START_N}-{END_N}篇）')

    wb = openpyxl.load_workbook(SRC_XLSX)

    for sheet_name in DATA_SHEETS:
        ws = wb[sheet_name]
        header_row = 4
        rows_to_delete = []
        for r in range(header_row + 1, ws.max_row + 1):
            article_id = ws.cell(row=r, column=1).value
            if article_id not in target_ids:
                rows_to_delete.append(r)
        for r in reversed(rows_to_delete):
            ws.delete_rows(r, 1)
        remaining = ws.max_row - header_row
        print(f'{sheet_name}: 保留 {remaining} 行（删除 {len(rows_to_delete)} 行）')

    wb.save(DST_XLSX)
    print(f'\n✓ 已生成 → {DST_XLSX}')


if __name__ == '__main__':
    main()

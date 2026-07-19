# -*- coding: utf-8 -*-
"""
_apply_review_edits.py — 将人工复核编写的编辑记录（JSON）应用到
PRISMA_编码表_人工复核_第151-224篇_v3.xlsx：原地修正单元格内容并标红，
同时写入"修改记录"工作表留痕（一次性辅助脚本，非流水线正式组成部分）。

用法：python _apply_review_edits.py _review_dumps/edits_151_165.json
"""
import sys
import os
import json
import datetime
import openpyxl
from openpyxl.styles import PatternFill

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

SRC_XLSX = os.path.join(common.OUTPUT_DIR, 'PRISMA_编码表_人工复核_第151-224篇_v3.xlsx')
XLSX = os.path.join(common.OUTPUT_DIR, 'PRISMA_编码表_人工复核_第151-224篇_工作版.xlsx')
RED_FILL = PatternFill(start_color='FFFF0000', end_color='FFFF0000', fill_type='solid')

LOG_SHEET = '修改记录'
LOG_HEADER = ['篇号', '文献ID', '工作表', '风险行ID(若适用)', '字段', '处理类型', '原内容', '新内容', '修改理由', '修改时间']


def find_header(ws, header_row=4):
    return [c.value for c in next(ws.iter_rows(min_row=header_row, max_row=header_row))]


def col_index(header, field_name):
    return header.index(field_name) + 1


def find_rows_for_article(ws, article_id, header_row=4):
    rows = []
    for r in range(header_row + 1, ws.max_row + 1):
        if ws.cell(row=r, column=1).value == article_id:
            rows.append(r)
    return rows


def ensure_log_sheet(wb):
    if LOG_SHEET in wb.sheetnames:
        return wb[LOG_SHEET]
    ws = wb.create_sheet(LOG_SHEET)
    ws.append(LOG_HEADER)
    return ws


def main():
    edits_path = sys.argv[1]
    with open(edits_path, encoding='utf-8') as f:
        edits = json.load(f)

    load_path = XLSX if os.path.exists(XLSX) else SRC_XLSX
    wb = openpyxl.load_workbook(load_path)
    log_ws = ensure_log_sheet(wb)

    applied = 0
    for e in edits:
        sheet_name = e['sheet']
        ws = wb[sheet_name]
        header = find_header(ws)
        field = e['field']
        cidx = col_index(header, field)

        rows = find_rows_for_article(ws, e['article_id'])
        target_row_id = e.get('apply_to_row')
        if target_row_id and sheet_name == '03_风险维度指标拆解':
            id_col = col_index(header, '指标行ID')
            rows = [r for r in rows if ws.cell(row=r, column=id_col).value == target_row_id]

        if not rows:
            print(f'!!! 未找到行：{e["article_id"]} / {sheet_name} / {target_row_id}')
            continue

        for r in rows:
            cell = ws.cell(row=r, column=cidx)
            old_val = cell.value
            new_val = e.get('new', old_val)
            cell.value = new_val
            cell.fill = RED_FILL
            applied += 1

            log_ws.append([
                e.get('n'), e['article_id'], sheet_name, target_row_id or '', field,
                e.get('action', ''), e.get('old', old_val), new_val, e.get('reason', ''),
                datetime.datetime.now().isoformat(timespec='seconds'),
            ])

    wb.save(XLSX)
    print(f'✓ 已应用 {applied} 处修改，日志已写入"{LOG_SHEET}"工作表 → {XLSX}')


if __name__ == '__main__':
    main()

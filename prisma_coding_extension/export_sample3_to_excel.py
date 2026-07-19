# -*- coding: utf-8 -*-
"""
export_sample3_to_excel.py — 把 run_sample3_experiment.py 的 JSON 结果按正式格式
导出为 Excel 预览版（复制 PRISMA 模板，只写入抽样的 3 篇，不触碰正式 v1_primary/ 目录）。

运行：python export_sample3_to_excel.py
"""
import os
import glob
import json
import stat
import shutil
import datetime

import openpyxl

import common
from step4_export_to_excel import (
    TEMPLATE_XLS, T1_BASE_MAP, T2_FIELD_MAP, T3_FIELD_MAP,
    get_header_map, _set, HEADER_ROW, DATA_START,
)

SAMPLE_DIR = os.path.join(common.OUTPUT_DIR, 'sample3_test')
DEST_XLS = os.path.join(SAMPLE_DIR, 'PRISMA_编码表_抽样3篇验证版.xlsx')


def load_latest_result():
    files = sorted(glob.glob(os.path.join(SAMPLE_DIR, 'sample3_result_*.json')))
    if not files:
        raise FileNotFoundError('未找到 sample3_result_*.json，请先运行 run_sample3_experiment.py')
    with open(files[-1], encoding='utf-8') as f:
        return json.load(f), files[-1]


def main():
    data, src = load_latest_result()
    print(f'读取抽样结果: {src}（共 {len(data)} 篇）')

    meta = common.load_articles_meta()

    if os.path.exists(DEST_XLS):
        os.chmod(DEST_XLS, stat.S_IWRITE)
    shutil.copy2(TEMPLATE_XLS, DEST_XLS)
    os.chmod(DEST_XLS, stat.S_IWRITE)
    wb = openpyxl.load_workbook(DEST_XLS)

    ws1 = wb['01_文献基本信息_RQ映射']
    ws2 = wb['02_核心编码表']
    ws3 = wb['03_风险维度指标拆解']
    h1, h2, h3 = get_header_map(ws1), get_header_map(ws2), get_header_map(ws3)

    ts = datetime.datetime.now().isoformat(timespec='seconds')
    t3_row_offset = 0

    for pos, rec in enumerate(data):
        aid = rec['article_id']
        a = meta.get(aid, {})
        r1 = DATA_START + pos

        # ── 表1 基础字段 ──
        authors = str(a.get('authors', '') or '')
        first_auth = authors.split(';')[0].strip() if authors else ''
        year = str(a.get('year', '') or '')
        _set(ws1, r1, h1.get('文献ID'), aid)
        _set(ws1, r1, h1.get('标题'), a.get('title', rec.get('title', '')))
        _set(ws1, r1, h1.get('作者年份'), (first_auth + ' et al., ' + year) if first_auth else year)
        _set(ws1, r1, h1.get('第一作者'), first_auth)
        _set(ws1, r1, h1.get('发表年份'), year)
        _set(ws1, r1, h1.get('期刊/会议/来源'), a.get('journal', ''))
        _set(ws1, r1, h1.get('数据库来源'), a.get('source', ''))
        _set(ws1, r1, h1.get('DOI/链接'), a.get('doi', '') or a.get('url', ''))

        # ── 表2（一篇一行）──
        r2 = DATA_START + pos
        t2 = dict(rec['table2'])
        t2['title_short'] = common.title_short(rec.get('title', ''))
        t2['ai_model'] = 'anthropic/claude-sonnet-4.6（抽样验证）'
        _set(ws2, r2, h2.get('文献ID'), aid)
        for csv_key, excel_header in T2_FIELD_MAP.items():
            _set(ws2, r2, h2.get(excel_header), t2.get(csv_key, ''))

        # ── 表3（一篇多行）──
        for item in rec['table3_items']:
            r3 = DATA_START + t3_row_offset
            row = dict(item)
            row['title_short'] = common.title_short(rec.get('title', ''))
            row['indicator_row_id'] = f'{aid}_R{t3_row_offset + 1:02d}'
            row['model_priority_hint'] = ''
            _set(ws3, r3, h3.get('文献ID'), aid)
            for csv_key, excel_header in T3_FIELD_MAP.items():
                _set(ws3, r3, h3.get(excel_header), row.get(csv_key, ''))
            t3_row_offset += 1

    # 标注页首说明这是校准试编码样本，非正式全量结果
    for ws in (ws1, ws2, ws3):
        ws.cell(row=2, column=1,
                value=f'【抽样校准试编码 {ts}】仅含随机抽取的 3 篇文献，用于验证新版 prompt 效果，非正式全量结果。')

    wb.save(DEST_XLS)
    print(f'✓ 导出完成 → {DEST_XLS}')


if __name__ == '__main__':
    main()

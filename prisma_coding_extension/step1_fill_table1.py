# -*- coding: utf-8 -*-
"""
step1_fill_table1.py — 表1「文献基本信息与RQ映射」自动填充（基础字段，无需 API）

从 articles_complete.xlsx + 索引提取可自动填入的字段，输出到：
    PRISMA_output/v1_primary/table1_auto.csv

需 AI 提取的字段（研究对象/应用场景/国家/核心贡献）留空，由后续 step1b（AI 提取）
或人工填写。工作流字段（编码Agent/复核人等）留空。

【2026-07-10 模板修订】表1 字段数由 24 降为 18：移除「通讯作者/文献类型/支持RQ/
是否进入模型构建参考池/证据可用性等级/编码状态」6 个字段（其中 支持RQ、证据可用性
等级 已在表2 保留，文献类型 整体从模板移除，其余为人工/工作流字段精简）。

运行：python step1_fill_table1.py
"""
import common

# 表1 全部字段（严格对齐 Excel「01_文献基本信息_RQ映射」表头顺序，2026-07-10 修订版）
T1_FIELDS = [
    '文献ID', '标题', '作者年份', '第一作者',
    '发表年份', '期刊/会议/来源', '研究对象', '应用场景',
    '国家/地区', '数据库来源', 'DOI/链接', '核心贡献一句话',
    '编码Agent', '复合Agent', '复核人', '交叉检验人', '原文证据位置', '备注',
]

OUTPUT_CSV = common.os.path.join(common.V1_DIR, 'table1_auto.csv')


def main():
    common.ensure_dirs()
    index = common.load_index()
    meta  = common.load_articles_meta()

    rows = []
    for rec in index['articles']:
        aid = rec['article_id']
        a   = meta.get(aid, {})

        authors    = str(a.get('authors', '') or '')
        first_auth = authors.split(';')[0].strip() if authors else ''
        year       = str(a.get('year', '') or rec.get('year', '') or '')
        author_year = f'{first_auth} et al., {year}' if first_auth else year

        row = {f: '' for f in T1_FIELDS}
        row['文献ID']         = aid
        row['标题']           = str(a.get('title', '') or rec.get('title', '') or '')
        row['作者年份']        = author_year
        row['第一作者']        = first_auth or str(rec.get('first_author', '') or '')
        row['发表年份']        = year
        row['期刊/会议/来源']  = str(a.get('journal', '') or rec.get('journal', '') or '')
        row['数据库来源']      = str(a.get('source', '') or '')
        row['DOI/链接']       = str(a.get('doi', '') or a.get('url', '') or '')
        rows.append(row)

    # 本步骤无 API 调用、无需断点续跑，每次运行都从元数据全量重建（'w' 覆盖写），
    # 避免用追加写入器（CsvAppendWriter）导致重复运行时行数成倍膨胀
    # （2026-07-11 复查时发现 table1_auto.csv 因重复运行从 254 行变 508 行，已修复并清理）。
    with open(OUTPUT_CSV, 'w', newline='', encoding='utf-8-sig') as f:
        writer = common.csv.DictWriter(f, fieldnames=T1_FIELDS, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    print(f'表1 基础字段写入完成：{OUTPUT_CSV}')
    print(f'  共 {len(rows)} 行，8 个自动字段已填入')
    print(f'  待补字段：研究对象/应用场景/国家/核心贡献一句话（step1b 或人工）')


if __name__ == '__main__':
    main()

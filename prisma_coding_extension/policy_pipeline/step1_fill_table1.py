# -*- coding: utf-8 -*-
"""
step1_fill_table1.py — 表1「政策基本信息与RQ映射」自动填充（基础字段，无需 API）

从政策索引（policy_markdown_index.json，含检索记录表信息）提取可自动填入的字段，
输出到：
    PRISMA_output_policy/v1_primary/table1_auto.csv

需 AI 提取的字段（发布机构/发文字号/发布日期/施行日期/国家地区/规制对象/应用场景/
政策文件类型/核心贡献一句话）留空，由后续 step1b（AI 提取）或人工填写。工作流字段
（编码Agent/复核人等）留空。

运行：python step1_fill_table1.py
"""
import common

# 表1 全部字段（严格对齐 Excel「01_政策基本信息_RQ映射」表头顺序，2026-07-10 修订版）
T1_FIELDS = [
    '政策ID', '标题', '发布机构', '发文字号', '发布日期', '施行日期',
    '来源渠道', '政策文件类型/效力位阶', '规制对象', '应用场景',
    '国家/地区/适用范围', '检索路径/数据库来源', '原文链接/来源', '核心贡献一句话',
    '编码Agent', '复合Agent', '复核人', '交叉检验人', '原文证据位置', '检索记录备注', '备注',
]

OUTPUT_CSV = common.os.path.join(common.V1_DIR, 'table1_auto.csv')


def main():
    common.ensure_dirs()
    index = common.load_index()

    rows = []
    for rec in index['policies']:
        path_ab   = str(rec.get('path_ab', '') or '')
        path_query = str(rec.get('path_query', '') or '')
        source_org = str(rec.get('source_org', '') or '')
        verification = str(rec.get('verification_result', '') or '')
        search_log_note = str(rec.get('search_log_note', '') or '')

        row = {f: '' for f in T1_FIELDS}
        row['政策ID']   = rec['policy_id']
        row['标题']     = str(rec.get('title', '') or '')
        row['来源渠道'] = source_org or path_ab
        row['检索路径/数据库来源'] = ' | '.join([p for p in (path_ab, path_query) if p])
        if verification:
            note = f'Stage3核查结论：{verification}'
            if search_log_note:
                note += f'；检索表备注：{search_log_note}'
            row['检索记录备注'] = note
        rows.append(row)

    # 本步骤无 API 调用、无需断点续跑，每次运行都从索引全量重建（'w' 覆盖写），
    # 避免用追加写入器（CsvAppendWriter）导致重复运行时行数成倍膨胀
    # （2026-07-11 复查时发现 table1_auto.csv 因重复运行从 120 行变 240 行，已修复并清理，
    # 与文献流水线同款问题同步修复）。
    with open(OUTPUT_CSV, 'w', newline='', encoding='utf-8-sig') as f:
        writer = common.csv.DictWriter(f, fieldnames=T1_FIELDS, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    print(f'表1 基础字段写入完成：{OUTPUT_CSV}')
    print(f'  共 {len(rows)} 行')
    print(f'  待补字段：发布机构/发文字号/发布日期/施行日期/国家地区/规制对象/应用场景/'
          f'政策文件类型/核心贡献一句话（step1b 或人工）')


if __name__ == '__main__':
    main()

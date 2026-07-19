# -*- coding: utf-8 -*-
"""
common.py — 文献编码流水线公共工具模块（对镜 policy_pipeline\common.py，供 254 篇文献使用）

【2026-07-13 重建说明】本文件与其它若干核心脚本于 2026-07-13 16:37:32 被外部程序
（疑似安全/杀毒软件误判）批量清空为 0 字节，此为基于 policy_pipeline\common.py（同一
时刻未受影响）及本机现存数据文件（articles_markdown_index.json、table1_auto.csv、
AgentSLR 元数据 CSV）重建的版本，逐一核对字段/路径确保与重建前行为一致。

集中管理：路径配置、文献索引/元数据加载、全文读取与截断、
XML 标签解析、空值口径归一化、断点续跑、CSV 读写。
"""
import os
import re
import csv
import sys
import json

csv.field_size_limit(2 ** 31 - 1)

# ── 路径配置（绝对路径）──────────────────────────────────────────────
THIS_DIR = os.path.dirname(os.path.abspath(__file__))            # ...\技术细节
BASE_DIR = os.path.dirname(THIS_DIR)                              # ...\new_work

INDEX_JSON    = os.path.join(THIS_DIR, 'articles_markdown_index.json')
PROMPTS_DIR   = os.path.join(THIS_DIR, 'prompts')
CODING_CONFIG = os.path.join(THIS_DIR, 'coding_config.json')

# AgentSLR harvest 阶段产出的文献元数据（authors/source/doi/url 等，索引本身已含
# title/year/journal/first_author，此文件补充索引里没有的字段）。
# 默认假设本目录与 agentslr_core/ 是同一仓库下的兄弟目录（见 README 的目录结构说明）；
# 如需指向别处，可设置环境变量 AGENTSLR_DATA_DIR 覆盖。
_agentslr_data_dir = os.environ.get(
    'AGENTSLR_DATA_DIR',
    os.path.join(BASE_DIR, 'agentslr_core', 'data', 'agentslr'),
)
ARTICLES_META_CSV = os.path.join(
    _agentslr_data_dir, 'harvests', 'ai_ethics',
    'articles_with_markdown_fulltext_217_plus_84.csv',
)

TEMPLATE_XLS = os.path.join(BASE_DIR, 'PRISMA_编码表_模板_20260710修订版.xlsx')

OUTPUT_DIR = os.path.join(BASE_DIR, 'PRISMA_output')
V1_DIR     = os.path.join(OUTPUT_DIR, 'v1_primary')     # 主 AI 原始草稿
V2_DIR     = os.path.join(OUTPUT_DIR, 'v2_secondary')   # 辅助 AI 复核意见

# ── 空值口径（严格对齐 Excel「04_编码手册与选项」）───────────────────
MISSING_NOT_REPORTED = '未报告'
MISSING_NA           = '不适用'
MISSING_UNJUDGEABLE  = '无法判断'
AI_NO_OUTPUT         = '（AI未输出）'

EMPTY_VALUES = {
    '', MISSING_NOT_REPORTED, MISSING_NA, MISSING_UNJUDGEABLE, AI_NO_OUTPUT,
    '无',
}


def ensure_dirs():
    for d in (OUTPUT_DIR, V1_DIR, V2_DIR):
        os.makedirs(d, exist_ok=True)


# ── 配置加载 ──────────────────────────────────────────────────────────
def load_coding_config():
    with open(CODING_CONFIG, encoding='utf-8') as f:
        return json.load(f)


# ── 文献索引 ──────────────────────────────────────────────────────────
def load_index():
    """返回索引 dict（含 'articles' 列表），由 articles_markdown_index.json 提供。"""
    with open(INDEX_JSON, encoding='utf-8') as f:
        return json.load(f)


def load_articles_meta():
    """返回 dict：article_id -> {authors, source, doi, url, ...}（AgentSLR 元数据）。"""
    meta = {}
    if not os.path.exists(ARTICLES_META_CSV):
        return meta
    with open(ARTICLES_META_CSV, encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            aid = row.get('article_id')
            if aid:
                meta[aid] = row
    return meta


# ── 全文读取与截断 ────────────────────────────────────────────────────
def read_fulltext(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            return f.read()
    except FileNotFoundError:
        return None


def truncate_fulltext(text, max_chars):
    if text is None:
        return ''
    if len(text) <= max_chars:
        return text
    head = int(max_chars * 0.75)
    tail = max_chars - head
    return text[:head] + '\n\n[...中间内容已截断以适应上下文窗口...]\n\n' + text[-tail:]


# ── XML 解析 ──────────────────────────────────────────────────────────
def parse_xml_fields(response_text, fields, default=AI_NO_OUTPUT):
    result = {}
    text = response_text or ''
    for field in fields:
        pattern = rf'<{re.escape(field)}>(.*?)</{re.escape(field)}>'
        m = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
        result[field] = m.group(1).strip() if m else default
    return result


def parse_repeated_blocks(response_text, block_tag, fields, default=''):
    text = response_text or ''
    blocks = re.findall(rf'<{re.escape(block_tag)}>(.*?)</{re.escape(block_tag)}>',
                        text, re.DOTALL | re.IGNORECASE)
    rows = []
    for blk in blocks:
        rows.append(parse_xml_fields(blk, fields, default=default))
    return rows


def is_empty_value(v):
    return (v is None) or (str(v).strip() in EMPTY_VALUES)


# ── 断点续跑 & CSV I/O ────────────────────────────────────────────────
def load_done_ids(csv_path, id_col='article_id'):
    if not os.path.exists(csv_path):
        return set()
    with open(csv_path, encoding='utf-8-sig') as f:
        return {row[id_col] for row in csv.DictReader(f) if row.get(id_col)}


class CsvAppendWriter:
    """
    追加式 CSV 写入器，支持断点续跑：
      - 若文件已存在则以追加模式打开、不再写表头；
      - 否则新建并写表头。
    每行写入后立即 flush，保证中断时已完成条目不丢失。
    """
    def __init__(self, csv_path, fieldnames):
        self.path = csv_path
        self.fieldnames = fieldnames
        exists = os.path.exists(csv_path)
        self._f = open(csv_path, 'a', newline='', encoding='utf-8-sig')
        self._w = csv.DictWriter(self._f, fieldnames=fieldnames, extrasaction='ignore')
        if not exists:
            self._w.writeheader()
            self._f.flush()

    def write(self, row):
        self._w.writerow(row)
        self._f.flush()

    def close(self):
        self._f.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def read_csv_rows(csv_path):
    """读取 CSV 为 list[dict]；文件不存在返回 []。"""
    if not os.path.exists(csv_path):
        return []
    with open(csv_path, encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


# ── 小工具 ────────────────────────────────────────────────────────────
def title_short(title, n=50):
    return (title or '')[:n]


def parse_ids_arg(ids_arg):
    if not ids_arg:
        return None
    return {x.strip() for x in ids_arg.split(',') if x.strip()}


def build_user_message(rec, fulltext):
    """构造发给 LLM 的用户消息（文献信息头 + 全文）。"""
    return (
        f'## 文献信息\n'
        f'**article_id**: {rec.get("article_id", "")}\n'
        f'**标题**: {rec.get("title", "")}\n'
        f'**年份**: {rec.get("year", "")}\n'
        f'**期刊/来源**: {rec.get("journal", "")}\n\n'
        f'## 全文\n{fulltext}'
    )

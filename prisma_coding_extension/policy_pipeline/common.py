# -*- coding: utf-8 -*-
"""
common.py — 政策/法规编码流水线公共工具模块（对镜 ..\common.py，供 120 篇政策文献使用）

与文献流水线的 common.py 保持同名（都叫 common.py），是为了让 llm_client.py 等
脚本无需修改即可原样复用（脚本内 `import common` 会优先加载脚本自己所在目录下的
这一份，与文献流水线互不干扰）。

集中管理：路径配置、政策索引/检索记录加载、全文读取与截断、
XML 标签解析、空值口径归一化、断点续跑、CSV 读写。
"""
import os
import re
import csv
import json

# ── 路径配置（绝对路径）──────────────────────────────────────────────
THIS_DIR     = os.path.dirname(os.path.abspath(__file__))            # ...\技术细节\policy_pipeline
TECH_DIR     = os.path.dirname(THIS_DIR)                              # ...\技术细节
BASE_DIR     = os.path.dirname(TECH_DIR)                              # ...\new_work

POLICY_MD_DIR   = os.path.join(BASE_DIR, 'policy_stage3_120_markdown', 'markdown')
SEARCH_LOG_XLS  = os.path.join(BASE_DIR, '政策文献检索记录表_120篇.xlsx')
INDEX_JSON      = os.path.join(THIS_DIR, 'policy_markdown_index.json')
PROMPTS_DIR     = os.path.join(THIS_DIR, 'prompts')
CODING_CONFIG   = os.path.join(THIS_DIR, 'coding_config.json')

TEMPLATE_XLS = os.path.join(BASE_DIR, 'policy_stage3_120_markdown',
                             '政策_PRISMA_数据编码表_模板.xlsx')

OUTPUT_DIR   = os.path.join(BASE_DIR, 'PRISMA_output_policy')
V1_DIR       = os.path.join(OUTPUT_DIR, 'v1_primary')     # 主 AI 原始草稿
V2_DIR       = os.path.join(OUTPUT_DIR, 'v2_secondary')   # 辅助 AI 复核意见

# ── 空值口径（与文献流水线严格一致，严格对齐 Excel「04_编码手册与选项」）───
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


# ── 政策索引 ──────────────────────────────────────────────────────────
def load_index():
    """返回索引 dict（含 'policies' 列表），由 build_policy_index.py 生成。"""
    with open(INDEX_JSON, encoding='utf-8') as f:
        return json.load(f)


# ── 全文读取与截断（与文献流水线完全一致）───────────────────────────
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


# ── XML 解析（与文献流水线完全一致）─────────────────────────────────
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


# ── 断点续跑 & CSV I/O（与文献流水线完全一致，id 列改为 policy_id）───
def load_done_ids(csv_path, id_col='policy_id'):
    if not os.path.exists(csv_path):
        return set()
    with open(csv_path, encoding='utf-8-sig') as f:
        return {row[id_col] for row in csv.DictReader(f) if row.get(id_col)}


class CsvAppendWriter:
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
    """构造发给 LLM 的用户消息（政策文件信息头 + 全文）。"""
    return (
        f'## 政策/法规文件信息\n'
        f'**policy_id**: {rec.get("policy_id", "")}\n'
        f'**标题**: {rec.get("title", "")}\n'
        f'**来源渠道**: {rec.get("source_org", "") or "未报告"}\n'
        f'**检索路径**: {rec.get("path_query", "") or "未报告"}\n\n'
        f'## 全文\n{fulltext}'
    )

"""
生成 articles_markdown_index.json 和 articles_markdown_index.md
将 254 篇最终文献的 article_id 映射到其主要 markdown 文件路径。
"""
import os, json, openpyxl
from collections import defaultdict

MD_DIR       = r'<path-to-your-workspace>\new_work'
ARTICLES_XLS = r'<path-to-your-workspace>\articles_complete.xlsx'
OUT_JSON     = r'<path-to-your-workspace>\new_work\prisma_coding_extension\articles_markdown_index.json'
OUT_MD       = r'<path-to-your-workspace>\new_work\prisma_coding_extension\articles_markdown_index.md'

# ── 加载文献列表 ──────────────────────────────────────────────────────
wb = openpyxl.load_workbook(ARTICLES_XLS, read_only=True, data_only=True)
ws = wb.active
rows = list(ws.iter_rows(values_only=True))
h = rows[0]
articles = [{h[i]: r[i] for i in range(len(h))} for r in rows[1:]]
art_by_id = {a['article_id']: a for a in articles}

# ── 扫描 markdown 文件 ────────────────────────────────────────────────
md_files = [f for f in os.listdir(MD_DIR) if f.endswith('.md')]

# 每个 article_id → 所有 .md 文件列表
by_id = defaultdict(list)
for f in md_files:
    stem = f[:-3]
    aid = stem.split('__')[0]
    size = os.path.getsize(os.path.join(MD_DIR, f))
    by_id[aid].append({'file': f, 'size': size,
                       'is_dup': '__' in stem,
                       'path': os.path.join(MD_DIR, f)})

# ── 为每篇文献选主文件（优先 primary，大小取最大的） ──────────────────
index = []
missing = []
for a in articles:
    aid = a['article_id']
    candidates = by_id.get(aid, [])
    if not candidates:
        missing.append(aid)
        continue
    # 优先选非 dup 的；有多个非 dup 时取 size 最大
    primaries = [c for c in candidates if not c['is_dup']]
    chosen = max(primaries if primaries else candidates, key=lambda x: x['size'])
    all_files = sorted([c['file'] for c in candidates])
    index.append({
        'article_id':   aid,
        'title':        str(a.get('title', '')),
        'year':         str(a.get('year', '')),
        'first_author': str(a.get('authors', '')).split(';')[0].strip(),
        'journal':      str(a.get('journal', '')),
        'primary_md':   chosen['file'],
        'primary_path': chosen['path'],
        'size_bytes':   chosen['size'],
        'all_md_files': all_files,
        'has_duplicates': len(candidates) > 1,
    })

print('Indexed:', len(index))
print('Missing markdown:', len(missing))

# ── 写 JSON ──────────────────────────────────────────────────────────
with open(OUT_JSON, 'w', encoding='utf-8') as fh:
    json.dump({'total': len(index), 'articles': index}, fh, ensure_ascii=False, indent=2)
print('JSON written:', OUT_JSON)

# ── 写 Markdown 索引 ─────────────────────────────────────────────────
lines = [
    '# 最终文献 Markdown 索引',
    '',
    f'**文献总数：** {len(index)}  ',
    f'**Markdown 文件夹：** `new_work/`  ',
    f'**数据来源：** articles_complete.xlsx  ',
    '',
    '> 每行对应一篇最终纳入文献，`primary_md` 为推荐读取的主文件（优先选非 _dup 版本，多文件时取最大）。',
    '',
    '| # | article_id | 标题（前50字） | 年份 | 第一作者 | primary_md | 大小(KB) | 有重复版本 |',
    '|---|------------|---------------|------|---------|-----------|---------|---------|',
]
for i, rec in enumerate(index, 1):
    title_short = rec['title'][:50].replace('|', '/')
    size_kb = round(rec['size_bytes'] / 1024, 1)
    dup_flag = 'Y' if rec['has_duplicates'] else ''
    lines.append(
        f"| {i} | `{rec['article_id']}` | {title_short} | {rec['year']} | "
        f"{rec['first_author']} | `{rec['primary_md']}` | {size_kb} | {dup_flag} |"
    )

with open(OUT_MD, 'w', encoding='utf-8') as fh:
    fh.write('\n'.join(lines))
print('Markdown index written:', OUT_MD)

"""
test_databases.py — 逐个验证三大数据库 API 连通性与摘要返回情况。

用法（在项目根目录运行，确保已连接校园网）：
    python test_databases.py             # 测试全部三个数据库
    python test_databases.py scopus      # 只测试 Scopus
    python test_databases.py wos         # 只测试 Web of Science
    python test_databases.py scidir      # 只测试 ScienceDirect

在 config.json 中填入真实 API Key 后再运行。
"""

from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path

import requests

# ---------------------------------------------------------------------------
# 读取 config.json
# ---------------------------------------------------------------------------
CONFIG_PATH = Path(__file__).parent / "config.json"

def load_config() -> dict:
    if not CONFIG_PATH.exists():
        print(f"❌ 未找到 config.json：{CONFIG_PATH}")
        sys.exit(1)
    with CONFIG_PATH.open(encoding="utf-8") as f:
        cfg = json.load(f)
    # 过滤掉注释键（以 __ 开头）
    return {k: v for k, v in cfg.items() if not k.startswith("_") and isinstance(v, str)}


# ---------------------------------------------------------------------------
# 测试 Scopus
# ---------------------------------------------------------------------------
SCOPUS_URL = "https://api.elsevier.com/content/search/scopus"

def test_scopus(api_key: str, query: str = 'TITLE-ABS-KEY("artificial intelligence" AND "ethics")') -> None:
    print("=" * 64)
    print("【Scopus】Elsevier Scopus Search API")
    print("=" * 64)

    if not api_key or api_key.startswith("YOUR_"):
        print("⚠  scopus_api_key 尚未填写，跳过测试。")
        return

    headers = {"X-ELS-APIKey": api_key, "Accept": "application/json"}

    # --- STANDARD view（默认，无摘要）---
    print("\n▶ STANDARD view（模拟无 view 参数的旧行为）")
    r = requests.get(SCOPUS_URL, params={"query": query, "count": 1, "start": 0},
                     headers=headers, timeout=20)
    print(f"  HTTP {r.status_code}")
    if r.status_code == 200:
        entries = (r.json().get("search-results") or {}).get("entry") or []
        if entries:
            e = entries[0]
            print(f"  标题  : {e.get('dc:title')}")
            print(f"  摘要  : {e.get('dc:description')!r}")
            has_abstract = e.get("dc:description") not in (None, "")
            print(f"  摘要存在: {'✅' if has_abstract else '❌（STANDARD view 不含摘要，符合预期）'}")

    # --- COMPLETE view（机构 Key 专属，含摘要）---
    print("\n▶ COMPLETE view（机构 Key 可用）")
    r2 = requests.get(SCOPUS_URL,
                      params={"query": query, "count": 1, "start": 0, "view": "COMPLETE"},
                      headers=headers, timeout=20)
    print(f"  HTTP {r2.status_code}")
    if r2.status_code == 200:
        entries2 = (r2.json().get("search-results") or {}).get("entry") or []
        if entries2:
            e2 = entries2[0]
            abstract = e2.get("dc:description") or ""
            print(f"  标题  : {e2.get('dc:title')}")
            print(f"  摘要  : {textwrap.shorten(abstract, 120)!r}")
            if abstract:
                print("  ✅ COMPLETE view 返回摘要，机构 Key 生效！")
            else:
                print("  ❌ COMPLETE view 未返回摘要，请检查 Key 权限等级。")
    elif r2.status_code == 401:
        print("  ❌ 401 Unauthorized — 此 Key 不具备 COMPLETE view 权限（可能为免费开发者 Key）。")
        print("     建议：使用校园网连接并申请机构 Key。")
    else:
        print(f"  错误响应：{r2.text[:300]}")


# ---------------------------------------------------------------------------
# 测试 Web of Science
# ---------------------------------------------------------------------------
WOS_URL = "https://wos-api.clarivate.com/api/wos"

def test_wos(api_key: str, query: str = 'TS=("artificial intelligence" AND "ethics")') -> None:
    print("\n" + "=" * 64)
    print("【Web of Science】Clarivate WoS API")
    print("=" * 64)

    if not api_key or api_key.startswith("YOUR_"):
        print("⚠  wos_api_key 尚未填写，跳过测试。")
        return

    headers = {"X-ApiKey": api_key, "Accept": "application/json"}
    params = {
        "databaseId": "WOS",
        "usrQuery": query,
        "count": 1,
        "firstRecord": 1,
    }
    r = requests.get(WOS_URL, params=params, headers=headers, timeout=30)
    print(f"  HTTP {r.status_code}")

    if r.status_code == 200:
        data = r.json()
        records = (data.get("Data") or {}).get("Records", {})
        if isinstance(records, dict):
            records = records.get("records", {})
        if isinstance(records, dict):
            records = records.get("REC") or []
        if isinstance(records, dict):
            records = [records]

        if records:
            rec = records[0]
            static = rec.get("static_data") or {}
            summary = static.get("summary") or {}
            titles = (summary.get("titles") or {}).get("title") or []
            if isinstance(titles, dict):
                titles = [titles]
            title = next((t.get("content") for t in titles if t.get("type") == "item"), None)

            abstracts = (static.get("fullrecord_metadata") or {}).get("abstracts") or {}
            ab_list = (abstracts.get("abstract") or [])
            if isinstance(ab_list, dict):
                ab_list = [ab_list]
            abstract = ""
            for ab in ab_list:
                parts = ab.get("abstract_text") or []
                if isinstance(parts, dict):
                    parts = [parts]
                abstract = " ".join(p.get("content") or p.get("p") or "" for p in parts).strip()
                if abstract:
                    break

            print(f"  标题  : {title}")
            print(f"  摘要  : {textwrap.shorten(abstract, 120)!r}")
            if abstract:
                print("  ✅ WoS API 返回摘要，连接成功！")
            else:
                print("  ⚠  未取到摘要，请检查 fullrecord_metadata 字段是否开放。")
        else:
            print("  ⚠  返回 0 条记录，请确认查询语法或 API 订阅范围。")

    elif r.status_code == 401:
        print("  ❌ 401 Unauthorized — API Key 无效或未激活。")
    else:
        print(f"  错误响应：{r.text[:400]}")


# ---------------------------------------------------------------------------
# 测试 ScienceDirect
# ---------------------------------------------------------------------------
SCIDIR_URL = "https://api.elsevier.com/content/search/sciencedirect"

def test_sciencedirect(api_key: str, query: str = '"artificial intelligence" AND "ethics"') -> None:
    print("\n" + "=" * 64)
    print("【ScienceDirect】Elsevier ScienceDirect Search API")
    print("=" * 64)

    if not api_key or api_key.startswith("YOUR_"):
        print("⚠  scopus_api_key（兼用于 ScienceDirect）尚未填写，跳过测试。")
        return

    headers = {"X-ELS-APIKey": api_key, "Accept": "application/json"}
    params = {
        "query": query,
        "count": 1,
        "start": 0,
    }
    r = requests.get(SCIDIR_URL, params=params, headers=headers, timeout=20)
    print(f"  HTTP {r.status_code}")

    if r.status_code == 200:
        entries = (r.json().get("search-results") or {}).get("entry") or []
        if isinstance(entries, dict):
            entries = [entries]
        if entries:
            e = entries[0]
            abstract = e.get("dc:description") or ""
            print(f"  标题  : {e.get('dc:title')}")
            print(f"  PII   : {e.get('pii')}")
            print(f"  DOI   : {e.get('prism:doi')}")
            print(f"  摘要  : {textwrap.shorten(abstract, 120)!r}")
            if abstract:
                print("  ✅ ScienceDirect API 返回摘要，连接成功！")
            else:
                print("  ⚠  未取到摘要，可能需要使用 Article Retrieval API 获取全文。")
        else:
            print("  ⚠  返回 0 条记录，请确认查询语法。")

    elif r.status_code == 401:
        print("  ❌ 401 Unauthorized — API Key 无效或未激活。")
    else:
        print(f"  错误响应：{r.text[:400]}")


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    cfg = load_config()
    scopus_key = cfg.get("scopus_api_key", "")
    wos_key = cfg.get("wos_api_key", "")

    target = sys.argv[1].lower() if len(sys.argv) > 1 else "all"

    if target in {"all", "scopus"}:
        test_scopus(scopus_key)
    if target in {"all", "wos"}:
        test_wos(wos_key)
    if target in {"all", "scidir", "sciencedirect"}:
        test_sciencedirect(scopus_key)

    print("\n" + "=" * 64)
    print("测试完成。将 config.json 中的占位符替换为真实 Key，在校园网环境下重新运行。")
    print("=" * 64)

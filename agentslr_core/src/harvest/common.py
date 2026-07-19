# src/harvest/common.py

from __future__ import annotations

import hashlib
import math
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


DEFAULT_COLUMNS = [
    "article_id",
    "source",
    # ---------------------------------------------------------------------------
    # 数据库原生唯一标识符（结构对齐）
    #   scopus_eid : Scopus EID，格式 "2-s2.0-XXXXXXXXXX"
    #   wos_ut     : Web of Science UT，格式 "WOS:000XXXXXXXXXX"
    #   sd_pii     : ScienceDirect Publisher Item Identifier，格式 "S0140673621015440"
    # ---------------------------------------------------------------------------
    "scopus_eid",
    "wos_ut",
    "sd_pii",
    "doi",
    "title",
    "authors",
    "journal",
    "year",
    "abstract",
    "url",
    "source_pdf_url",
    "topic",
    "query",
    "harvested_at",
    "downloaded",
    "downloaded_path",
    "download_attempted_at",
    "download_source",
    "download_error",
]

PDF_MAGIC_BYTES = b"%PDF"
MIN_PDF_SIZE = 1024
MAX_PDF_SIZE = 500 * 1024 * 1024
USER_AGENT = "AgentSLR/1.0 (scholarly research tool)"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_dir(path: str | Path) -> None:
    Path(path).mkdir(parents=True, exist_ok=True)


def emit_log(logger: Any, level: str, message: str) -> None:
    if logger is not None and hasattr(logger, level):
        getattr(logger, level)(message)
        return
    print(message)


def is_nan(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float):
        return math.isnan(value)
    return False


def norm_text(value: str | None) -> str:
    if not value or is_nan(value):
        return ""
    cleaned = str(value).lower()
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = re.sub(r"[^a-z0-9 ]+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def normalize_doi(doi: str | None) -> str | None:
    if not doi or is_nan(doi):
        return None
    cleaned = str(doi).strip()
    if cleaned.lower() == "nan":
        return None
    cleaned = cleaned.replace("doi:", "").strip()
    cleaned = re.sub(r"^https?://(dx\.)?doi\.org/", "", cleaned).strip()
    return cleaned.lower() if cleaned else None


def normalize_pmid(pmid: str | None) -> str | None:
    if not pmid or is_nan(pmid):
        return None
    # Convert float like 3940312.0 → "3940312" before regex
    if isinstance(pmid, float):
        pmid = str(int(pmid))
    else:
        pmid = str(pmid).strip()
    if pmid.lower() == "nan":
        return None
    match = re.search(r"(\d+)", pmid)
    return match.group(1) if match else None


def normalize_pmcid(pmcid: str | None) -> str | None:
    if not pmcid or is_nan(pmcid):
        return None
    cleaned = str(pmcid).strip().upper()
    if cleaned == "NAN":
        return None
    if not cleaned.startswith("PMC"):
        match = re.search(r"(\d+)", cleaned)
        if not match:
            return None
        cleaned = f"PMC{match.group(1)}"
    match = re.search(r"(PMC\d+)", cleaned)
    return match.group(1) if match else None


def generate_article_id(record: dict[str, Any]) -> str:
    # 优先级：DOI → Scopus EID → ScienceDirect PII → WoS UT → 标题哈希 → UUID
    doi = normalize_doi(record.get("doi"))
    if doi:
        return f"DOI_{hashlib.md5(doi.encode()).hexdigest()[:12]}"

    scopus_eid = record.get("scopus_eid")
    if scopus_eid and not is_nan(scopus_eid):
        return f"SCOPUS_{hashlib.md5(str(scopus_eid).encode()).hexdigest()[:12]}"

    sd_pii = record.get("sd_pii")
    if sd_pii and not is_nan(sd_pii):
        return f"PII_{hashlib.md5(str(sd_pii).encode()).hexdigest()[:12]}"

    wos_ut = record.get("wos_ut")
    if wos_ut and not is_nan(wos_ut):
        return f"WOS_{hashlib.md5(str(wos_ut).encode()).hexdigest()[:12]}"

    title = record.get("title")
    if title and not is_nan(title):
        return f"TITLE_{hashlib.md5(str(title).encode()).hexdigest()[:12]}"

    return f"UUID_{uuid.uuid4().hex[:12]}"


def build_dedupe_key(record: dict[str, Any]) -> tuple[Any, ...]:
    # 去重键优先级：DOI → Scopus EID → ScienceDirect PII → WoS UT → 标题+年份
    doi = normalize_doi(record.get("doi"))
    if doi:
        return ("doi", doi)

    scopus_eid = record.get("scopus_eid")
    if scopus_eid and not is_nan(scopus_eid):
        return ("scopus_eid", str(scopus_eid).strip())

    sd_pii = record.get("sd_pii")
    if sd_pii and not is_nan(sd_pii):
        return ("sd_pii", str(sd_pii).strip())

    wos_ut = record.get("wos_ut")
    if wos_ut and not is_nan(wos_ut):
        return ("wos_ut", str(wos_ut).strip())

    title = norm_text(record.get("title"))
    year = str(record.get("year") or "").strip()
    if title and year:
        return ("title_year", title, year)
    if title:
        return ("title", title)
    return ("uuid", uuid.uuid4().hex)


def can_merge(base: dict[str, Any], incoming: dict[str, Any]) -> bool:
    # 如果任意一对已知标识符之间存在冲突，则拒绝合并
    pairs = (
        (normalize_doi(base.get("doi")), normalize_doi(incoming.get("doi"))),
        (
            str(base.get("scopus_eid") or "").strip() or None,
            str(incoming.get("scopus_eid") or "").strip() or None,
        ),
        (
            str(base.get("sd_pii") or "").strip() or None,
            str(incoming.get("sd_pii") or "").strip() or None,
        ),
        (
            str(base.get("wos_ut") or "").strip() or None,
            str(incoming.get("wos_ut") or "").strip() or None,
        ),
    )
    for left, right in pairs:
        if left and right and left != right:
            return False
    return True


def merge_records(base: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    if not can_merge(base, incoming):
        return dict(base)

    merged = dict(base)
    source_a = str(merged.get("source") or "").strip()
    source_b = str(incoming.get("source") or "").strip()
    if source_a and source_b and source_a != source_b:
        sources = sorted({source_a, source_b})
        merged["source"] = "+".join(sources)
    elif source_b and not source_a:
        merged["source"] = source_b

    merged["doi"] = normalize_doi(merged.get("doi")) or normalize_doi(incoming.get("doi"))
    merged["scopus_eid"] = merged.get("scopus_eid") or incoming.get("scopus_eid")
    merged["wos_ut"] = merged.get("wos_ut") or incoming.get("wos_ut")
    merged["sd_pii"] = merged.get("sd_pii") or incoming.get("sd_pii")
    merged["source_pdf_url"] = merged.get("source_pdf_url") or incoming.get("source_pdf_url")
    merged["title"] = merged.get("title") or incoming.get("title")
    merged["authors"] = merged.get("authors") or incoming.get("authors")
    merged["journal"] = merged.get("journal") or incoming.get("journal")
    merged["year"] = merged.get("year") or incoming.get("year")
    merged["abstract"] = merged.get("abstract") or incoming.get("abstract")
    merged["url"] = merged.get("url") or incoming.get("url")
    merged["topic"] = merged.get("topic") or incoming.get("topic")
    merged["query"] = merged.get("query") or incoming.get("query")
    merged["harvested_at"] = merged.get("harvested_at") or incoming.get("harvested_at")
    return merged


def make_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=3,
        backoff_factor=0.3,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET", "POST"),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=200, pool_maxsize=200)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": USER_AGENT})
    return session


class RateLimiter:
    def __init__(self, requests_per_second: float):
        self.min_interval = 0.0 if requests_per_second <= 0 else 1.0 / requests_per_second
        self._last_call = 0.0

    def wait(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_call
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self._last_call = time.monotonic()


class ThreadSafeRateLimiter:
    def __init__(self, requests_per_second: float):
        self.min_interval = 0.0 if requests_per_second <= 0 else 1.0 / requests_per_second
        self._lock = threading.Lock()
        self._last_call = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_call
            if elapsed < self.min_interval:
                time.sleep(self.min_interval - elapsed)
            self._last_call = time.monotonic()


def ensure_harvest_columns(
    dataframe: pd.DataFrame,
    preserve_extra: bool = True,
) -> pd.DataFrame:
    extras = [col for col in dataframe.columns if col not in DEFAULT_COLUMNS] if preserve_extra else []
    for column in DEFAULT_COLUMNS:
        if column not in dataframe.columns:
            dataframe[column] = None
    return dataframe[DEFAULT_COLUMNS + extras]


def write_progress(dataframe: pd.DataFrame, output_path: str | Path) -> None:
    dataframe.to_csv(output_path, index=False)

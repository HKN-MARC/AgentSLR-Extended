# src/harvest/fetch_metadata.py

from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pandas as pd
import requests

from src.harvest.common import (
    RateLimiter,
    build_dedupe_key,
    can_merge,
    emit_log,
    generate_article_id,
    merge_records,
    normalize_doi,
    utc_now_iso,
)

# ---------------------------------------------------------------------------
# Scopus (Elsevier)
# API docs: https://dev.elsevier.com/documentation/ScopusSearchAPI.wadl
# ---------------------------------------------------------------------------

SCOPUS_SEARCH_URL = "https://api.elsevier.com/content/search/scopus"

_SCOPUS_FIELDS = ",".join([
    "eid",
    "dc:title",
    "dc:description",
    "prism:doi",
    "prism:coverDate",
    "prism:publicationName",
    "prism:url",
    "author",
])


def scopus_result_to_record(
    result: dict[str, Any],
    topic: str,
    query: str,
    harvested_at: str,
) -> dict[str, Any]:
    eid = result.get("eid")
    doi = normalize_doi(result.get("prism:doi"))
    title = result.get("dc:title")
    abstract = result.get("dc:description")
    journal = result.get("prism:publicationName")
    cover_date = result.get("prism:coverDate") or ""
    url = result.get("prism:url") or (result.get("link") or [{}])[0].get("@href")

    year = None
    if cover_date:
        match = re.search(r"(\d{4})", cover_date)
        if match:
            year = int(match.group(1))

    authors = []
    for author in result.get("author") or []:
        name = author.get("authname") or author.get("ce:indexed-name")
        if name:
            authors.append(name)

    return {
        "source": "Scopus",
        "scopus_eid": eid,
        "wos_ut": None,
        "doi": doi,
        "title": title,
        "authors": "; ".join(authors) if authors else None,
        "journal": journal,
        "year": year,
        "abstract": abstract,
        "url": url,
        "source_pdf_url": None,
        "topic": topic,
        "query": query,
        "harvested_at": harvested_at,
    }


def scopus_iter_search(
    session: requests.Session,
    limiter: RateLimiter,
    query: str,
    api_key: str,
    max_records: int,
    per_page: int,
):
    """Iterate over Scopus search results using cursor-based pagination."""
    start = 0
    fetched = 0
    headers = {
        "X-ELS-APIKey": api_key,
        "Accept": "application/json",
    }

    while fetched < max_records:
        params: dict[str, Any] = {
            "query": query,
            "count": min(per_page, max_records - fetched),
            "start": start,
            "view": "COMPLETE",  # 需要机构级 API Key；返回 dc:description (摘要) 等完整字段
        }

        limiter.wait()
        response = session.get(
            SCOPUS_SEARCH_URL,
            params=params,
            headers=headers,
            timeout=(5, 30),
        )
        if response.status_code == 401:
            raise RuntimeError("Scopus API: Unauthorized – check your Elsevier API key.")
        if response.status_code >= 400:
            raise RuntimeError(
                f"Scopus HTTP {response.status_code}: {response.text[:400]}"
            )

        data = response.json()
        search_results = data.get("search-results") or {}
        entries = search_results.get("entry") or []
        if isinstance(entries, dict):
            entries = [entries]

        if not entries:
            break

        for entry in entries:
            yield entry
            fetched += 1
            if fetched >= max_records:
                return

        total_results = int(search_results.get("opensearch:totalResults") or 0)
        start += len(entries)
        if start >= total_results:
            break


# ---------------------------------------------------------------------------
# Web of Science Core Collection (Clarivate)
# API docs: https://developer.clarivate.com/apis/wos
# ---------------------------------------------------------------------------

WOS_SEARCH_URL = "https://wos-api.clarivate.com/api/wos"


def wos_result_to_record(
    record: dict[str, Any],
    topic: str,
    query: str,
    harvested_at: str,
) -> dict[str, Any]:
    uid = record.get("UID")

    static_data = record.get("static_data") or {}
    summary = static_data.get("summary") or {}
    full_record = static_data.get("fullrecord_metadata") or {}

    # Title
    titles = (summary.get("titles") or {}).get("title") or []
    if isinstance(titles, dict):
        titles = [titles]
    title = None
    for t in titles:
        if t.get("type") == "item":
            title = t.get("content")
            break
    if title is None and titles:
        title = titles[0].get("content")

    # Authors
    names = (summary.get("names") or {}).get("name") or []
    if isinstance(names, dict):
        names = [names]
    authors = []
    for name in names:
        display = name.get("display_name") or name.get("full_name")
        if display:
            authors.append(display)

    # Publication year
    pub_info = summary.get("pub_info") or {}
    year_str = pub_info.get("pubyear")
    year = int(year_str) if year_str and str(year_str).isdigit() else None

    # Journal
    source_titles = [(t.get("content") or "") for t in titles if t.get("type") == "source"]
    journal = source_titles[0] if source_titles else None

    # Abstract
    abstracts = (full_record.get("abstracts") or {}).get("abstract") or []
    if isinstance(abstracts, dict):
        abstracts = [abstracts]
    abstract_text = None
    for ab in abstracts:
        paragraphs = ab.get("abstract_text") or {}
        if isinstance(paragraphs, dict):
            paragraphs = [paragraphs]
        parts = [p.get("content") or p.get("p") or "" for p in paragraphs]
        text = " ".join(p for p in parts if p).strip()
        if text:
            abstract_text = text
            break

    # DOI
    identifiers = (full_record.get("identifiers") or {}).get("identifier") or []
    if isinstance(identifiers, dict):
        identifiers = [identifiers]
    doi = None
    for ident in identifiers:
        if str(ident.get("type") or "").lower() == "doi":
            doi = normalize_doi(ident.get("value"))
            break

    # URL
    url = f"https://www.webofscience.com/wos/woscc/full-record/{uid}" if uid else None

    return {
        "source": "WebOfScience",
        "scopus_eid": None,
        "wos_ut": uid,
        "doi": doi,
        "title": title,
        "authors": "; ".join(authors) if authors else None,
        "journal": journal,
        "year": year,
        "abstract": abstract_text,
        "url": url,
        "source_pdf_url": None,
        "topic": topic,
        "query": query,
        "harvested_at": harvested_at,
    }


def wos_iter_search(
    session: requests.Session,
    limiter: RateLimiter,
    query: str,
    api_key: str,
    max_records: int,
    per_page: int,
):
    """Iterate over Web of Science results using offset-based pagination."""
    first_record = 1
    fetched = 0
    headers = {
        "X-ApiKey": api_key,
        "Accept": "application/json",
    }

    while fetched < max_records:
        count = min(per_page, max_records - fetched)
        params: dict[str, Any] = {
            "databaseId": "WOS",
            "usrQuery": query,
            "count": count,
            "firstRecord": first_record,
        }

        limiter.wait()
        response = session.get(
            WOS_SEARCH_URL,
            params=params,
            headers=headers,
            timeout=(10, 60),
        )
        if response.status_code == 401:
            raise RuntimeError("WoS API: Unauthorized – check your Clarivate API key.")
        if response.status_code >= 400:
            raise RuntimeError(
                f"WoS HTTP {response.status_code}: {response.text[:400]}"
            )

        data = response.json()
        records = (data.get("Data") or {}).get("Records", {})
        if isinstance(records, dict):
            records = records.get("records", {})
        if isinstance(records, dict):
            records = records.get("REC") or []
        if isinstance(records, dict):
            records = [records]

        if not records:
            break

        for rec in records:
            yield rec
            fetched += 1
            if fetched >= max_records:
                return

        query_result = data.get("QueryResult") or {}
        total = int(query_result.get("RecordsFound") or 0)
        first_record += len(records)
        if first_record > total:
            break


# ---------------------------------------------------------------------------
# ScienceDirect (Elsevier)
# API docs: https://dev.elsevier.com/documentation/ScienceDirectSearchAPI.wadl
# ---------------------------------------------------------------------------

SCIENCEDIRECT_SEARCH_URL = "https://api.elsevier.com/content/search/sciencedirect"
SCIENCEDIRECT_ARTICLE_DOI_URL = "https://api.elsevier.com/content/article/doi/{doi}"
SCIENCEDIRECT_ARTICLE_PII_URL = "https://api.elsevier.com/content/article/pii/{pii}"


def _extract_sciencedirect_article_metadata(payload: dict[str, Any]) -> dict[str, Any]:
    response = payload.get("full-text-retrieval-response") or {}
    coredata = response.get("coredata") or {}

    metadata: dict[str, Any] = {}
    abstract = coredata.get("dc:description")
    if abstract:
        metadata["abstract"] = abstract

    for target, source in [
        ("title", "dc:title"),
        ("doi", "prism:doi"),
        ("journal", "prism:publicationName"),
        ("url", "prism:url"),
        ("source_pdf_url", "link"),
    ]:
        value = coredata.get(source)
        if value:
            metadata[target] = value

    cover_date = coredata.get("prism:coverDate")
    if cover_date:
        match = re.search(r"(\d{4})", str(cover_date))
        if match:
            metadata["year"] = int(match.group(1))

    return metadata


def retrieve_sciencedirect_article_metadata(
    session: requests.Session,
    limiter: RateLimiter,
    api_key: str,
    doi: str | None = None,
    pii: str | None = None,
    timeout: float = 10.0,
) -> dict[str, Any]:
    if doi:
        url = SCIENCEDIRECT_ARTICLE_DOI_URL.format(doi=quote(doi, safe=""))
    elif pii:
        url = SCIENCEDIRECT_ARTICLE_PII_URL.format(pii=quote(pii, safe=""))
    else:
        return {}

    headers = {
        "X-ELS-APIKey": api_key,
        "Accept": "application/json",
    }
    params = {
        "httpAccept": "application/json",
        "view": "META_ABS",
    }

    limiter.wait()
    try:
        response = session.get(url, params=params, headers=headers, timeout=(5, timeout))
    except requests.RequestException:
        return {}

    if response.status_code in {401, 403, 404}:
        return {}
    if response.status_code >= 400:
        return {}

    try:
        return _extract_sciencedirect_article_metadata(response.json())
    except Exception:
        return {}


def enrich_sciencedirect_record_with_article_metadata(
    record: dict[str, Any],
    session: requests.Session,
    limiter: RateLimiter,
    api_key: str,
    timeout: float = 10.0,
) -> dict[str, Any]:
    if record.get("abstract"):
        return record

    metadata = retrieve_sciencedirect_article_metadata(
        session=session,
        limiter=limiter,
        api_key=api_key,
        doi=record.get("doi"),
        pii=record.get("sd_pii"),
        timeout=timeout,
    )
    if not metadata:
        return record

    enriched = dict(record)
    for key, value in metadata.items():
        if value and not enriched.get(key):
            enriched[key] = value
    return enriched


def sciencedirect_result_to_record(
    result: dict[str, Any],
    topic: str,
    query: str,
    harvested_at: str,
) -> dict[str, Any]:
    identifier = result.get("dc:identifier") or ""
    doi = normalize_doi(result.get("prism:doi"))
    title = result.get("dc:title")
    abstract = result.get("dc:description")
    journal = result.get("prism:publicationName")
    cover_date = result.get("prism:coverDate") or ""
    url = result.get("prism:url")
    pdf_url = None
    links = result.get("link") or []
    if isinstance(links, dict):
        links = [links]
    elif isinstance(links, str):
        links = [{"@href": links}]

    for link in links:
        if not isinstance(link, dict):
            continue
        if not url and link.get("@href"):
            url = link.get("@href")
        if isinstance(link, dict) and link.get("@ref") == "scidir":
            url = link.get("@href") or url
        if isinstance(link, dict) and link.get("@ref") == "full-text":
            pdf_url = link.get("@href")

    year = None
    if cover_date:
        match = re.search(r"(\d{4})", cover_date)
        if match:
            year = int(match.group(1))

    authors_raw = result.get("authors") or {}
    author_list = authors_raw.get("author") or [] if isinstance(authors_raw, dict) else []
    if isinstance(author_list, dict):
        author_list = [author_list]
    elif isinstance(author_list, str):
        author_list = [{"$": author_list}]
    authors = []
    for author in author_list:
        if not isinstance(author, dict):
            continue
        name = (
            author.get("$")
            or author.get("given-name", "")
            + (" " + author.get("surname", "") if author.get("surname") else "")
        ).strip()
        if name:
            authors.append(name)

    eid = identifier.replace("SCOPUS_ID:", "").strip() if "SCOPUS_ID:" in identifier else None

    # 提取 PII（Publisher Item Identifier），优先使用直接字段，回退到 dc:identifier 解析
    sd_pii = result.get("pii") or None
    if not sd_pii:
        for part in identifier.split(";"):
            part = part.strip()
            if part.lower().startswith("pii:"):
                sd_pii = part[4:].strip() or None
                break

    return {
        "source": "ScienceDirect",
        "scopus_eid": eid,
        "wos_ut": None,
        "sd_pii": sd_pii,
        "doi": doi,
        "title": title,
        "authors": "; ".join(authors) if authors else None,
        "journal": journal,
        "year": year,
        "abstract": abstract,
        "url": url,
        "source_pdf_url": pdf_url,
        "topic": topic,
        "query": query,
        "harvested_at": harvested_at,
    }


def sciencedirect_iter_search(
    session: requests.Session,
    limiter: RateLimiter,
    query: str,
    api_key: str,
    max_records: int,
    per_page: int,
    date_range: str | None = None,
    start_offset: int = 0,
    logger: Any = None,
):
    """Iterate over ScienceDirect search results using offset-based pagination.

    We omit the HTTP ``field`` query parameter so the API returns its default
    payload. Requesting explicit fields (e.g. dc:description) can yield HTTP 401
    or an empty ``entry`` list for keys without the matching entitlement, which
    surfaces as harvested count 0 with no HTTP error.
    """
    start = max(0, start_offset)
    fetched = start
    max_start = 6000
    headers = {
        "X-ELS-APIKey": api_key,
        "Accept": "application/json",
    }

    while fetched < max_records:
        if start > max_start:
            if logger is not None:
                emit_log(
                    logger,
                    "warning",
                    "ScienceDirect: reached API pagination limit "
                    f"(start={start}, max_start={max_start}); stopping this query.",
                )
            break

        count = min(per_page, max_records - fetched)
        params: dict[str, Any] = {
            "query": query,
            "count": count,
            "start": start,
        }
        if date_range:
            params["date"] = date_range

        limiter.wait()
        response = session.get(
            SCIENCEDIRECT_SEARCH_URL,
            params=params,
            headers=headers,
            timeout=(5, 30),
        )
        if response.status_code == 401:
            raise RuntimeError(
                "ScienceDirect API: Unauthorized – check your Elsevier API key."
            )
        if response.status_code >= 400:
            raise RuntimeError(
                f"ScienceDirect HTTP {response.status_code}: {response.text[:400]}"
            )

        data = response.json()
        search_results = data.get("search-results") or {}
        entries = search_results.get("entry") or []
        if isinstance(entries, dict):
            entries = [entries]

        if not entries:
            if start == 0 and logger is not None:
                total_raw = search_results.get("opensearch:totalResults")
                service_error = (data.get("service-error") or {}).get("status") or {}
                status_code = service_error.get("statusCode")
                status_text = service_error.get("statusText")
                error_hint = (
                    f" service-error={status_code}: {status_text}"
                    if status_code or status_text
                    else f" response_keys={sorted(data.keys())}"
                )
                emit_log(
                    logger,
                    "warning",
                    f"ScienceDirect: first page has no entries "
                    f"(opensearch:totalResults={total_raw!r}).{error_hint} "
                    f"If unexpected, try omitting --sciencedirect-date or "
                    f"simplifying the query; ensure the API key can search ScienceDirect.",
                )
            break

        for entry in entries:
            yield entry
            fetched += 1
            if fetched >= max_records:
                return

        total_results = int(search_results.get("opensearch:totalResults") or 0)
        start += len(entries)
        if start >= total_results:
            break


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def _checkpoint_file(checkpoint_dir: Path, source: str, partial: bool = False) -> Path:
    suffix = ".partial.csv" if partial else ".csv"
    return checkpoint_dir / f"_ck_{source}{suffix}"


def _load_checkpoint(checkpoint_dir: Path, source: str, dedupe: dict, logger: Any) -> bool:
    """从检查点文件加载某个数据库的已采集结果，返回是否成功加载。"""
    ck_file = _checkpoint_file(checkpoint_dir, source)
    if not ck_file.exists():
        return False
    try:
        saved = pd.read_csv(ck_file, dtype=object)
        for _, row in saved.iterrows():
            record = {k: (None if pd.isna(v) else v) for k, v in row.items()}
            key = build_dedupe_key(record)
            dedupe[key] = merge_records(dedupe[key], record) if key in dedupe else record
        emit_log(logger, "info", f"[{source}] 断点恢复：从检查点加载 {len(saved)} 条记录，跳过 API 请求")
        return True
    except Exception as exc:
        emit_log(logger, "warning", f"[{source}] 检查点文件读取失败，将重新采集：{exc}")
        return False


def _load_partial_checkpoint(checkpoint_dir: Path, source: str, dedupe: dict, logger: Any) -> int:
    """Load an incomplete checkpoint and return the number of recovered records."""
    ck_file = _checkpoint_file(checkpoint_dir, source, partial=True)
    if not ck_file.exists():
        return 0
    try:
        saved = pd.read_csv(ck_file, dtype=object)
        for _, row in saved.iterrows():
            record = {k: (None if pd.isna(v) else v) for k, v in row.items()}
            key = build_dedupe_key(record)
            dedupe[key] = merge_records(dedupe[key], record) if key in dedupe else record
        emit_log(logger, "info", f"[{source}] 临时断点恢复：已加载 {len(saved)} 条，将继续后续分页")
        return len(saved)
    except Exception as exc:
        emit_log(logger, "warning", f"[{source}] 临时断点读取失败，将从头采集：{exc}")
        return 0


def _save_checkpoint(
    checkpoint_dir: Path,
    source: str,
    dedupe: dict,
    logger: Any,
    partial: bool = False,
) -> None:
    """将某个数据库的采集结果保存为检查点文件。"""
    try:
        checkpoint_dir.mkdir(parents=True, exist_ok=True)
        source_records = [r for r in dedupe.values() if source in str(r.get("source", ""))]
        if source_records:
            pd.DataFrame(source_records).to_csv(
                _checkpoint_file(checkpoint_dir, source, partial=partial), index=False
            )
        if not partial:
            partial_file = _checkpoint_file(checkpoint_dir, source, partial=True)
            if partial_file.exists():
                partial_file.unlink()
    except Exception as exc:
        emit_log(logger, "warning", f"[{source}] 检查点保存失败（不影响采集结果）：{exc}")


def harvest_metadata(
    topic: str,
    session: requests.Session,
    scopus_limiter: RateLimiter,
    wos_limiter: RateLimiter,
    sd_limiter: RateLimiter,
    config: Any,
    logger: Any = None,
    checkpoint_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """
    从三个数据库采集文献元数据并去重。

    checkpoint_dir: 断点检查点目录。若指定，每个数据库采集完成后保存检查点 CSV；
                    重新运行时若检查点存在，自动跳过该数据库的 API 请求。
                    传入 None 禁用断点功能（默认行为：不使用断点）。
    """
    harvested_at = utc_now_iso()
    dedupe: dict[tuple[Any, ...], dict[str, Any]] = {}

    emit_log(logger, "info", f"[{harvested_at}] Harvest start: {topic}")
    if checkpoint_dir:
        emit_log(logger, "info", f"断点目录: {checkpoint_dir}")

    # --- Scopus ---
    if getattr(config, "use_scopus", True):
        if checkpoint_dir and _load_checkpoint(checkpoint_dir, "Scopus", dedupe, logger):
            pass  # 已从检查点恢复
        else:
            try:
                scopus_count = 0
                for entry in scopus_iter_search(
                    session=session,
                    limiter=scopus_limiter,
                    query=config.scopus_query,
                    api_key=config.scopus_api_key,
                    max_records=config.scopus_max,
                    per_page=config.scopus_per_page,
                ):
                    record = scopus_result_to_record(entry, topic, config.scopus_query, harvested_at)
                    key = build_dedupe_key(record)
                    dedupe[key] = merge_records(dedupe[key], record) if key in dedupe else record
                    scopus_count += 1
                    if scopus_count % 500 == 0:
                        emit_log(logger, "info", f"[{utc_now_iso()}] Scopus harvested: {scopus_count}")
                emit_log(logger, "info", f"[{utc_now_iso()}] Scopus harvested total: {scopus_count}")
                if checkpoint_dir:
                    _save_checkpoint(checkpoint_dir, "Scopus", dedupe, logger)
            except Exception as exc:
                emit_log(logger, "error", f"[{utc_now_iso()}] Scopus error: {exc}")

    # --- Web of Science ---
    if getattr(config, "use_wos", True):
        if checkpoint_dir and _load_checkpoint(checkpoint_dir, "WebOfScience", dedupe, logger):
            pass
        else:
            try:
                wos_count = 0
                for rec in wos_iter_search(
                    session=session,
                    limiter=wos_limiter,
                    query=config.wos_query,
                    api_key=config.wos_api_key,
                    max_records=config.wos_max,
                    per_page=config.wos_per_page,
                ):
                    record = wos_result_to_record(rec, topic, config.wos_query, harvested_at)
                    key = build_dedupe_key(record)
                    dedupe[key] = merge_records(dedupe[key], record) if key in dedupe else record
                    wos_count += 1
                    if wos_count % 500 == 0:
                        emit_log(logger, "info", f"[{utc_now_iso()}] WoS harvested: {wos_count}")
                emit_log(logger, "info", f"[{utc_now_iso()}] WoS harvested total: {wos_count}")
                if checkpoint_dir:
                    _save_checkpoint(checkpoint_dir, "WebOfScience", dedupe, logger)
            except Exception as exc:
                emit_log(logger, "error", f"[{utc_now_iso()}] WoS error: {exc}")

    # --- ScienceDirect ---
    if getattr(config, "use_sciencedirect", True):
        if checkpoint_dir and _load_checkpoint(checkpoint_dir, "ScienceDirect", dedupe, logger):
            pass
        else:
            try:
                sd_resume_count = (
                    _load_partial_checkpoint(checkpoint_dir, "ScienceDirect", dedupe, logger)
                    if checkpoint_dir
                    else 0
                )
                sd_count = sd_resume_count
                sd_abstract_count = 0
                for recovered in dedupe.values():
                    if "ScienceDirect" in str(recovered.get("source", "")) and recovered.get("abstract"):
                        sd_abstract_count += 1
                for entry in sciencedirect_iter_search(
                    session=session,
                    limiter=sd_limiter,
                    query=config.sciencedirect_query,
                    api_key=config.scopus_api_key,
                    max_records=config.sciencedirect_max,
                    per_page=config.sciencedirect_per_page,
                    date_range=getattr(config, "sciencedirect_date", None),
                    start_offset=sd_resume_count,
                    logger=logger,
                ):
                    record = sciencedirect_result_to_record(
                        entry, topic, config.sciencedirect_query, harvested_at
                    )
                    if getattr(config, "sciencedirect_retrieve_abstracts", False):
                        record = enrich_sciencedirect_record_with_article_metadata(
                            record=record,
                            session=session,
                            limiter=sd_limiter,
                            api_key=config.scopus_api_key,
                            timeout=getattr(config, "sciencedirect_article_timeout", 10.0),
                        )
                    if record.get("abstract"):
                        sd_abstract_count += 1
                    key = build_dedupe_key(record)
                    dedupe[key] = merge_records(dedupe[key], record) if key in dedupe else record
                    sd_count += 1
                    if sd_count % (25 if getattr(config, "sciencedirect_retrieve_abstracts", False) else 500) == 0:
                        emit_log(logger, "info", f"[{utc_now_iso()}] ScienceDirect harvested: {sd_count}")
                        if checkpoint_dir:
                            _save_checkpoint(
                                checkpoint_dir,
                                "ScienceDirect",
                                dedupe,
                                logger,
                                partial=True,
                            )
                emit_log(
                    logger, "info", f"[{utc_now_iso()}] ScienceDirect harvested total: {sd_count}"
                )
                emit_log(
                    logger,
                    "info",
                    f"[{utc_now_iso()}] ScienceDirect records with abstracts: "
                    f"{sd_abstract_count}/{sd_count}",
                )
                if checkpoint_dir:
                    _save_checkpoint(checkpoint_dir, "ScienceDirect", dedupe, logger)
            except Exception as exc:
                emit_log(logger, "error", f"[{utc_now_iso()}] ScienceDirect error: {exc}")

    records = list(dedupe.values())
    for record in records:
        record["article_id"] = generate_article_id(record)
    return records

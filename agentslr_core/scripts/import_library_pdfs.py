"""Import title-named PDFs from a personal library into AgentSLR harvest pdfs folder."""

from __future__ import annotations

import re
import shutil
import sys
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.harvest.fetch_articles import generate_pdf_filename, validate_pdf_file

LIBRARY_DIR = Path(r"<path-to-your-personal-pdf-library>")
PDF_DIR = PROJECT_ROOT / "data/agentslr/harvests/ai_ethics/pdfs"
DOWNLOAD_CSV = PROJECT_ROOT / "data/agentslr/harvests/ai_ethics/harvest_downloaded_pdfs.csv"
FINAL_CSV = Path(r"<path-to-your-workspace>\abstract_screening_ai_final.csv")
OUTPUT_DIR = Path(r"<path-to-your-workspace>")
PREVIOUS_LOG = OUTPUT_DIR / "pdf_import_log.csv"


def normalize_text(value: str) -> str:
    text = str(value or "").lower()
    text = re.sub(r"\.pdf$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^[\s\-–—]+", "", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def title_similarity(left: str, right: str) -> float:
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    if left.startswith(right) or right.startswith(left):
        shorter = min(len(left), len(right))
        longer = max(len(left), len(right))
        if shorter >= 40:
            return 0.92 + 0.08 * (shorter / longer)
        if shorter >= 25:
            return 0.88 + 0.10 * (shorter / longer)
    return SequenceMatcher(None, left, right).ratio()


def truthy(value) -> bool:
    return str(value).lower() in {"true", "1", "yes", "t"}


def load_previous_state() -> dict:
    state = {
        "downloaded_ids": set(),
        "unmatched_pdfs": set(),
        "library_import_ids": set(),
    }
    if DOWNLOAD_CSV.exists():
        df = pd.read_csv(DOWNLOAD_CSV, dtype=object)
        downloaded = df[df["downloaded"].map(truthy)]
        state["downloaded_ids"] = set(downloaded["article_id"].astype(str))
        state["library_import_ids"] = set(
            df.loc[
                df["download_source"].astype(str) == "personal_library_import",
                "article_id",
            ].astype(str)
        )
    if PREVIOUS_LOG.exists():
        old = pd.read_csv(PREVIOUS_LOG)
        state["unmatched_pdfs"] = set(
            old.loc[old["status"] == "unmatched", "source_pdf"].astype(str)
        )
        state["previous_matched_ids"] = set(
            old.loc[old["status"].isin(["imported", "already_exists"]), "article_id"]
            .dropna()
            .astype(str)
        )
    else:
        state["previous_matched_ids"] = set()
    return state


def assign_matches(pdf_files: list[Path], records: list[dict], threshold: float = 0.82):
    candidates: list[tuple[float, Path, dict, str]] = []

    for pdf_path in pdf_files:
        pdf_norm = normalize_text(pdf_path.stem)
        if not pdf_norm:
            continue
        for record in records:
            title_norm = normalize_text(record.get("title", ""))
            if not title_norm:
                continue
            score = title_similarity(pdf_norm, title_norm)
            if score < threshold:
                continue
            if pdf_norm == title_norm:
                reason = "exact"
            elif title_norm.startswith(pdf_norm) or pdf_norm.startswith(title_norm):
                reason = "prefix"
            else:
                reason = "fuzzy"
            candidates.append((score, pdf_path, record, reason))

    candidates.sort(key=lambda item: item[0], reverse=True)
    used_pdfs: set[str] = set()
    used_ids: set[str] = set()
    assignments: list[tuple[Path, dict, float, str]] = []

    for score, pdf_path, record, reason in candidates:
        pdf_key = str(pdf_path.resolve())
        article_id = str(record["article_id"])
        if pdf_key in used_pdfs or article_id in used_ids:
            continue
        used_pdfs.add(pdf_key)
        used_ids.add(article_id)
        assignments.append((pdf_path, record, score, reason))

    return assignments


def main() -> None:
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    previous = load_previous_state()
    previous_downloaded_ids = set(previous["downloaded_ids"])

    dataframe = pd.read_csv(DOWNLOAD_CSV, dtype=object)
    records = dataframe.to_dict("records")
    pdf_files = sorted(LIBRARY_DIR.rglob("*.pdf"))

    assignments = assign_matches(pdf_files, records)
    assigned_pdf_paths = {str(pdf.resolve()) for pdf, _, _, _ in assignments}

    import_log: list[dict] = []
    imported = 0
    updated = 0
    skipped_existing = 0
    skipped_invalid = 0
    newly_acquired_ids: list[str] = []

    for pdf_path, record, score, reason in assignments:
        article_id = str(record["article_id"])
        target_name = generate_pdf_filename(record)
        target_path = PDF_DIR / target_name

        valid, validation_error = validate_pdf_file(pdf_path)
        if not valid:
            skipped_invalid += 1
            import_log.append(
                {
                    "source_pdf": str(pdf_path),
                    "status": "invalid_pdf",
                    "article_id": article_id,
                    "title": record.get("title"),
                    "match_score": round(score, 4),
                    "match_reason": reason,
                    "error": validation_error,
                }
            )
            continue

        had_pdf_before = article_id in previous_downloaded_ids
        target_exists = target_path.exists() and validate_pdf_file(target_path)[0]

        if target_exists:
            # Library is authoritative on re-import: refresh copy if from library match.
            shutil.copy2(pdf_path, target_path)
            if had_pdf_before:
                status = "updated"
                updated += 1
            else:
                status = "imported"
                imported += 1
                newly_acquired_ids.append(article_id)
        else:
            shutil.copy2(pdf_path, target_path)
            status = "imported"
            imported += 1
            newly_acquired_ids.append(article_id)

        mask = dataframe["article_id"].astype(str) == article_id
        dataframe.loc[mask, "downloaded"] = True
        dataframe.loc[mask, "downloaded_path"] = str(target_path.resolve())
        dataframe.loc[mask, "download_source"] = "personal_library_import"
        dataframe.loc[mask, "download_error"] = None
        dataframe.loc[mask, "download_attempted_at"] = datetime.now(timezone.utc).isoformat()

        import_log.append(
            {
                "source_pdf": str(pdf_path),
                "status": status,
                "article_id": article_id,
                "target_path": str(target_path.resolve()),
                "title": record.get("title"),
                "match_score": round(score, 4),
                "match_reason": reason,
            }
        )

    for pdf_path in pdf_files:
        if str(pdf_path.resolve()) in assigned_pdf_paths:
            continue
        pdf_norm = normalize_text(pdf_path.stem)
        best_score = 0.0
        for record in records:
            title_norm = normalize_text(record.get("title", ""))
            if title_norm:
                best_score = max(best_score, title_similarity(pdf_norm, title_norm))
        import_log.append(
            {
                "source_pdf": str(pdf_path),
                "status": "unmatched",
                "match_score": round(best_score, 4),
                "match_reason": "below_threshold",
            }
        )

    # Keep Unpaywall successes that were not matched from library this round.
    for idx, row in dataframe.iterrows():
        article_id = str(row["article_id"])
        if article_id in {str(r["article_id"]) for _, r, _, _ in assignments}:
            continue
        target_path = PDF_DIR / generate_pdf_filename(row.to_dict())
        if target_path.exists() and validate_pdf_file(target_path)[0]:
            if not truthy(row.get("downloaded")):
                dataframe.at[idx, "downloaded"] = True
                dataframe.at[idx, "downloaded_path"] = str(target_path.resolve())
            if not row.get("download_source"):
                dataframe.at[idx, "download_source"] = "existing_file"

    dataframe.to_csv(DOWNLOAD_CSV, index=False)

    downloaded_mask = dataframe["downloaded"].map(truthy)
    has_pdf_mask = downloaded_mask & dataframe["downloaded_path"].astype(str).str.strip().ne("")

    final_df = pd.read_csv(FINAL_CSV, dtype=object) if FINAL_CSV.exists() else None
    total_literature = len(final_df) if final_df is not None else len(dataframe)
    recommend_ocr = int(final_df["to_ocr"].map(truthy).sum()) if final_df is not None else int(dataframe["to_ocr"].map(truthy).sum())

    log_df = pd.DataFrame(import_log)
    current_unmatched = set(log_df.loc[log_df["status"] == "unmatched", "source_pdf"].astype(str))
    previously_unmatched = previous.get("unmatched_pdfs", set())
    resolved_unmatched = previously_unmatched - current_unmatched
    still_unmatched = previously_unmatched & current_unmatched
    new_unmatched = current_unmatched - previously_unmatched

    matched_ids = set(log_df.loc[log_df["status"].isin(["imported", "updated"]), "article_id"].dropna().astype(str))
    net_new_ids = matched_ids - previous.get("previous_matched_ids", set()) - {
        aid for aid in previous_downloaded_ids if aid not in previous.get("library_import_ids", set())
    }
    # clearer: newly acquired = had no pdf before this run
    net_new_from_none = [aid for aid in newly_acquired_ids]

    summary_rows = [
        {"metric": "文献总数（摘要筛选最终保留）", "count": total_literature},
        {"metric": "建议进入全文/OCR（to_ocr=True）", "count": recommend_ocr},
        {"metric": "下载队列文献数（final_for_download）", "count": len(dataframe)},
        {"metric": "已拿到 PDF（本次更新后）", "count": int(has_pdf_mask.sum())},
        {"metric": "其中：Unpaywall 自动下载（保留）", "count": int((dataframe["download_source"] == "Unpaywall").sum())},
        {"metric": "其中：个人文库导入/更新", "count": int((dataframe["download_source"] == "personal_library_import").sum())},
        {"metric": "仍未拿到 PDF", "count": int((~has_pdf_mask).sum())},
        {"metric": "—— 与上次导入对比 ——", "count": ""},
        {"metric": "上次已拿到 PDF", "count": len(previous_downloaded_ids)},
        {"metric": "本次已拿到 PDF", "count": int(has_pdf_mask.sum())},
        {"metric": "净增 PDF 篇数", "count": int(has_pdf_mask.sum()) - len(previous_downloaded_ids)},
        {"metric": "个人文库 PDF 总数（本次）", "count": len(pdf_files)},
        {"metric": "文库 PDF 新导入", "count": imported},
        {"metric": "文库 PDF 覆盖更新", "count": updated},
        {"metric": "文库 PDF 仍未匹配", "count": int((log_df["status"] == "unmatched").sum())},
        {"metric": "上次未匹配、本次已成功匹配", "count": len(resolved_unmatched)},
        {"metric": "上次未匹配、本次仍未匹配", "count": len(still_unmatched)},
        {"metric": "本次新增未匹配 PDF", "count": len(new_unmatched)},
        {"metric": "文库 PDF 无效或非 PDF", "count": skipped_invalid},
    ]

    summary_df = pd.DataFrame(summary_rows)
    missing_df = dataframe.loc[~has_pdf_mask, ["article_id", "doi", "title", "year", "journal", "slr_abstract_decision", "download_error"]]
    new_imports_df = log_df[log_df["status"] == "imported"][["article_id", "title", "match_score", "source_pdf", "target_path"]]
    resolved_df = pd.DataFrame({"source_pdf": sorted(resolved_unmatched)})
    still_unmatched_df = pd.DataFrame({"source_pdf": sorted(still_unmatched)})

    summary_path = OUTPUT_DIR / "pdf_import_summary.csv"
    log_path = OUTPUT_DIR / "pdf_import_log.csv"
    missing_path = OUTPUT_DIR / "pdf_still_missing.csv"
    new_path = OUTPUT_DIR / "pdf_import_newly_acquired.csv"
    resolved_path = OUTPUT_DIR / "pdf_import_resolved_unmatched.csv"

    summary_df.to_csv(summary_path, index=False, encoding="utf-8-sig")
    log_df.to_csv(log_path, index=False, encoding="utf-8-sig")
    missing_df.to_csv(missing_path, index=False, encoding="utf-8-sig")
    new_imports_df.to_csv(new_path, index=False, encoding="utf-8-sig")
    resolved_df.to_csv(resolved_path, index=False, encoding="utf-8-sig")

    print(summary_df.to_string(index=False))
    print()
    print("Saved:", summary_path)
    print("Saved:", log_path)
    print("Saved:", missing_path)
    print("Saved:", new_path)
    print("Saved:", resolved_path)


if __name__ == "__main__":
    main()

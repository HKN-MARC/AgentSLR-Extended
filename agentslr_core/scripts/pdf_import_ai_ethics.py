from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from shutil import copy2
from typing import Dict, List, Tuple


@dataclass
class ImportResult:
    source_pdf: str
    copied_pdf: str
    renamed: bool
    reason: str


def list_pdfs_recursive(folder: Path) -> List[Path]:
    return sorted([p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf"])


def pick_non_conflicting_name(target_dir: Path, base_name: str) -> Tuple[str, bool, str]:
    target_name = f"{base_name}.pdf"
    target_path = target_dir / target_name
    if not target_path.exists():
        return target_name, False, "copied_as_is"

    n = 1
    while True:
        candidate = f"{base_name}__dup{n}.pdf"
        if not (target_dir / candidate).exists():
            return candidate, True, "name_conflict_renamed_to_dup"
        n += 1


def read_csv_rows(csv_path: Path) -> Tuple[List[Dict[str, str]], List[str]]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        fieldnames = reader.fieldnames or []
    return rows, fieldnames


def write_csv_rows(csv_path: Path, rows: List[Dict[str, str]], fieldnames: List[str]) -> None:
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def normalize_bool_text(value: str) -> str:
    lower = (value or "").strip().lower()
    if lower in {"true", "1", "yes", "y"}:
        return "True"
    return "False"


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    source_dir = Path(r"<path-to-your-downloaded-pdfs-folder>")
    target_dir = repo_root / "data/agentslr/harvests/ai_ethics/pdfs"
    master_csv = repo_root / "data/agentslr/harvests/ai_ethics/harvest_downloaded_pdfs_updated.csv"
    change_dir = repo_root / "data/agentslr/harvests/ai_ethics/change_requests"
    mapping_csv = change_dir / "pdf_import_mapping.csv"
    report_md = change_dir / "pdf_import_report.md"
    record_md = repo_root / "修改记录.md"

    target_dir.mkdir(parents=True, exist_ok=True)
    change_dir.mkdir(parents=True, exist_ok=True)

    source_pdfs = list_pdfs_recursive(source_dir)
    import_results: List[ImportResult] = []
    renamed_count = 0
    copied_count = 0

    for src in source_pdfs:
        base_name = src.stem
        chosen_name, renamed, reason = pick_non_conflicting_name(target_dir, base_name)
        dst = target_dir / chosen_name
        copy2(src, dst)
        copied_count += 1
        if renamed:
            renamed_count += 1
        import_results.append(
            ImportResult(
                source_pdf=str(src.resolve()),
                copied_pdf=f"data/agentslr/harvests/ai_ethics/pdfs/{chosen_name}",
                renamed=renamed,
                reason=reason,
            )
        )

    with mapping_csv.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["source_pdf", "copied_pdf", "renamed", "reason"])
        writer.writeheader()
        for item in import_results:
            writer.writerow(
                {
                    "source_pdf": item.source_pdf,
                    "copied_pdf": item.copied_pdf,
                    "renamed": str(item.renamed),
                    "reason": item.reason,
                }
            )

    rows, fieldnames = read_csv_rows(master_csv)
    pdf_name_to_relpath = {
        p.name: f"data/agentslr/harvests/ai_ethics/pdfs/{p.name}"
        for p in list_pdfs_recursive(target_dir)
    }

    downloaded_path_updates = 0
    for row in rows:
        article_id = (row.get("article_id") or "").strip()
        if not article_id:
            continue

        exact_name = f"{article_id}.pdf"
        matched_name = ""
        if exact_name in pdf_name_to_relpath:
            matched_name = exact_name
        else:
            prefix = f"{article_id}__dup"
            dup_candidates = [name for name in pdf_name_to_relpath if name.startswith(prefix) and name.endswith(".pdf")]
            if dup_candidates:
                dup_candidates.sort(key=lambda n: int(n.rsplit("__dup", 1)[1].rsplit(".pdf", 1)[0]))
                matched_name = dup_candidates[0]

        if not matched_name:
            continue

        new_relpath = pdf_name_to_relpath[matched_name]
        old_relpath = row.get("downloaded_path") or ""
        old_downloaded = normalize_bool_text(row.get("downloaded", "False"))

        row["downloaded"] = "True"
        row["downloaded_path"] = new_relpath

        if old_relpath != new_relpath or old_downloaded != "True":
            downloaded_path_updates += 1

    write_csv_rows(master_csv, rows, fieldnames)

    target_pdf_total = len(list_pdfs_recursive(target_dir))
    report_lines = [
        "# PDF Import Report",
        "",
        f"- Source PDF count: {len(source_pdfs)}",
        f"- Successfully copied count: {copied_count}",
        f"- Renamed due to conflicts: {renamed_count}",
        f"- Current target directory PDF total: {target_pdf_total}",
        f"- Master list downloaded_path newly added/updated: {downloaded_path_updates}",
        "",
        f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
    ]
    report_md.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    record_append = (
        f"- {now}：导入 downloaded_pdfs 全量 PDF 到 `data/agentslr/harvests/ai_ethics/pdfs`，"
        "同名冲突按 `__dupN` 重命名保留，不删除；并同步更新清单、生成映射与报告。\n"
    )
    with record_md.open("a", encoding="utf-8") as f:
        f.write(record_append)

    print(f"SOURCE_PDFS={len(source_pdfs)}")
    print(f"COPIED_COUNT={copied_count}")
    print(f"RENAMED_COUNT={renamed_count}")
    print(f"TARGET_TOTAL={target_pdf_total}")
    print(f"UPDATED_ROWS={downloaded_path_updates}")
    print(f"MAPPING_CSV={mapping_csv}")
    print(f"REPORT_MD={report_md}")
    print(f"MASTER_CSV={master_csv}")
    print(f"RECORD_MD={record_md}")


if __name__ == "__main__":
    main()

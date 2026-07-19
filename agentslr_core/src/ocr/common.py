# src/ocr/common.py
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

from src.screening.common import apply_sample, emit_log, save_csv, truthy_mask


OCR_COLUMNS = [
    "markdown_content",
    "markdown_path",
    "ocr_client",
    "ocr_model_name",
    "ocr_status",
    "ocr_error",
    "ocr_num_pages",
    "ocr_elapsed_seconds",
    "ocr_processed_at",
]

DOWNLOADED_FLAG_CANDIDATES = ["downloaded", "is_downloaded", "pdf_downloaded"]
PDF_PATH_CANDIDATES = [
    "downloaded_path",
    "downloaded_pdf_path",
    "pdf_path",
    "local_pdf_path",
    "download_path",
    "file_path",
]
SUCCESS_STATUSES = {"success", "skipped"}
INVALID_PATH_VALUES = {"", "nan", "none", "null"}
ARTICLE_ID_CANDIDATES = ["article_id", "id", "record_id"]
SCOPUS_EID_CANDIDATES = ["scopus_eid", "eid", "scopus_id"]


def first_existing_column(dataframe: pd.DataFrame, candidates: list[str]) -> str:
    for column in candidates:
        if column in dataframe.columns:
            return column
    raise KeyError(f"Missing required column. Tried: {candidates}")


def _read_csv_with_fallback(path: Path) -> pd.DataFrame:
    encodings = ["utf-8-sig", "utf-8", "gbk"]
    last_error: Exception | None = None
    for encoding in encodings:
        try:
            return pd.read_csv(path, encoding=encoding)
        except UnicodeDecodeError as error:
            last_error = error
    if last_error is not None:
        raise last_error
    return pd.read_csv(path)


def _clean_path_series(series: pd.Series) -> pd.Series:
    cleaned = series.fillna("").astype(str).str.strip()
    invalid_mask = cleaned.str.lower().isin(INVALID_PATH_VALUES)
    return cleaned.mask(invalid_mask, "")


def _normalize_token(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "", str(value or "")).upper()


def _extract_digits(value: str) -> str:
    return re.sub(r"[^0-9]+", "", str(value or ""))


def _build_pdf_stem_index(pdf_root: Path) -> dict[str, Path]:
    index: dict[str, Path] = {}
    if not pdf_root.exists():
        return index
    for file_path in pdf_root.rglob("*.pdf"):
        normalized = _normalize_token(file_path.stem)
        if normalized and normalized not in index:
            index[normalized] = file_path.resolve()
    return index


def _candidate_stem_tokens(row: pd.Series) -> list[str]:
    candidates: list[str] = []
    article_id = next((str(row.get(column, "")).strip() for column in ARTICLE_ID_CANDIDATES if column in row), "")
    if article_id:
        candidates.extend([article_id, f"{article_id}.pdf"])

    scopus_eid = next((str(row.get(column, "")).strip() for column in SCOPUS_EID_CANDIDATES if column in row), "")
    if scopus_eid:
        eid_digits = _extract_digits(scopus_eid)
        candidates.extend(
            [
                scopus_eid,
                scopus_eid.replace("2-s2.0-", ""),
                eid_digits,
                f"SCOPUS{eid_digits}",
                f"SCOPUS_ID_{eid_digits}",
                f"SCOPUSID{eid_digits}",
            ]
        )

    return [token for token in candidates if token]


def _resolve_missing_paths_from_pdf_index(
    dataframe: pd.DataFrame,
    pdf_path_column: str,
    pdf_root: Path,
) -> pd.DataFrame:
    output = dataframe.copy()
    stem_index = _build_pdf_stem_index(pdf_root)
    if not stem_index:
        return output

    missing_mask = _clean_path_series(output[pdf_path_column]) == ""
    if not missing_mask.any():
        return output

    for idx in output.index[missing_mask]:
        row = output.loc[idx]
        for candidate in _candidate_stem_tokens(row):
            normalized = _normalize_token(candidate)
            if normalized in stem_index:
                output.at[idx, pdf_path_column] = str(stem_index[normalized])
                break
    return output


def build_pdf_path_series(dataframe: pd.DataFrame) -> pd.Series:
    available_columns = [
        column for column in PDF_PATH_CANDIDATES if column in dataframe.columns
    ]
    if not available_columns:
        raise KeyError(f"Missing required column. Tried: {PDF_PATH_CANDIDATES}")

    merged = pd.Series("", index=dataframe.index, dtype="object")
    for column in available_columns:
        candidate = _clean_path_series(dataframe[column])
        missing_mask = merged == ""
        merged = merged.where(~missing_mask, candidate)

    # Fallback for screening outputs that carry article IDs but no persisted PDF path.
    article_id_column = next(
        (column for column in ARTICLE_ID_CANDIDATES if column in dataframe.columns),
        None,
    )
    if article_id_column is not None:
        article_ids = _clean_path_series(dataframe[article_id_column])
        article_pdf_names = article_ids.apply(
            lambda value: f"{value}.pdf" if value else ""
        )
        missing_mask = merged == ""
        merged = merged.where(~missing_mask, article_pdf_names)
    return merged


def ensure_ocr_columns(
    dataframe: pd.DataFrame,
    client_name: str,
    model_name: str,
) -> pd.DataFrame:
    output = dataframe.copy()
    for column in OCR_COLUMNS:
        if column not in output.columns:
            output[column] = None
    output["markdown_content"] = output["markdown_content"].fillna("")
    output["ocr_client"] = client_name
    output["ocr_model_name"] = model_name
    return output


def has_successful_ocr(row: pd.Series) -> bool:
    status = str(row.get("ocr_status", "") or "").strip().lower()
    markdown_path = str(row.get("markdown_path", "") or "").strip()
    return status in SUCCESS_STATUSES and bool(markdown_path) and Path(markdown_path).exists()


def read_markdown(markdown_path: str | Path) -> str:
    return Path(markdown_path).read_text(encoding="utf-8", errors="ignore")


def resolve_pdf_path(pdf_value: str, config, input_path: Path) -> Path:
    pdf_path = Path(str(pdf_value).strip()).expanduser()
    def path_variants(path_obj: Path) -> list[Path]:
        if path_obj.suffix.lower() == ".pdf":
            return [path_obj]
        return [path_obj, path_obj.with_suffix(".pdf")]

    if pdf_path.is_absolute():
        for variant in path_variants(pdf_path):
            if variant.exists():
                return variant

    if pdf_path.is_absolute():
        basename_variants = path_variants(Path(pdf_path.name))
        fallback_candidates = [
            config.pdf_dir / basename
            for basename in basename_variants
        ] + [
            config.harvest_root / basename
            for basename in basename_variants
        ] + [
            input_path.parent / basename
            for basename in basename_variants
        ] + [
            Path.cwd() / basename
            for basename in basename_variants
        ]
        for candidate in fallback_candidates:
            if candidate.exists():
                return candidate.resolve()
        return pdf_path

    relative_variants = path_variants(pdf_path)
    basename_variants = path_variants(Path(pdf_path.name))
    candidates = []
    for variant in relative_variants:
        candidates.extend(
            [
                config.pdf_dir / variant,
                config.harvest_root / variant,
                input_path.parent / variant,
                Path.cwd() / variant,
            ]
        )
    for basename in basename_variants:
        candidates.append(config.pdf_dir / basename)

    for candidate in candidates:
        if candidate.exists():
            return candidate.resolve()
    return (config.harvest_root / relative_variants[0]).resolve()


def expand_ocr_devices(device_value: str | None, gpu_prefix: str = "cuda") -> list[str]:
    normalized = str(device_value or "").strip()
    if not normalized or normalized.lower() == "auto":
        try:
            import torch

            if torch.cuda.is_available():
                devices = []
                for index in range(torch.cuda.device_count()):
                    try:
                        free_bytes, total_bytes = torch.cuda.mem_get_info(index)
                        used_ratio = 1.0 - (free_bytes / total_bytes)
                        if used_ratio <= 0.25:
                            devices.append(f"{gpu_prefix}:{index}")
                    except Exception:
                        devices.append(f"{gpu_prefix}:{index}")
                if devices:
                    return devices
                return [f"{gpu_prefix}:{index}" for index in range(torch.cuda.device_count())]
        except Exception:
            pass
        return ["cpu"]

    devices = [item.strip() for item in normalized.split(",") if item.strip()]
    return devices or ["cpu"]


def load_ocr_input_dataframe(config, logger: Any = None) -> tuple[Path, pd.DataFrame, str]:
    input_path = config.resolve_ocr_input_path()
    if not input_path.exists():
        raise FileNotFoundError(f"OCR input not found: {input_path}")

    emit_log(logger, "info", f"Loading OCR input from: {input_path}")
    dataframe = _read_csv_with_fallback(input_path)
    pdf_path_column = "_ocr_pdf_path"
    dataframe[pdf_path_column] = build_pdf_path_series(dataframe)
    dataframe = _resolve_missing_paths_from_pdf_index(
        dataframe,
        pdf_path_column,
        config.pdf_dir,
    )
    pdf_mask = dataframe[pdf_path_column] != ""

    if config.ocr_input_source == "abstract_screening":
        if "to_ocr" not in dataframe.columns:
            raise ValueError(
                "OCR input from abstract screening requires a 'to_ocr' column."
            )
        source_mask = truthy_mask(dataframe["to_ocr"])
        emit_log(
            logger,
            "info",
            f"Filtered to {int((source_mask & pdf_mask).sum())} abstract-screening rows marked for OCR.",
        )
    else:
        downloaded_column = first_existing_column(
            dataframe,
            DOWNLOADED_FLAG_CANDIDATES,
        )
        downloaded_mask = truthy_mask(dataframe[downloaded_column])
        # Allow manually-added local PDFs to be processed even if "downloaded" was never backfilled.
        source_mask = downloaded_mask | pdf_mask
        emit_log(
            logger,
            "info",
            (
                f"Filtered to {int((source_mask & pdf_mask).sum())} OCR rows "
                f"(downloaded=True or resolvable local PDF path)."
            ),
        )

    dataframe = dataframe.loc[source_mask & pdf_mask].copy()
    if len(dataframe) == 0:
        raise ValueError("No PDFs available for OCR after filtering the selected input source.")

    dataframe[pdf_path_column] = dataframe[pdf_path_column].apply(
        lambda value: str(resolve_pdf_path(value, config, input_path))
    )
    existing_pdf_mask = dataframe[pdf_path_column].apply(lambda value: Path(value).exists())
    existing_pdf_count = int(existing_pdf_mask.sum())
    emit_log(
        logger,
        "info",
        f"Resolved {existing_pdf_count}/{len(dataframe)} OCR rows to existing local PDF files.",
    )
    dataframe = dataframe.loc[existing_pdf_mask].copy()
    if len(dataframe) == 0:
        raise ValueError(
            "No local PDF files found after resolving OCR paths. "
            "Please sync your pdfs directory or update downloaded_path/pdf_path columns."
        )

    dataframe = apply_sample(
        dataframe,
        getattr(config, "sample_size", None),
        getattr(config, "sample_seed", 7),
        logger=logger,
        label="OCR rows",
    )
    return input_path, dataframe, pdf_path_column


def persist_ocr_output(dataframe: pd.DataFrame, config, logger: Any = None) -> None:
    save_csv(dataframe, config.articles_with_markdown_path)
    emit_log(
        logger,
        "info",
        f"OCR output saved to: {config.articles_with_markdown_path}",
    )

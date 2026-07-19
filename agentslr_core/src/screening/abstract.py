# src/screening/abstract.py
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd
from tqdm import tqdm
import re

from src.screening.common import (
    ABSTRACT_SCREENING_COLUMNS,
    apply_sample,
    build_model,
    build_reviewer_model,
    emit_log,
    get_max_tokens_kwargs,
    get_reviewer_max_tokens_kwargs,
    save_csv,
    truthy_mask,
    update_rows_by_index,
)
from src.screening.prompts import get_prompt


def parse_decision(response: str) -> str:
    matches = re.findall(
        r"<decision>\s*(include|exclude|unclear)\s*</decision>",
        str(response),
        re.IGNORECASE,
    )
    if len(matches) == 1:
        return matches[0].upper()
    return "UNCLEAR"


CORE_CONCEPT_TERMS = [
    "ai governance",
    "algorithmic governance",
    "risk assessment",
    "ethical assessment",
    "ethics assessment",
    "ai assurance",
    "algorithmic audit",
    "algorithmic impact assessment",
    "responsible ai",
    "trustworthy ai",
]

FRAMEWORK_TOOL_TERMS = [
    "framework",
    "model",
    "indicator",
    "metric",
    "taxonomy",
    "typology",
    "risk classification",
    "risk grading",
    "assessment tool",
    "checklist",
    "toolkit",
    "maturity model",
]

MULTI_MODEL_ABSTRACT_COLUMNS = [
    "slr_abstract_consensus_status",
    "needs_human_review",
    "manual_review_reason",
    "high_priority_review",
    "abstract_reviewer_count",
]


def _reviewer_column(reviewer_id: str, suffix: str) -> str:
    return f"{reviewer_id}_abstract_{suffix}"


def _has_high_relevance_terms(row: pd.Series) -> bool:
    haystack = " ".join(
        str(row.get(column) or "")
        for column in ["title", "abstract", "keywords", "author_keywords"]
        if column in row.index
    ).lower()
    return any(term in haystack for term in CORE_CONCEPT_TERMS) and any(
        term in haystack for term in FRAMEWORK_TOOL_TERMS
    )


def adjudicate_abstract_decisions(decisions: list[str], high_relevance: bool) -> tuple[str, str, bool, str]:
    normalized = [str(decision or "UNCLEAR").upper() for decision in decisions]
    if not normalized:
        return "UNCLEAR", "missing_model_outputs", True, "No reviewer outputs were available."

    if all(decision == "INCLUDE" for decision in normalized):
        return "INCLUDE", "unanimous_include", False, "All reviewers recommended inclusion."

    if all(decision == "EXCLUDE" for decision in normalized):
        if high_relevance:
            return (
                "UNCLEAR",
                "unanimous_exclude_high_relevance",
                True,
                "All reviewers excluded, but title/abstract contains both core governance and framework/tool terms.",
            )
        return "EXCLUDE", "unanimous_exclude", False, "All reviewers recommended exclusion."

    if any(decision == "UNCLEAR" for decision in normalized):
        return (
            "UNCLEAR",
            "uncertain_reviewer",
            True,
            "At least one reviewer returned UNCLEAR; manual review is required.",
        )

    return (
        "UNCLEAR",
        "conflicting_reviewers",
        True,
        "Reviewer decisions disagree; manual review is required.",
    )


def _load_input_dataframe(config, logger=None) -> tuple[Path, pd.DataFrame]:
    input_path = config.resolve_abstract_screening_input_path()
    if not input_path.exists():
        raise FileNotFoundError(f"Abstract screening input not found: {input_path}")

    emit_log(logger, "info", f"Loading abstract screening input from: {input_path}")
    return input_path, pd.read_csv(input_path)


def _filter_candidate_rows(
    dataframe: pd.DataFrame,
    config,
    input_path: Path,
    logger=None,
) -> pd.DataFrame:
    if "downloaded" not in dataframe.columns:
        return dataframe.copy()

    downloaded_mask = truthy_mask(dataframe["downloaded"])
    if input_path == config.harvest_metadata_path or config.article_doc_status == "metadata":
        emit_log(logger, "info", f"Screening {len(dataframe)} metadata rows without download filtering")
        return dataframe.copy()

    if downloaded_mask.any():
        filtered = dataframe.loc[downloaded_mask].copy()
        emit_log(logger, "info", f"Filtered to {len(filtered)} downloaded rows for abstract screening")
        return filtered

    emit_log(logger, "info", "No downloaded rows found; screening all available rows")
    return dataframe.copy()


def _run_multi_model_abstract_screening(
    config,
    logger,
    input_dataframe: pd.DataFrame,
    screening_dataframe: pd.DataFrame,
    user_prompts: list[str],
    run_id: str,
    trace_dir: Path | None,
) -> int:
    reviewers = config.abstract_screening_reviewers
    reviewer_columns = []
    for reviewer in reviewers:
        reviewer_id = reviewer["id"]
        reviewer_columns.extend(
            [
                _reviewer_column(reviewer_id, "model"),
                _reviewer_column(reviewer_id, "response"),
                _reviewer_column(reviewer_id, "decision"),
                _reviewer_column(reviewer_id, "timestamp"),
            ]
        )

    output_columns = [
        *ABSTRACT_SCREENING_COLUMNS,
        *MULTI_MODEL_ABSTRACT_COLUMNS,
        *reviewer_columns,
    ]
    for column in output_columns:
        if column not in screening_dataframe.columns:
            screening_dataframe[column] = None
    screening_dataframe["to_ocr"] = False
    screening_dataframe["needs_human_review"] = False
    screening_dataframe["high_priority_review"] = False
    screening_dataframe["abstract_reviewer_count"] = len(reviewers)

    def persist_outputs() -> None:
        if "markdown_content" in input_dataframe.columns:
            reduced_dataframe = screening_dataframe.drop(columns=["markdown_content"], errors="ignore")
            save_csv(reduced_dataframe, config.abstract_screening_path)

            updated_markdown_dataframe = update_rows_by_index(
                input_dataframe,
                screening_dataframe,
                ["markdown_content", *output_columns],
            )
            save_csv(updated_markdown_dataframe, config.articles_with_markdown_path)
        else:
            save_csv(screening_dataframe, config.abstract_screening_path)

    emit_log(
        logger,
        "info",
        (
            "Running multi-model abstract screening with reviewers: "
            + ", ".join(f"{r['id']}={r['model_name']}" for r in reviewers)
        ),
    )

    batch_size = getattr(config, "abstract_screening_batch_size", 64)
    concurrency = getattr(config, "abstract_screening_concurrency", 8)

    for reviewer in reviewers:
        reviewer_id = reviewer["id"]
        reviewer_trace_dir = trace_dir / reviewer_id if trace_dir else None
        model = build_reviewer_model(
            config,
            reviewer,
            trace_dir=str(reviewer_trace_dir) if reviewer_trace_dir else None,
        )
        emit_log(logger, "info", f"Screening with reviewer '{reviewer_id}' ({reviewer['model_name']})")

        for start in tqdm(
            range(0, len(user_prompts), batch_size),
            desc=f"Screening papers ({reviewer_id})",
        ):
            batch_prompts = user_prompts[start : start + batch_size]
            batch_indices = screening_dataframe.index[start : start + batch_size]

            trace_ids = None
            if config.save_traces:
                trace_ids = [f"abstract_{reviewer_id}_{run_id}_{idx}" for idx in batch_indices]

            batch_responses = model.generate_many(
                batch_prompts,
                concurrency=concurrency,
                reasoning_effort=reviewer.get("reasoning_effort", config.reasoning_effort),
                trace_ids=trace_ids,
                **get_reviewer_max_tokens_kwargs(reviewer),
            )

            for i, response in enumerate(batch_responses):
                idx = batch_indices[i]
                current_timestamp = dt.datetime.now().isoformat()
                screening_dataframe.at[idx, _reviewer_column(reviewer_id, "model")] = reviewer["model_name"]
                screening_dataframe.at[idx, _reviewer_column(reviewer_id, "response")] = response
                screening_dataframe.at[idx, _reviewer_column(reviewer_id, "decision")] = parse_decision(response)
                screening_dataframe.at[idx, _reviewer_column(reviewer_id, "timestamp")] = current_timestamp

            persist_outputs()

    for idx, row in screening_dataframe.iterrows():
        decisions = [
            row.get(_reviewer_column(reviewer["id"], "decision"))
            for reviewer in reviewers
        ]
        high_relevance = _has_high_relevance_terms(row)
        final_decision, consensus_status, needs_review, review_reason = adjudicate_abstract_decisions(
            decisions,
            high_relevance,
        )
        decision_summary = "; ".join(
            f"{reviewer['id']}={row.get(_reviewer_column(reviewer['id'], 'decision')) or 'UNCLEAR'}"
            for reviewer in reviewers
        )
        screening_dataframe.at[idx, "slr_abstract_response"] = decision_summary
        screening_dataframe.at[idx, "slr_abstract_decision"] = final_decision
        screening_dataframe.at[idx, "slr_abstract_consensus_status"] = consensus_status
        screening_dataframe.at[idx, "needs_human_review"] = needs_review
        screening_dataframe.at[idx, "manual_review_reason"] = review_reason
        screening_dataframe.at[idx, "high_priority_review"] = high_relevance
        screening_dataframe.at[idx, "to_ocr"] = final_decision != "EXCLUDE"
        screening_dataframe.at[idx, "screening_timestamp"] = dt.datetime.now().isoformat()

    persist_outputs()

    included_dataframe = screening_dataframe[screening_dataframe["to_ocr"] == True]
    needs_review_count = int((screening_dataframe["needs_human_review"] == True).sum())
    emit_log(logger, "info", f"Included or retained for review/OCR: {len(included_dataframe)} papers")
    emit_log(logger, "info", f"Manual review queue: {needs_review_count} papers")
    emit_log(
        logger,
        "info",
        (
            f"Multi-model abstract screening summary: total={len(screening_dataframe)} "
            f"retained={len(included_dataframe)} manual_review={needs_review_count}"
        ),
    )
    return 0


def run_abstract_screening(config, logger=None) -> int:
    input_path, input_dataframe = _load_input_dataframe(config, logger)
    screening_dataframe = _filter_candidate_rows(input_dataframe, config, input_path, logger)
    screening_dataframe = apply_sample(
        screening_dataframe,
        config.sample_size,
        config.sample_seed,
        logger=logger,
        label="abstract-screening rows",
    )

    emit_log(logger, "info", f"Screening {len(screening_dataframe)} papers")

    user_prompt_template = get_prompt(
        stage="abstract_screening",
        topic=config.topic,
        config=config,
    )

    titles = screening_dataframe["title"].fillna("").tolist()
    abstracts = screening_dataframe["abstract"].fillna("").tolist()
    user_prompts = [
        user_prompt_template.format(title=title, abstract=abstract)
        for title, abstract in zip(titles, abstracts)
    ]

    start_time = dt.datetime.now()
    run_id = start_time.strftime("%Y-%m-%d_%H-%M-%S")

    trace_dir = None
    if config.save_traces:
        trace_dir = Path(config.log_dir) / f"abstract_screening_dumps_{run_id}"
        emit_log(logger, "info", f"Reasoning traces will be saved to: {trace_dir}")

    if config.abstract_screening_mode == "multi_model":
        emit_log(logger, "info", f"Results will be saved to: {config.abstract_screening_path}")
        emit_log(logger, "info", f"Run ID: {run_id}")
        return _run_multi_model_abstract_screening(
            config,
            logger,
            input_dataframe,
            screening_dataframe,
            user_prompts,
            run_id,
            trace_dir,
        )

    model = build_model(
        config,
        trace_dir=str(trace_dir) if trace_dir else None,
    )

    for column in ABSTRACT_SCREENING_COLUMNS:
        if column not in screening_dataframe.columns:
            screening_dataframe[column] = None
    screening_dataframe["to_ocr"] = False

    emit_log(logger, "info", f"Results will be saved to: {config.abstract_screening_path}")
    emit_log(logger, "info", f"Run ID: {run_id}")

    batch_size = getattr(config, "abstract_screening_batch_size", 64)
    concurrency = getattr(config, "abstract_screening_concurrency", 8)

    def persist_outputs() -> None:
        if "markdown_content" in input_dataframe.columns:
            reduced_dataframe = screening_dataframe.drop(columns=["markdown_content"], errors="ignore")
            save_csv(reduced_dataframe, config.abstract_screening_path)

            updated_markdown_dataframe = update_rows_by_index(
                input_dataframe,
                screening_dataframe,
                ["markdown_content", *ABSTRACT_SCREENING_COLUMNS],
            )
            save_csv(updated_markdown_dataframe, config.articles_with_markdown_path)
        else:
            save_csv(screening_dataframe, config.abstract_screening_path)

    for start in tqdm(range(0, len(user_prompts), batch_size), desc="Screening papers"):
        batch_prompts = user_prompts[start : start + batch_size]
        batch_indices = screening_dataframe.index[start : start + batch_size]

        trace_ids = None
        if config.save_traces:
            trace_ids = [f"abstract_{run_id}_{idx}" for idx in batch_indices]

        batch_responses = model.generate_many(
            batch_prompts,
            concurrency=concurrency,
            **get_max_tokens_kwargs(config),
        )

        for i, response in enumerate(batch_responses):
            idx = batch_indices[i]
            current_timestamp = dt.datetime.now().isoformat()
            screening_dataframe.at[idx, "slr_abstract_response"] = response
            screening_dataframe.at[idx, "slr_abstract_decision"] = parse_decision(response)
            screening_dataframe.at[idx, "to_ocr"] = (
                screening_dataframe.at[idx, "slr_abstract_decision"] == "INCLUDE"
            )
            screening_dataframe.at[idx, "screening_timestamp"] = current_timestamp

        persist_outputs()

    included_dataframe = screening_dataframe[screening_dataframe["to_ocr"] == True]

    if "markdown_content" in input_dataframe.columns:
        emit_log(
            logger,
            "info",
            f"Updated markdown CSV with abstract decisions: {config.articles_with_markdown_path}",
        )

    emit_log(logger, "info", f"Included {len(included_dataframe)} papers for full-text review")
    emit_log(
        logger,
        "info",
        (
            f"Abstract screening summary: total={len(screening_dataframe)} "
            f"included={len(included_dataframe)} excluded={len(screening_dataframe) - len(included_dataframe)}"
        ),
    )
    return 0

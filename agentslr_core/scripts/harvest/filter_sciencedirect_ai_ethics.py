from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd


AI_TERMS = [
    r"artificial intelligence",
    r"\bAI system",
    r"\bAI model",
    r"AI[- ]based",
    r"artificial intelligence system",
    r"algorithmic system",
    r"algorithmic decision",
    r"automated decision[- ]making",
    r"machine learning",
    r"deep learning",
    r"generative AI",
    r"foundation model",
    r"large language model",
    r"\bLLMs?\b",
]

GOVERNANCE_TERMS = [
    r"AI governance",
    r"artificial intelligence governance",
    r"algorithmic governance",
    r"responsible AI",
    r"trustworthy AI",
    r"AI assurance",
    r"artificial intelligence assurance",
    r"algorithmic audit",
    r"AI audit",
    r"artificial intelligence audit",
    r"algorithmic impact assessment",
    r"AI impact assessment",
    r"artificial intelligence impact assessment",
    r"automated decision[- ]making impact assessment",
    r"AI risk assessment",
    r"artificial intelligence risk assessment",
    r"algorithmic risk assessment",
    r"risk assessment of artificial intelligence",
    r"risk assessment of AI",
    r"risk assessment of algorithmic system",
    r"risk assessment of automated decision[- ]making",
    r"AI risk management",
    r"artificial intelligence risk management",
    r"algorithmic risk management",
]

FRAMEWORK_TERMS = [
    r"governance framework",
    r"risk framework",
    r"risk assessment framework",
    r"assessment framework",
    r"assurance framework",
    r"audit framework",
    r"impact assessment framework",
    r"evaluation framework",
    r"risk model",
    r"risk assessment model",
    r"assessment model",
    r"risk taxonom",
    r"risk typolog",
    r"risk indicator",
    r"assessment indicator",
    r"governance indicator",
    r"risk metric",
    r"assessment metric",
    r"governance metric",
    r"\bchecklists?\b",
    r"\btoolkits?\b",
    r"assessment tool",
    r"risk assessment tool",
    r"impact assessment tool",
    r"audit tool",
    r"risk classification",
    r"risk grading",
    r"risk scoring",
    r"risk rating",
    r"risk matrix",
    r"maturity model",
    r"operationali[sz]ation",
]


def compile_terms(terms: list[str]) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{term})" for term in terms), flags=re.IGNORECASE)


AI_PATTERN = compile_terms(AI_TERMS)
GOVERNANCE_PATTERN = compile_terms(GOVERNANCE_TERMS)
FRAMEWORK_PATTERN = compile_terms(FRAMEWORK_TERMS)


def row_text(row: pd.Series) -> str:
    title = "" if pd.isna(row.get("title")) else str(row.get("title"))
    abstract = "" if pd.isna(row.get("abstract")) else str(row.get("abstract"))
    return f"{title}\n{abstract}"


def classify_row(row: pd.Series) -> tuple[bool, str]:
    text = row_text(row)
    matched = {
        "ai": bool(AI_PATTERN.search(text)),
        "governance": bool(GOVERNANCE_PATTERN.search(text)),
        "framework": bool(FRAMEWORK_PATTERN.search(text)),
    }
    keep = all(matched.values())
    missing = [name for name, is_present in matched.items() if not is_present]
    return keep, "" if keep else ";".join(missing)


def default_output_path(input_path: Path) -> Path:
    return input_path.with_name(f"{input_path.stem}_title_abstract_filtered.csv")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Filter ScienceDirect harvest results using title+abstract concept blocks "
            "that approximate the original AI ethics search strategy."
        )
    )
    parser.add_argument("input_csv", help="ScienceDirect harvest CSV to filter.")
    parser.add_argument(
        "--output-csv",
        default=None,
        help="Filtered output CSV. Defaults to <input>_title_abstract_filtered.csv.",
    )
    parser.add_argument(
        "--rejected-csv",
        default=None,
        help="Optional CSV containing rows rejected by the title+abstract filter.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    input_path = Path(args.input_csv)
    output_path = Path(args.output_csv) if args.output_csv else default_output_path(input_path)
    rejected_path = Path(args.rejected_csv) if args.rejected_csv else None

    dataframe = pd.read_csv(input_path, dtype=object)
    decisions = dataframe.apply(classify_row, axis=1, result_type="expand")
    dataframe["sd_title_abstract_filter_keep"] = decisions[0]
    dataframe["sd_title_abstract_filter_missing"] = decisions[1]

    kept = dataframe[dataframe["sd_title_abstract_filter_keep"] == True].copy()
    rejected = dataframe[dataframe["sd_title_abstract_filter_keep"] != True].copy()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    kept.to_csv(output_path, index=False)
    if rejected_path is not None:
        rejected_path.parent.mkdir(parents=True, exist_ok=True)
        rejected.to_csv(rejected_path, index=False)

    print(f"Input rows: {len(dataframe)}")
    print(f"Kept rows: {len(kept)}")
    print(f"Rejected rows: {len(rejected)}")
    print(f"Filtered CSV: {output_path}")
    if rejected_path is not None:
        print(f"Rejected CSV: {rejected_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

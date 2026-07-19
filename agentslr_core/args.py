import argparse
import os


def add_core_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--stage",
        choices=[
            "harvest",
            "run_all",
            "abstract_screen",
            "ocr",
            "convert_pdfs_to_md",
            "fulltext_screen",
            "data_extraction",
            "data_extraction_parameters",
            "data_extraction_models",
            "data_extraction_outbreaks",
            "write_up",
            "write_up_parameters",
            "write_up_models",
            "write_up_outbreaks",
        ],
        default="harvest",
    )
    parser.add_argument(
        "--topic",
        required=True,
        help=(
            "Review topic identifier (lowercase, underscores allowed). "
            "Must match a key in src/harvest/queries/scopus.toml."
        ),
    )
    parser.add_argument("--data-dir", default="data/agentslr")
    parser.add_argument("--resume-from", default="harvest")
    parser.add_argument("--ocr-python-bin", default=os.environ.get("OCR_PYTHON_BIN"))


def add_harvest_flow_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--harvest-mode",
        choices=["full", "metadata_only", "download_only"],
        default="full",
    )
    parser.add_argument("--metadata-input", default=None)
    parser.add_argument("--harvest-metadata-filename", default="harvest_metadata.csv")
    parser.add_argument(
        "--harvest-downloaded-pdfs-filename",
        default="harvest_downloaded_pdfs.csv",
    )
    parser.add_argument("--harvest-progress-filename", default="metadata_progress.csv")
    parser.add_argument("--pdf-dirname", default="pdfs")


def add_harvest_source_args(parser: argparse.ArgumentParser) -> None:
    # --- record limits ---
    parser.add_argument("--scopus-max", type=int, default=50000)
    parser.add_argument("--wos-max", type=int, default=50000)
    parser.add_argument("--sciencedirect-max", type=int, default=6000)

    # --- page/batch sizes ---
    parser.add_argument("--scopus-per-page", type=int, default=25,
                        help="Results per Scopus API page (max 25 without Institutional token).")
    parser.add_argument("--wos-per-page", type=int, default=50,
                        help="Results per WoS API page (max 50 for standard plan).")
    parser.add_argument("--sciencedirect-per-page", type=int, default=25,
                        help="Results per ScienceDirect API page (max 25 by default).")

    # --- rate limits ---
    parser.add_argument("--scopus-rps", type=float, default=6.0,
                        help="Scopus API requests per second (default Elsevier quota: 6/s).")
    parser.add_argument("--wos-rps", type=float, default=2.0,
                        help="Web of Science API requests per second.")
    parser.add_argument("--sciencedirect-rps", type=float, default=6.0,
                        help="ScienceDirect API requests per second (shares Elsevier quota).")
    parser.add_argument(
        "--sciencedirect-retrieve-abstracts",
        action=argparse.BooleanOptionalAction,
        default=True,
        help=(
            "For ScienceDirect records with empty search-result abstracts, "
            "call the Article Retrieval API by DOI/PII to try to fill abstracts."
        ),
    )
    parser.add_argument(
        "--sciencedirect-article-timeout",
        type=float,
        default=10.0,
        help="Read timeout in seconds for each ScienceDirect Article Retrieval request.",
    )
    parser.add_argument(
        "--sciencedirect-date",
        default="2016-2026",
        help=(
            "ScienceDirect Search API date range parameter, e.g. 2016-2026. "
            "Use an empty string to omit the date filter."
        ),
    )

    # --- API keys (can also be set in config.json) ---
    parser.add_argument(
        "--scopus-api-key",
        default=os.environ.get("SCOPUS_API_KEY"),
        help="Elsevier API key – used for both Scopus and ScienceDirect.",
    )
    parser.add_argument(
        "--wos-api-key",
        default=os.environ.get("WOS_API_KEY"),
        help="Clarivate Web of Science API key.",
    )

    # --- source toggles ---
    parser.add_argument(
        "--use-scopus",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    parser.add_argument(
        "--use-wos",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    parser.add_argument(
        "--use-sciencedirect",
        action=argparse.BooleanOptionalAction,
        default=True,
    )

    # --- PDF download ---
    parser.add_argument("--progress-every", type=int, default=50)
    parser.add_argument("--article-downloading-workers", type=int, default=8)
    parser.add_argument(
        "--unpaywall-email",
        default=os.environ.get("UNPAYWALL_EMAIL"),
        help="Email address for the Unpaywall API (required for PDF fallback).",
    )


def add_screening_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--screening-input", default=None)
    parser.add_argument("--client-dir-name", default="oss")
    parser.add_argument(
        "--article-doc-status",
        choices=["metadata", "download", "ocr_markdown"],
        default="metadata",
    )
    parser.add_argument(
        "--ocr-first",
        action=argparse.BooleanOptionalAction,
        default=False,
    )
    parser.add_argument(
        "--fulltext-screening-mode",
        choices=["direct_fulltext", "on_slr_abstracts", "on_perg_abstracts"],
        default="direct_fulltext",
    )
    parser.add_argument(
        "--articles-with-markdown-filename",
        default="articles_with_markdown.csv",
    )
    parser.add_argument(
        "--abstract-screening-filename",
        default="abstract_screening.csv",
    )
    parser.add_argument(
        "--abstract-screening-mode",
        choices=["single_model", "multi_model"],
        default=None,
        help=(
            "Use one model for abstract screening, or run independent reviewer "
            "models configured in config.json under abstract_screening_reviewers."
        ),
    )
    parser.add_argument(
        "--fulltext-screening-filename",
        default="fulltext_screening.csv",
    )
    # Screening criteria files (leave blank to use default placeholder text)
    parser.add_argument(
        "--inclusion-criteria-file",
        default=None,
        help="Path to a Markdown file containing the inclusion criteria for this review.",
    )
    parser.add_argument(
        "--exclusion-criteria-file",
        default=None,
        help="Path to a Markdown file containing the exclusion criteria for this review.",
    )
    parser.add_argument(
        "--model-name",
        default=os.environ.get("OPENAI_MODEL", "openai/gpt-oss-120b"),
    )
    parser.add_argument("--config-json", default="config.json")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("OPENAI_BASE_URL", "http://localhost:6767/v1"),
    )
    parser.add_argument("--api-key", default=os.environ.get("OPENAI_API_KEY", "6767"))
    parser.add_argument(
        "--responses-api",
        action=argparse.BooleanOptionalAction,
        default=False,
    )
    parser.add_argument(
        "--use-system-prompt",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    parser.add_argument(
        "--save-traces",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    parser.add_argument(
        "--hit-async",
        action=argparse.BooleanOptionalAction,
        default=False,
    )
    parser.add_argument(
        "--reasoning-effort",
        choices=["low", "medium", "high"],
        default="high",
    )
    parser.add_argument("--max-completion-tokens", type=int, default=65536)
    parser.add_argument("--abstract-screening-batch-size", type=int, default=64)
    parser.add_argument("--abstract-screening-concurrency", type=int, default=8)
    parser.add_argument("--fulltext-screening-batch-size", type=int, default=32)
    parser.add_argument("--fulltext-screening-concurrency", type=int, default=6)
    parser.add_argument("--sample-size", type=int, default=None)
    parser.add_argument("--sample-seed", type=int, default=7)
    parser.add_argument(
        "--direct-full-text",
        action=argparse.BooleanOptionalAction,
        default=False,
    )


def add_ocr_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--ocr-client",
        choices=["mistral", "glm", "paddle"],
        default="mistral",
    )
    parser.add_argument(
        "--ocr-input-source",
        choices=[
            "abstract_screening",
            "harvest_downloaded_pdfs",
            "client",
            "global",
        ],
        default="abstract_screening",
    )
    parser.add_argument("--ocr-input", default=None)
    parser.add_argument("--ocr-markdown-dirname", default="markdown")
    parser.add_argument("--ocr-model-name", default=None)
    parser.add_argument("--ocr-workers", type=int, default=10)
    parser.add_argument(
        "--ocr-skip-existing",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    parser.add_argument("--mistral-api-key", default=os.environ.get("MISTRAL_API_KEY"))

    parser.add_argument("--ocr-device", default="auto")
    parser.add_argument("--ocr-dtype", default="bfloat16")
    parser.add_argument("--ocr-pdf-scale", type=float, default=2.0)
    parser.add_argument("--ocr-page-batch-size", type=int, default=8)
    parser.add_argument("--ocr-max-new-tokens", type=int, default=8192)

    parser.add_argument("--paddle-batch-size", type=int, default=4)
    parser.add_argument(
        "--paddle-backend",
        choices=["local", "vllm-server"],
        default="local",
    )
    parser.add_argument("--paddle-pipeline-version", default="v1.5")
    parser.add_argument("--paddle-vllm-url", default="http://localhost:8000/v1")
    parser.add_argument("--paddle-vllm-python-bin", default=None)
    parser.add_argument(
        "--paddle-vl-model-name",
        default="PaddleOCR-VL-0.9B",
    )
    parser.add_argument("--paddle-vl-rec-max-concurrency", type=int, default=32)
    parser.add_argument(
        "--paddle-use-queues",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    parser.add_argument(
        "--paddle-enable-hpi",
        action=argparse.BooleanOptionalAction,
        default=False,
    )
    parser.add_argument("--paddle-precision", default="fp16")
    parser.add_argument(
        "--paddle-use-tensorrt",
        action=argparse.BooleanOptionalAction,
        default=False,
    )
    parser.add_argument(
        "--paddle-start-vllm-server",
        action=argparse.BooleanOptionalAction,
        default=False,
    )
    parser.add_argument("--paddle-gpu-memory-utilization", type=float, default=0.8)
    parser.add_argument("--paddle-max-num-seqs", type=int, default=128)
    parser.add_argument("--paddle-max-num-batched-tokens", type=int, default=16384)
    parser.add_argument("--paddle-serve-script", default=None)


def add_extraction_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--port", type=int, default=6767)
    parser.add_argument(
        "--data-extraction-parameters-filename",
        default="data_extraction_parameters.jsonl",
    )
    parser.add_argument(
        "--data-extraction-models-filename",
        default="data_extraction_models.csv",
    )
    parser.add_argument(
        "--data-extraction-outbreaks-filename",
        default="data_extraction_outbreaks.csv",
    )
    parser.add_argument(
        "--data-value-extraction-enabled-bool",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    parser.add_argument(
        "--data-extraction-provenance-enabled",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    parser.add_argument(
        "--use-guided-json",
        action=argparse.BooleanOptionalAction,
        default=False,
    )
    parser.add_argument("--parameter-classes", nargs="+", default=["all"])
    parser.add_argument("--run-id", default="")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--data-extraction-concurrency", type=int, default=4)
    parser.add_argument(
        "--perg-subset",
        action=argparse.BooleanOptionalAction,
        default=False,
    )


def add_report_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--report-dirname", default="report")
    parser.add_argument("--report-model-name", default=None)
    parser.add_argument("--report-base-url", default=None)
    parser.add_argument("--report-api-key", default=None)
    parser.add_argument(
        "--report-responses-api",
        action=argparse.BooleanOptionalAction,
        default=None,
    )
    parser.add_argument(
        "--report-reasoning-effort",
        choices=["low", "medium", "high"],
        default=None,
    )
    parser.add_argument("--report-max-completion-tokens", type=int, default=None)
    parser.add_argument(
        "--writeup-mode",
        choices=["raw", "llm", "both"],
        default="both",
    )
    parser.add_argument("--writeup-refinement-iterations", type=int, default=5)
    parser.add_argument(
        "--writeup-refinement-dirname",
        default="llm_refinement",
    )


def add_logging_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="AgentSLR – automated systematic literature review pipeline."
    )
    add_core_args(parser)
    add_harvest_flow_args(parser)
    add_harvest_source_args(parser)
    add_screening_args(parser)
    add_ocr_args(parser)
    add_extraction_args(parser)
    add_report_args(parser)
    add_logging_args(parser)
    return parser.parse_args(argv)

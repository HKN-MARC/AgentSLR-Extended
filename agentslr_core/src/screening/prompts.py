# src/screening/prompts.py
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

# Optional display-name overrides: map topic key → human-readable label used
# in prompts.  Add entries here when the normalized topic key differs from
# the natural name you want the LLM to see.  If a key is absent the
# normalized topic string is used as-is.
TOPIC_DISPLAY_NAMES: dict[str, str] = {
    "ai_ethics": "AI Risk Governance and Ethical Assessment Frameworks",
}

TEMPLATE_DIR = Path(__file__).with_name("prompt_templates")
CRITERIA_DIR = Path(__file__).with_name("criteria")

_MISSING_CRITERIA_PLACEHOLDER = (
    "*(No criteria file provided. "
    "Supply --inclusion-criteria-file / --exclusion-criteria-file or add a "
    "file under src/screening/criteria/. See criteria/README.md.)*"
)


@lru_cache(maxsize=None)
def _load_template(filename: str) -> str:
    return (TEMPLATE_DIR / filename).read_text(encoding="utf-8")


def _load_criteria_text(filepath: Path | None, topic: str, kind: str) -> str:
    """Load criteria text from an explicit file, a per-topic default, or a placeholder."""
    if filepath is not None and filepath.exists():
        return filepath.read_text(encoding="utf-8").strip()

    auto_path = CRITERIA_DIR / f"{topic}_{kind}.md"
    if auto_path.exists():
        return auto_path.read_text(encoding="utf-8").strip()

    return _MISSING_CRITERIA_PLACEHOLDER


def get_topic_display_name(topic: str) -> str:
    """Return the human-readable label for *topic*, falling back to the topic key itself."""
    return TOPIC_DISPLAY_NAMES.get(topic, topic)


def get_study_objectives(topic_display_name: str) -> str:
    template = _load_template("study_objectives.md")
    return template.replace("__TOPIC_NAME__", topic_display_name)


def get_abstract_screen_prompt(
    topic_display_name: str,
    inclusion_criteria: str,
    exclusion_criteria: str,
) -> str:
    template = _load_template("abstract_screening.md")
    return (
        template
        .replace("__TOPIC_NAME__", topic_display_name)
        .replace("__STUDY_OBJECTIVES__", get_study_objectives(topic_display_name))
        .replace("__INCLUSION_CRITERIA__", inclusion_criteria)
        .replace("__EXCLUSION_CRITERIA__", exclusion_criteria)
    )


def get_fulltext_screen_prompt(
    topic_display_name: str,
    inclusion_criteria: str,
    exclusion_criteria: str,
) -> str:
    template = _load_template("fulltext_screening.md")
    return (
        template
        .replace("__TOPIC_NAME__", topic_display_name)
        .replace("__STUDY_OBJECTIVES__", get_study_objectives(topic_display_name))
        .replace("__INCLUSION_CRITERIA__", inclusion_criteria)
        .replace("__EXCLUSION_CRITERIA__", exclusion_criteria)
    )


def get_prompt(stage: str, topic: str, config=None) -> str:
    """Return a fully-rendered prompt template for *stage*.

    Parameters
    ----------
    stage:
        ``"abstract_screening"`` or ``"fulltext_review"``.
    topic:
        Normalized topic key (e.g. ``"my_review"``).
    config:
        Optional Config object.  When provided, ``config.inclusion_criteria_file``
        and ``config.exclusion_criteria_file`` are used to load criteria text.
    """
    if stage not in {"abstract_screening", "fulltext_review"}:
        raise ValueError(f"No prompt template for stage '{stage}'")

    topic_display_name = get_topic_display_name(topic)

    inclusion_file = getattr(config, "inclusion_criteria_file", None)
    exclusion_file = getattr(config, "exclusion_criteria_file", None)

    inclusion_criteria = _load_criteria_text(inclusion_file, topic, "inclusion")
    exclusion_criteria = _load_criteria_text(exclusion_file, topic, "exclusion")

    if stage == "abstract_screening":
        return get_abstract_screen_prompt(topic_display_name, inclusion_criteria, exclusion_criteria)
    return get_fulltext_screen_prompt(topic_display_name, inclusion_criteria, exclusion_criteria)

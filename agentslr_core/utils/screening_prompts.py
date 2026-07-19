# utils/screening_prompts.py
#
# Utility wrappers for generating study-objective text.
# Topic display names are configured in src/screening/prompts.TOPIC_DISPLAY_NAMES.

from src.screening.prompts import get_topic_display_name, get_study_objectives


def get_study_objectives_for_topic(topic: str) -> str:
    """Return the study-objectives block for *topic*, ready for prompt injection."""
    return get_study_objectives(get_topic_display_name(topic))

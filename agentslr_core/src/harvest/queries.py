# src/harvest/queries.py

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import tomllib


QUERIES_DIR = Path(__file__).with_name("queries")


@lru_cache(maxsize=None)
def load_query_table(filename: str, table_name: str) -> dict[str, str]:
    path = QUERIES_DIR / filename
    with path.open("rb") as handle:
        data = tomllib.load(handle)
    return data[table_name]


def normalize_topic_name(name: str) -> str:
    """Lowercase, strip whitespace, replace spaces with underscores for use as a TOML key."""
    return name.strip().lower().replace(" ", "_")


def get_queries_for_topic(topic: str) -> dict[str, str]:
    """Return per-database query strings for the given topic.

    Each query string is loaded from the corresponding TOML file under
    src/harvest/queries/. Add your boolean query strings there before running.
    Raises ValueError if no entry exists for the topic in scopus.toml.
    """
    normalized = normalize_topic_name(topic)

    scopus = load_query_table("scopus.toml", "TOPIC_QUERIES_SCOPUS")
    wos = load_query_table("wos.toml", "TOPIC_QUERIES_WOS")
    sciencedirect = load_query_table("sciencedirect.toml", "TOPIC_QUERIES_SCIENCEDIRECT")

    if normalized not in scopus:
        raise ValueError(
            f"No Scopus query found for topic '{normalized}'. "
            f"Add an entry to src/harvest/queries/scopus.toml (and optionally wos.toml / "
            f"sciencedirect.toml) with key '{normalized}'."
        )

    return {
        "scopus": scopus[normalized],
        "wos": wos.get(normalized, scopus[normalized]),
        "sciencedirect": sciencedirect.get(normalized, scopus[normalized]),
    }

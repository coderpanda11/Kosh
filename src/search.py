"""Database-backed search helpers. Filesystem is never walked for queries."""

from __future__ import annotations

from database import Database
from models import SearchPage, SearchQuery

# User-visible search methods. Keys are stored in settings.json.
SEARCH_MODES: tuple[tuple[str, str], ...] = (
    ("all", "Names, tags & contents"),
    ("names", "Names & paths"),
    ("names_tags", "Names & tags"),
    ("contents", "File contents"),
)

SEARCH_HINTS = {
    "all": "Search names, tags, and file contents",
    "names": "Search file and folder names",
    "names_tags": "Search names, tags, and descriptions",
    "contents": "Search inside indexed text files",
}


def mode_label(key: str) -> str:
    for item_key, label in SEARCH_MODES:
        if item_key == key:
            return label
    return SEARCH_MODES[0][1]


def mode_key(label: str) -> str:
    for item_key, item_label in SEARCH_MODES:
        if item_label == label:
            return item_key
    return "all"


def search(db: Database, query: SearchQuery) -> SearchPage:
    return db.search(query)

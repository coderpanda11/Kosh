"""Database-backed search helpers. Filesystem is never walked for queries."""

from __future__ import annotations

from database import Database
from models import SearchPage, SearchQuery


def search(db: Database, query: SearchQuery) -> SearchPage:
    return db.search(query)

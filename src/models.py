"""Dataclasses mapping SQLite rows to application objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class Registration:
    id: int
    path: str
    path_key: str
    kind: str
    category_id: int | None
    category_name: str | None
    description: str | None
    created_at: int
    updated_at: int
    last_scan_id: int | None
    is_available: bool
    entry_count: int = 0


@dataclass(slots=True)
class Entry:
    id: int
    path: str
    path_key: str
    name: str
    parent_path: str | None
    kind: str
    extension: str
    size_bytes: int | None
    mtime: int | None
    last_indexed_at: int
    is_available: bool
    category_id: int | None = None
    category_name: str | None = None
    description: str | None = None
    is_favorite: bool = False
    tags: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Category:
    id: int
    name: str
    created_at: int
    entry_count: int = 0


@dataclass(slots=True)
class ScanRecord:
    id: int
    registration_id: int | None
    generation: int
    started_at: int
    finished_at: int | None
    status: str
    files_seen: int
    folders_seen: int
    errors: int
    message: str | None
    registration_path: str | None = None


@dataclass(slots=True)
class DashboardStats:
    files: int = 0
    folders: int = 0
    registrations: int = 0
    favorites: int = 0
    unavailable: int = 0
    last_scan_at: int | None = None
    last_scan_status: str | None = None


@dataclass(slots=True)
class SearchQuery:
    text: str = ""
    mode: str = "all"  # names | names_tags | contents | all
    kind: str | None = None  # 'file' | 'folder' | None
    extension: str | None = None
    category_id: int | None = None
    tag: str | None = None
    description: str | None = None
    favorites_only: bool = False
    availability: str | None = None  # 'available' | 'unavailable' | None
    path_contains: str | None = None
    sort: str = "name"
    descending: bool = False
    limit: int = 200
    offset: int = 0


@dataclass(slots=True)
class SearchPage:
    rows: list[Entry]
    total: int
    offset: int
    limit: int


@dataclass(slots=True)
class FsItem:
    """Filesystem snapshot produced by the scanner (not yet a DB row)."""

    path: str
    path_key: str
    name: str
    parent_path: str | None
    kind: str
    extension: str
    size_bytes: int | None
    mtime: int | None


def row_get(row: Any, key: str, default: Any = None) -> Any:
    try:
        value = row[key]
    except (KeyError, IndexError):
        return default
    return default if value is None else value

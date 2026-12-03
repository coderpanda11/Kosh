"""SQLite catalog: schema, migrations, and data access.

Each thread must call :meth:`Database.connect` for its own connection.
Foreign keys are enforced. Writes used by the scanner are batched by the caller.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from config import DEFAULT_CATEGORIES, RECENT_ACCESS_LIMIT, SCHEMA_VERSION
from content import extract_text, fts_match_query
from models import (
    Category,
    DashboardStats,
    Entry,
    Registration,
    ScanRecord,
    SearchPage,
    SearchQuery,
)
from utils import like_escape, normalize_path_key, now_ts, parse_tags

SORT_COLUMNS = {
    "name": "e.name_lower",
    "size": "e.size_bytes",
    "type": "e.extension",
    "mtime": "e.mtime",
    "indexed": "e.last_indexed_at",
}


def _connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(
        str(db_path),
        timeout=30.0,
        isolation_level=None,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA temp_store = MEMORY")
    return conn


SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL COLLATE NOCASE UNIQUE
);

CREATE TABLE IF NOT EXISTS registrations (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL,
    path_key TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL CHECK (kind IN ('file', 'folder')),
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    description TEXT,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    last_scan_id INTEGER,
    is_available INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL,
    path_key TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    name_lower TEXT NOT NULL,
    parent_path TEXT,
    kind TEXT NOT NULL CHECK (kind IN ('file', 'folder')),
    extension TEXT NOT NULL DEFAULT '',
    size_bytes INTEGER,
    mtime INTEGER,
    last_indexed_at INTEGER NOT NULL,
    last_seen_generation INTEGER,
    is_available INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS entry_registrations (
    entry_id INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    registration_id INTEGER NOT NULL REFERENCES registrations(id) ON DELETE CASCADE,
    PRIMARY KEY (entry_id, registration_id)
);

CREATE TABLE IF NOT EXISTS entry_user_data (
    entry_id INTEGER PRIMARY KEY REFERENCES entries(id) ON DELETE CASCADE,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    description TEXT,
    is_favorite INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS entry_tags (
    entry_id INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (entry_id, tag_id)
);

CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY,
    registration_id INTEGER REFERENCES registrations(id) ON DELETE SET NULL,
    generation INTEGER NOT NULL,
    started_at INTEGER NOT NULL,
    finished_at INTEGER,
    status TEXT NOT NULL CHECK (status IN ('running', 'completed', 'cancelled', 'failed')),
    files_seen INTEGER NOT NULL DEFAULT 0,
    folders_seen INTEGER NOT NULL DEFAULT 0,
    errors INTEGER NOT NULL DEFAULT 0,
    message TEXT
);

CREATE TABLE IF NOT EXISTS recent_access (
    id INTEGER PRIMARY KEY,
    entry_id INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    accessed_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS backup_history (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    size_bytes INTEGER,
    note TEXT
);

CREATE INDEX IF NOT EXISTS idx_entries_name_lower ON entries(name_lower);
CREATE INDEX IF NOT EXISTS idx_entries_extension ON entries(extension);
CREATE INDEX IF NOT EXISTS idx_entries_kind ON entries(kind);
CREATE INDEX IF NOT EXISTS idx_entries_mtime ON entries(mtime);
CREATE INDEX IF NOT EXISTS idx_entries_size ON entries(size_bytes);
CREATE INDEX IF NOT EXISTS idx_entries_indexed ON entries(last_indexed_at);
CREATE INDEX IF NOT EXISTS idx_entries_available ON entries(is_available);
CREATE INDEX IF NOT EXISTS idx_entries_parent ON entries(parent_path);
CREATE INDEX IF NOT EXISTS idx_er_registration ON entry_registrations(registration_id);
CREATE INDEX IF NOT EXISTS idx_user_favorite ON entry_user_data(is_favorite);
CREATE INDEX IF NOT EXISTS idx_recent_accessed ON recent_access(accessed_at DESC);
CREATE INDEX IF NOT EXISTS idx_scans_started ON scans(started_at DESC);
"""

SCHEMA_V2 = """
CREATE TABLE IF NOT EXISTS entry_content (
    entry_id INTEGER PRIMARY KEY REFERENCES entries(id) ON DELETE CASCADE,
    body TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'skip',
    source_mtime INTEGER,
    source_size INTEGER,
    extracted_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_content_status ON entry_content(status);
"""


class Database:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.conn = _connect(self.db_path)
        self.has_fts = False
        self.migrate()

    def reconnect(self) -> None:
        try:
            self.conn.close()
        except sqlite3.Error:
            pass
        self.conn = _connect(self.db_path)
        self.has_fts = self._fts_available()

    def close(self) -> None:
        try:
            self.conn.close()
        except sqlite3.Error:
            pass

    def migrate(self) -> None:
        # executescript issues its own COMMIT; seed data uses a separate transaction.
        self.conn.executescript(SCHEMA_V1)
        row = self.conn.execute(
            "SELECT MAX(version) AS v FROM schema_migrations"
        ).fetchone()
        current = row["v"] if row and row["v"] is not None else 0
        if current < 1:
            ts = now_ts()
            self.conn.execute("BEGIN")
            try:
                self.conn.execute(
                    "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                    (1, ts),
                )
                for name in DEFAULT_CATEGORIES:
                    self.conn.execute(
                        "INSERT OR IGNORE INTO categories(name, created_at) VALUES (?, ?)",
                        (name, ts),
                    )
                self.conn.execute("COMMIT")
                current = 1
            except Exception:
                self.rollback()
                raise
        if current < 2:
            self._migrate_v2()
        self.has_fts = self._fts_available()

    def _migrate_v2(self) -> None:
        self.conn.executescript(SCHEMA_V2)
        self._enable_fts()
        self.conn.execute(
            "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)",
            (SCHEMA_VERSION, now_ts()),
        )

    def _enable_fts(self) -> bool:
        try:
            self.conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS entry_fts USING fts5(
                    body,
                    content='entry_content',
                    content_rowid='entry_id',
                    tokenize='unicode61'
                )
                """
            )
            return True
        except sqlite3.OperationalError:
            return False

    def _fts_available(self) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type IN ('table', 'view') AND name = 'entry_fts'"
        ).fetchone()
        return row is not None

    def _fts_delete(self, entry_id: int) -> None:
        if not self.has_fts:
            return
        try:
            self.conn.execute("DELETE FROM entry_fts WHERE rowid = ?", (entry_id,))
        except sqlite3.Error:
            pass

    def begin(self) -> None:
        self.conn.execute("BEGIN")

    def commit(self) -> None:
        self.conn.execute("COMMIT")

    def rollback(self) -> None:
        try:
            self.conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def integrity_ok(self) -> tuple[bool, str]:
        row = self.conn.execute("PRAGMA integrity_check").fetchone()
        message = row[0] if row else "unknown"
        return message == "ok", str(message)

    # --- categories ---

    def list_categories(self) -> list[Category]:
        rows = self.conn.execute(
            """
            SELECT c.id, c.name, c.created_at,
                   (SELECT COUNT(*) FROM entry_user_data u WHERE u.category_id = c.id)
                   + (SELECT COUNT(*) FROM registrations r WHERE r.category_id = c.id)
                   AS entry_count
            FROM categories c
            ORDER BY c.name COLLATE NOCASE
            """
        ).fetchall()
        return [
            Category(
                id=r["id"],
                name=r["name"],
                created_at=r["created_at"],
                entry_count=r["entry_count"],
            )
            for r in rows
        ]

    def add_category(self, name: str) -> int:
        name = name.strip()
        if not name:
            raise ValueError("Category name is required.")
        try:
            cur = self.conn.execute(
                "INSERT INTO categories(name, created_at) VALUES (?, ?)",
                (name, now_ts()),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("A category with that name already exists.") from exc
        return int(cur.lastrowid)

    def rename_category(self, category_id: int, name: str) -> None:
        name = name.strip()
        if not name:
            raise ValueError("Category name is required.")
        self.conn.execute(
            "UPDATE categories SET name = ? WHERE id = ?",
            (name, category_id),
        )

    def delete_category(self, category_id: int) -> None:
        # ON DELETE SET NULL on FKs — filesystem content is never touched.
        self.conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))

    def get_category_by_name(self, name: str) -> Category | None:
        row = self.conn.execute(
            "SELECT id, name, created_at FROM categories WHERE name = ?",
            (name,),
        ).fetchone()
        if not row:
            return None
        return Category(id=row["id"], name=row["name"], created_at=row["created_at"])

    # --- registrations ---

    def get_registration_by_key(self, path_key: str) -> Registration | None:
        row = self.conn.execute(
            """
            SELECT r.*, c.name AS category_name
            FROM registrations r
            LEFT JOIN categories c ON c.id = r.category_id
            WHERE r.path_key = ?
            """,
            (path_key,),
        ).fetchone()
        return self._reg_from_row(row) if row else None

    def get_registration(self, registration_id: int) -> Registration | None:
        row = self.conn.execute(
            """
            SELECT r.*, c.name AS category_name,
                   (SELECT COUNT(*) FROM entry_registrations er
                    WHERE er.registration_id = r.id) AS entry_count
            FROM registrations r
            LEFT JOIN categories c ON c.id = r.category_id
            WHERE r.id = ?
            """,
            (registration_id,),
        ).fetchone()
        return self._reg_from_row(row) if row else None

    def list_registrations(self) -> list[Registration]:
        rows = self.conn.execute(
            """
            SELECT r.*, c.name AS category_name,
                   (SELECT COUNT(*) FROM entry_registrations er
                    WHERE er.registration_id = r.id) AS entry_count
            FROM registrations r
            LEFT JOIN categories c ON c.id = r.category_id
            ORDER BY r.path COLLATE NOCASE
            """
        ).fetchall()
        return [self._reg_from_row(r) for r in rows]

    def add_registration(
        self,
        path: str,
        path_key: str,
        kind: str,
        category_id: int | None,
        description: str | None,
    ) -> int:
        ts = now_ts()
        try:
            cur = self.conn.execute(
                """
                INSERT INTO registrations(
                    path, path_key, kind, category_id, description,
                    created_at, updated_at, is_available
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (path, path_key, kind, category_id, description, ts, ts),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("That location is already registered.") from exc
        return int(cur.lastrowid)

    def update_registration(
        self,
        registration_id: int,
        category_id: int | None,
        description: str | None,
    ) -> None:
        self.conn.execute(
            """
            UPDATE registrations
            SET category_id = ?, description = ?, updated_at = ?
            WHERE id = ?
            """,
            (category_id, description, now_ts(), registration_id),
        )

    def set_registration_available(self, registration_id: int, available: bool) -> None:
        self.conn.execute(
            "UPDATE registrations SET is_available = ?, updated_at = ? WHERE id = ?",
            (1 if available else 0, now_ts(), registration_id),
        )

    def set_registration_last_scan(self, registration_id: int, scan_id: int) -> None:
        self.conn.execute(
            "UPDATE registrations SET last_scan_id = ?, updated_at = ? WHERE id = ?",
            (scan_id, now_ts(), registration_id),
        )

    def delete_registration(self, registration_id: int) -> int:
        """Unlink registration. Delete entries that have no remaining links.

        Never touches the filesystem.
        """
        self.conn.execute("BEGIN")
        try:
            orphan_ids = [
                r["entry_id"]
                for r in self.conn.execute(
                    """
                    SELECT er.entry_id
                    FROM entry_registrations er
                    WHERE er.registration_id = ?
                      AND NOT EXISTS (
                          SELECT 1 FROM entry_registrations other
                          WHERE other.entry_id = er.entry_id
                            AND other.registration_id != ?
                      )
                    """,
                    (registration_id, registration_id),
                ).fetchall()
            ]
            self.conn.execute(
                "DELETE FROM registrations WHERE id = ?",
                (registration_id,),
            )
            deleted = 0
            if orphan_ids:
                for eid in orphan_ids:
                    self._fts_delete(eid)
                placeholders = ",".join("?" * len(orphan_ids))
                self.conn.execute(
                    f"DELETE FROM entries WHERE id IN ({placeholders})",
                    orphan_ids,
                )
                deleted = len(orphan_ids)
            self.conn.execute("COMMIT")
            return deleted
        except Exception:
            self.rollback()
            raise

    def _reg_from_row(self, row: sqlite3.Row) -> Registration:
        keys = row.keys()
        return Registration(
            id=row["id"],
            path=row["path"],
            path_key=row["path_key"],
            kind=row["kind"],
            category_id=row["category_id"],
            category_name=row["category_name"] if "category_name" in keys else None,
            description=row["description"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            last_scan_id=row["last_scan_id"],
            is_available=bool(row["is_available"]),
            entry_count=row["entry_count"] if "entry_count" in keys else 0,
        )

    # --- entries ---

    def get_entry_id_by_key(self, path_key: str) -> int | None:
        row = self.conn.execute(
            "SELECT id FROM entries WHERE path_key = ?",
            (path_key,),
        ).fetchone()
        return int(row["id"]) if row else None

    def get_entry(self, entry_id: int) -> Entry | None:
        row = self.conn.execute(
            """
            SELECT e.*, u.category_id, u.description, u.is_favorite,
                   c.name AS category_name
            FROM entries e
            LEFT JOIN entry_user_data u ON u.entry_id = e.id
            LEFT JOIN categories c ON c.id = u.category_id
            WHERE e.id = ?
            """,
            (entry_id,),
        ).fetchone()
        if not row:
            return None
        entry = self._entry_from_row(row)
        entry.tags = self.get_entry_tags(entry_id)
        return entry

    def get_entry_by_key(self, path_key: str) -> Entry | None:
        row = self.conn.execute(
            "SELECT id FROM entries WHERE path_key = ?",
            (path_key,),
        ).fetchone()
        if not row:
            return None
        return self.get_entry(int(row["id"]))

    def upsert_entry(
        self,
        path: str,
        path_key: str,
        name: str,
        parent_path: str | None,
        kind: str,
        extension: str,
        size_bytes: int | None,
        mtime: int | None,
        generation: int,
        indexed_at: int,
    ) -> int:
        existing = self.get_entry_id_by_key(path_key)
        if existing is None:
            cur = self.conn.execute(
                """
                INSERT INTO entries(
                    path, path_key, name, name_lower, parent_path, kind,
                    extension, size_bytes, mtime, last_indexed_at,
                    last_seen_generation, is_available
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    path,
                    path_key,
                    name,
                    name.casefold(),
                    parent_path,
                    kind,
                    extension,
                    size_bytes,
                    mtime,
                    indexed_at,
                    generation,
                ),
            )
            return int(cur.lastrowid)
        self.conn.execute(
            """
            UPDATE entries SET
                path = ?, name = ?, name_lower = ?, parent_path = ?,
                kind = ?, extension = ?, size_bytes = ?, mtime = ?,
                last_indexed_at = ?, last_seen_generation = ?, is_available = 1
            WHERE id = ?
            """,
            (
                path,
                name,
                name.casefold(),
                parent_path,
                kind,
                extension,
                size_bytes,
                mtime,
                indexed_at,
                generation,
                existing,
            ),
        )
        return existing

    def link_entry_registration(self, entry_id: int, registration_id: int) -> None:
        self.conn.execute(
            """
            INSERT OR IGNORE INTO entry_registrations(entry_id, registration_id)
            VALUES (?, ?)
            """,
            (entry_id, registration_id),
        )

    def mark_unseen_unavailable(self, registration_id: int, generation: int) -> int:
        cur = self.conn.execute(
            """
            UPDATE entries
            SET is_available = 0
            WHERE id IN (
                SELECT entry_id FROM entry_registrations WHERE registration_id = ?
            )
            AND (last_seen_generation IS NULL OR last_seen_generation < ?)
            """,
            (registration_id, generation),
        )
        return cur.rowcount

    def update_entry_user_data(
        self,
        entry_id: int,
        category_id: int | None,
        description: str | None,
        is_favorite: bool | None = None,
    ) -> None:
        row = self.conn.execute(
            "SELECT category_id, description, is_favorite FROM entry_user_data WHERE entry_id = ?",
            (entry_id,),
        ).fetchone()
        if row:
            fav = row["is_favorite"] if is_favorite is None else (1 if is_favorite else 0)
            self.conn.execute(
                """
                UPDATE entry_user_data
                SET category_id = ?, description = ?, is_favorite = ?
                WHERE entry_id = ?
                """,
                (category_id, description, fav, entry_id),
            )
        else:
            self.conn.execute(
                """
                INSERT INTO entry_user_data(entry_id, category_id, description, is_favorite)
                VALUES (?, ?, ?, ?)
                """,
                (
                    entry_id,
                    category_id,
                    description,
                    1 if is_favorite else 0,
                ),
            )

    def set_favorite(self, entry_id: int, favorite: bool) -> None:
        row = self.conn.execute(
            "SELECT 1 FROM entry_user_data WHERE entry_id = ?",
            (entry_id,),
        ).fetchone()
        if row:
            self.conn.execute(
                "UPDATE entry_user_data SET is_favorite = ? WHERE entry_id = ?",
                (1 if favorite else 0, entry_id),
            )
        else:
            self.conn.execute(
                """
                INSERT INTO entry_user_data(entry_id, is_favorite)
                VALUES (?, ?)
                """,
                (entry_id, 1 if favorite else 0),
            )

    def is_favorite(self, entry_id: int) -> bool:
        row = self.conn.execute(
            "SELECT is_favorite FROM entry_user_data WHERE entry_id = ?",
            (entry_id,),
        ).fetchone()
        return bool(row["is_favorite"]) if row else False

    def get_or_create_tag(self, name: str) -> int:
        name = name.strip()
        row = self.conn.execute(
            "SELECT id FROM tags WHERE name = ? COLLATE NOCASE",
            (name,),
        ).fetchone()
        if row:
            return int(row["id"])
        cur = self.conn.execute("INSERT INTO tags(name) VALUES (?)", (name,))
        return int(cur.lastrowid)

    def set_entry_tags(self, entry_id: int, tags: Iterable[str]) -> None:
        self.conn.execute("DELETE FROM entry_tags WHERE entry_id = ?", (entry_id,))
        for tag in tags:
            tag_id = self.get_or_create_tag(tag)
            self.conn.execute(
                "INSERT OR IGNORE INTO entry_tags(entry_id, tag_id) VALUES (?, ?)",
                (entry_id, tag_id),
            )

    def get_entry_tags(self, entry_id: int) -> list[str]:
        rows = self.conn.execute(
            """
            SELECT t.name FROM tags t
            JOIN entry_tags et ON et.tag_id = t.id
            WHERE et.entry_id = ?
            ORDER BY t.name COLLATE NOCASE
            """,
            (entry_id,),
        ).fetchall()
        return [r["name"] for r in rows]

    def apply_tags_text(self, entry_id: int, raw: str) -> None:
        self.set_entry_tags(entry_id, parse_tags(raw))

    def delete_entry(self, entry_id: int) -> None:
        """Remove from catalog only. Never touches the filesystem."""
        self._fts_delete(entry_id)
        self.conn.execute("DELETE FROM entries WHERE id = ?", (entry_id,))

    def index_file_content(
        self,
        entry_id: int,
        path: str,
        size_bytes: int | None,
        mtime: int | None,
        extension: str = "",
    ) -> None:
        row = self.conn.execute(
            """
            SELECT source_mtime, source_size FROM entry_content WHERE entry_id = ?
            """,
            (entry_id,),
        ).fetchone()
        if (
            row is not None
            and row["source_mtime"] == mtime
            and row["source_size"] == size_bytes
        ):
            return
        body, status = extract_text(path, size_bytes, extension)
        self.upsert_content(entry_id, body, status, mtime, size_bytes)

    def upsert_content(
        self,
        entry_id: int,
        body: str,
        status: str,
        mtime: int | None,
        size_bytes: int | None,
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO entry_content(
                entry_id, body, status, source_mtime, source_size, extracted_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(entry_id) DO UPDATE SET
                body = excluded.body,
                status = excluded.status,
                source_mtime = excluded.source_mtime,
                source_size = excluded.source_size,
                extracted_at = excluded.extracted_at
            """,
            (entry_id, body, status, mtime, size_bytes, now_ts()),
        )
        if not self.has_fts:
            return
        self._fts_delete(entry_id)
        if body and status == "ok":
            try:
                self.conn.execute(
                    "INSERT INTO entry_fts(rowid, body) VALUES (?, ?)",
                    (entry_id, body),
                )
            except sqlite3.Error:
                pass

    def remove_from_catalog(self, entry_ids: list[int]) -> int:
        """Drop one or more items from Kosh only.

        If an item is a registered root, the registration is removed too so a
        later rescan of that location does not come back. Nested files under a
        still-registered parent can reappear on rescan. Original files stay.
        """
        unique: list[int] = []
        seen: set[int] = set()
        for eid in entry_ids:
            if eid in seen:
                continue
            seen.add(eid)
            unique.append(eid)
        registration_ids: list[int] = []
        nested_ids: list[int] = []
        for eid in unique:
            entry = self.get_entry(eid)
            if not entry:
                continue
            reg = self.get_registration_by_key(entry.path_key)
            if reg:
                registration_ids.append(reg.id)
            else:
                nested_ids.append(eid)
        removed = 0
        for reg_id in dict.fromkeys(registration_ids):
            self.delete_registration(reg_id)
            removed += 1
        for eid in nested_ids:
            if self.get_entry(eid) is None:
                continue
            self.delete_entry(eid)
            removed += 1
        return removed

    def _entry_from_row(self, row: sqlite3.Row) -> Entry:
        keys = row.keys()
        return Entry(
            id=row["id"],
            path=row["path"],
            path_key=row["path_key"],
            name=row["name"],
            parent_path=row["parent_path"],
            kind=row["kind"],
            extension=row["extension"],
            size_bytes=row["size_bytes"],
            mtime=row["mtime"],
            last_indexed_at=row["last_indexed_at"],
            is_available=bool(row["is_available"]),
            category_id=row["category_id"] if "category_id" in keys else None,
            category_name=row["category_name"] if "category_name" in keys else None,
            description=row["description"] if "description" in keys else None,
            is_favorite=bool(row["is_favorite"]) if "is_favorite" in keys else False,
        )

    # --- search ---

    def search(self, query: SearchQuery) -> SearchPage:
        where: list[str] = []
        params: list[Any] = []

        text = (query.text or "").strip()
        if text:
            clause, text_params = self._text_clause(query.mode, text)
            where.append(clause)
            params.extend(text_params)

        if query.path_contains:
            pattern = f"%{like_escape(query.path_contains.casefold())}%"
            where.append("LOWER(e.path) LIKE ? ESCAPE '\\'")
            params.append(pattern)

        if query.kind in ("file", "folder"):
            where.append("e.kind = ?")
            params.append(query.kind)

        if query.extension:
            ext = query.extension.lower()
            if not ext.startswith("."):
                ext = "." + ext
            where.append("e.extension = ?")
            params.append(ext)

        if query.category_id is not None:
            where.append("u.category_id = ?")
            params.append(query.category_id)

        if query.tag:
            where.append(
                """EXISTS (
                    SELECT 1 FROM entry_tags et
                    JOIN tags t ON t.id = et.tag_id
                    WHERE et.entry_id = e.id AND t.name = ? COLLATE NOCASE
                )"""
            )
            params.append(query.tag)

        if query.description:
            pattern = f"%{like_escape(query.description.casefold())}%"
            where.append("LOWER(IFNULL(u.description, '')) LIKE ? ESCAPE '\\'")
            params.append(pattern)

        if query.favorites_only:
            where.append("IFNULL(u.is_favorite, 0) = 1")

        if query.availability == "available":
            where.append("e.is_available = 1")
        elif query.availability == "unavailable":
            where.append("e.is_available = 0")

        clause = (" WHERE " + " AND ".join(where)) if where else ""
        sort_expr = SORT_COLUMNS.get(query.sort, "e.name_lower")
        direction = "DESC" if query.descending else "ASC"
        # NULL sizes/mtimes last regardless of direction
        order = f"{sort_expr} IS NULL, {sort_expr} {direction}, e.name_lower ASC"

        count_sql = f"""
            SELECT COUNT(*) AS n
            FROM entries e
            LEFT JOIN entry_user_data u ON u.entry_id = e.id
            {clause}
        """
        total = int(self.conn.execute(count_sql, params).fetchone()["n"])

        limit = max(1, min(query.limit, 500))
        offset = max(0, query.offset)
        select_sql = f"""
            SELECT e.*, u.category_id, u.description, u.is_favorite,
                   c.name AS category_name
            FROM entries e
            LEFT JOIN entry_user_data u ON u.entry_id = e.id
            LEFT JOIN categories c ON c.id = u.category_id
            {clause}
            ORDER BY {order}
            LIMIT ? OFFSET ?
        """
        rows = self.conn.execute(select_sql, [*params, limit, offset]).fetchall()
        entries = [self._entry_from_row(r) for r in rows]
        return SearchPage(rows=entries, total=total, offset=offset, limit=limit)

    def _text_clause(self, mode: str, text: str) -> tuple[str, list[Any]]:
        pattern = f"%{like_escape(text.casefold())}%"
        chosen = mode if mode in ("names", "names_tags", "contents", "all") else "all"
        parts: list[str] = []
        params: list[Any] = []
        if chosen in ("names", "names_tags", "all"):
            parts.append(
                "(e.name_lower LIKE ? ESCAPE '\\' OR LOWER(e.path) LIKE ? ESCAPE '\\')"
            )
            params.extend([pattern, pattern])
        if chosen in ("names_tags", "all"):
            parts.append(
                """EXISTS (
                    SELECT 1 FROM entry_tags et
                    JOIN tags t ON t.id = et.tag_id
                    WHERE et.entry_id = e.id AND LOWER(t.name) LIKE ? ESCAPE '\\'
                )"""
            )
            params.append(pattern)
            parts.append("LOWER(IFNULL(u.description, '')) LIKE ? ESCAPE '\\'")
            params.append(pattern)
        if chosen in ("contents", "all"):
            content_sql, content_params = self._content_clause(text, pattern)
            parts.append(content_sql)
            params.extend(content_params)
        if not parts:
            return ("1 = 1", [])
        return "(" + " OR ".join(parts) + ")", params

    def _content_clause(self, text: str, like_pattern: str) -> tuple[str, list[Any]]:
        match = fts_match_query(text)
        if self.has_fts and match:
            return (
                "e.id IN (SELECT rowid FROM entry_fts WHERE entry_fts MATCH ?)",
                [match],
            )
        return (
            """EXISTS (
                SELECT 1 FROM entry_content c
                WHERE c.entry_id = e.id AND c.status = 'ok'
                  AND LOWER(c.body) LIKE ? ESCAPE '\\'
            )""",
            [like_pattern],
        )

    def list_extensions(self) -> list[tuple[str, int]]:
        rows = self.conn.execute(
            """
            SELECT extension, COUNT(*) AS n
            FROM entries
            WHERE kind = 'file' AND extension != ''
            GROUP BY extension
            ORDER BY n DESC, extension
            LIMIT 80
            """
        ).fetchall()
        return [(r["extension"], r["n"]) for r in rows]

    def list_tags(self) -> list[str]:
        rows = self.conn.execute(
            "SELECT name FROM tags ORDER BY name COLLATE NOCASE"
        ).fetchall()
        return [r["name"] for r in rows]

    # --- scans ---

    def next_generation(self, registration_id: int) -> int:
        row = self.conn.execute(
            "SELECT COALESCE(MAX(generation), 0) AS g FROM scans WHERE registration_id = ?",
            (registration_id,),
        ).fetchone()
        return int(row["g"]) + 1

    def start_scan(self, registration_id: int, generation: int) -> int:
        cur = self.conn.execute(
            """
            INSERT INTO scans(
                registration_id, generation, started_at, status,
                files_seen, folders_seen, errors
            ) VALUES (?, ?, ?, 'running', 0, 0, 0)
            """,
            (registration_id, generation, now_ts()),
        )
        return int(cur.lastrowid)

    def update_scan_progress(
        self,
        scan_id: int,
        files_seen: int,
        folders_seen: int,
        errors: int,
    ) -> None:
        self.conn.execute(
            """
            UPDATE scans
            SET files_seen = ?, folders_seen = ?, errors = ?
            WHERE id = ?
            """,
            (files_seen, folders_seen, errors, scan_id),
        )

    def finish_scan(
        self,
        scan_id: int,
        status: str,
        files_seen: int,
        folders_seen: int,
        errors: int,
        message: str | None = None,
    ) -> None:
        self.conn.execute(
            """
            UPDATE scans
            SET status = ?, finished_at = ?, files_seen = ?, folders_seen = ?,
                errors = ?, message = ?
            WHERE id = ?
            """,
            (status, now_ts(), files_seen, folders_seen, errors, message, scan_id),
        )

    def list_scans(self, limit: int = 50) -> list[ScanRecord]:
        rows = self.conn.execute(
            """
            SELECT s.*, r.path AS registration_path
            FROM scans s
            LEFT JOIN registrations r ON r.id = s.registration_id
            ORDER BY s.started_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [self._scan_from_row(r) for r in rows]

    def last_completed_scan(self) -> ScanRecord | None:
        row = self.conn.execute(
            """
            SELECT s.*, r.path AS registration_path
            FROM scans s
            LEFT JOIN registrations r ON r.id = s.registration_id
            WHERE s.status = 'completed'
            ORDER BY s.finished_at DESC
            LIMIT 1
            """
        ).fetchone()
        return self._scan_from_row(row) if row else None

    def _scan_from_row(self, row: sqlite3.Row) -> ScanRecord:
        keys = row.keys()
        return ScanRecord(
            id=row["id"],
            registration_id=row["registration_id"],
            generation=row["generation"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            status=row["status"],
            files_seen=row["files_seen"],
            folders_seen=row["folders_seen"],
            errors=row["errors"],
            message=row["message"],
            registration_path=row["registration_path"] if "registration_path" in keys else None,
        )

    # --- dashboard / recent ---

    def dashboard_stats(self) -> DashboardStats:
        files = self.conn.execute(
            "SELECT COUNT(*) AS n FROM entries WHERE kind = 'file'"
        ).fetchone()["n"]
        folders = self.conn.execute(
            "SELECT COUNT(*) AS n FROM entries WHERE kind = 'folder'"
        ).fetchone()["n"]
        regs = self.conn.execute("SELECT COUNT(*) AS n FROM registrations").fetchone()["n"]
        favs = self.conn.execute(
            "SELECT COUNT(*) AS n FROM entry_user_data WHERE is_favorite = 1"
        ).fetchone()["n"]
        unavail = self.conn.execute(
            "SELECT COUNT(*) AS n FROM entries WHERE is_available = 0"
        ).fetchone()["n"]
        last = self.last_completed_scan()
        return DashboardStats(
            files=files,
            folders=folders,
            registrations=regs,
            favorites=favs,
            unavailable=unavail,
            last_scan_at=last.finished_at if last else None,
            last_scan_status=last.status if last else None,
        )

    def record_access(self, entry_id: int) -> None:
        self.conn.execute(
            "INSERT INTO recent_access(entry_id, accessed_at) VALUES (?, ?)",
            (entry_id, now_ts()),
        )
        self.conn.execute(
            """
            DELETE FROM recent_access WHERE id NOT IN (
                SELECT id FROM recent_access ORDER BY accessed_at DESC LIMIT ?
            )
            """,
            (RECENT_ACCESS_LIMIT * 4,),
        )

    def recent_entries(self, limit: int = RECENT_ACCESS_LIMIT) -> list[Entry]:
        rows = self.conn.execute(
            """
            SELECT e.*, u.category_id, u.description, u.is_favorite,
                   c.name AS category_name, MAX(ra.accessed_at) AS last_access
            FROM recent_access ra
            JOIN entries e ON e.id = ra.entry_id
            LEFT JOIN entry_user_data u ON u.entry_id = e.id
            LEFT JOIN categories c ON c.id = u.category_id
            GROUP BY e.id
            ORDER BY last_access DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [self._entry_from_row(r) for r in rows]

    def indexed_count(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) AS n FROM entries").fetchone()["n"])

    # --- remap ---

    def remap_registration(self, registration_id: int, new_path: str, new_key: str) -> int:
        """Rewrite registration + descendant entry paths. Metadata is preserved.

        Identity is path-based, so keys change with the new prefix. User data
        stays attached because entry ids do not change.
        """
        reg = self.get_registration(registration_id)
        if not reg:
            raise ValueError("Registration not found.")
        old_key = reg.path_key
        old_path = reg.path
        if self.get_registration_by_key(new_key) and new_key != old_key:
            raise ValueError("Another registration already uses that path.")
        self.conn.execute("BEGIN")
        try:
            self.conn.execute(
                """
                UPDATE registrations
                SET path = ?, path_key = ?, updated_at = ?, is_available = 1
                WHERE id = ?
                """,
                (new_path, new_key, now_ts(), registration_id),
            )
            rows = self.conn.execute(
                """
                SELECT e.id, e.path, e.path_key, e.parent_path
                FROM entries e
                JOIN entry_registrations er ON er.entry_id = e.id
                WHERE er.registration_id = ?
                """,
                (registration_id,),
            ).fetchall()
            sep = os.sep
            updated = 0
            for row in rows:
                path_key = row["path_key"]
                if path_key != old_key and not path_key.startswith(old_key + sep):
                    continue
                new_entry_key = new_key + path_key[len(old_key) :]
                new_entry_path = new_path + row["path"][len(old_path) :]
                parent = row["parent_path"]
                new_parent = parent
                if parent:
                    parent_key = normalize_path_key(parent)
                    if parent_key == old_key or parent_key.startswith(old_key + sep):
                        new_parent = new_path + parent[len(old_path) :]
                self.conn.execute(
                    """
                    UPDATE entries
                    SET path = ?, path_key = ?, parent_path = ?
                    WHERE id = ?
                    """,
                    (new_entry_path, new_entry_key, new_parent, row["id"]),
                )
                updated += 1
            self.conn.execute("COMMIT")
            return updated
        except Exception:
            self.rollback()
            raise

    # --- backup history ---

    def add_backup_history(self, path: str, size_bytes: int | None, note: str | None) -> None:
        self.conn.execute(
            """
            INSERT INTO backup_history(path, created_at, size_bytes, note)
            VALUES (?, ?, ?, ?)
            """,
            (path, now_ts(), size_bytes, note),
        )

    def list_backup_history(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT id, path, created_at, size_bytes, note
            FROM backup_history
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

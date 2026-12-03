from __future__ import annotations

import sqlite3

from helpers import TempDbTest, make_tree
from models import SearchQuery
from utils import normalize_path_key


class DatabaseTests(TempDbTest):
    def test_schema_and_foreign_keys(self) -> None:
        on = self.db.conn.execute("PRAGMA foreign_keys").fetchone()[0]
        self.assertEqual(on, 1)
        names = {
            r[0]
            for r in self.db.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        for table in (
            "entries",
            "registrations",
            "categories",
            "tags",
            "scans",
            "entry_content",
        ):
            self.assertIn(table, names)
        version = self.db.conn.execute(
            "SELECT MAX(version) FROM schema_migrations"
        ).fetchone()[0]
        self.assertGreaterEqual(int(version), 2)
        cats = [c.name for c in self.db.list_categories()]
        self.assertIn("Uncategorized", cats)

    def test_duplicate_registration(self) -> None:
        make_tree(self.tree, {"a.txt": "hi"})
        self.register(self.tree / "a.txt", "file")
        with self.assertRaises(ValueError):
            self.register(self.tree / "a.txt", "file")

    def test_categories_rename_delete_do_not_touch_files(self) -> None:
        make_tree(self.tree, {"doc.txt": "x"})
        cat_id = self.db.get_category_by_name("Documents").id
        self.register(
            self.tree / "doc.txt", "file", category_id=cat_id, tags_text="alpha"
        )
        path = self.tree / "doc.txt"
        self.db.rename_category(cat_id, "Papers")
        self.assertTrue(path.is_file())
        self.db.delete_category(cat_id)
        self.assertTrue(path.is_file())
        entry = self.db.get_entry_by_key(normalize_path_key(path))
        self.assertIsNotNone(entry)
        self.assertIsNone(entry.category_id)

    def test_favorites_and_tags_persist(self) -> None:
        make_tree(self.tree, {"keep.txt": "1"})
        self.register(
            self.tree / "keep.txt",
            "file",
            favorite=True,
            tags_text="work, tools",
            description="notes",
        )
        entry = self.db.get_entry_by_key(normalize_path_key(self.tree / "keep.txt"))
        self.assertTrue(entry.is_favorite)
        self.assertEqual(set(entry.tags), {"work", "tools"})
        self.assertEqual(entry.description, "notes")

    def test_parameterized_search_escapes_like(self) -> None:
        make_tree(self.tree, {"100%.txt": "a", "plain.txt": "b"})
        self.register(self.tree, "folder")
        page = self.db.search(SearchQuery(text="100%"))
        names = [e.name for e in page.rows]
        self.assertIn("100%.txt", names)
        self.assertNotIn("plain.txt", names)

    def test_integrity_ok(self) -> None:
        ok, msg = self.db.integrity_ok()
        self.assertTrue(ok)
        self.assertEqual(msg, "ok")

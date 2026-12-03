from __future__ import annotations

import os
from pathlib import Path
from unittest import mock

from helpers import TempDbTest, make_tree
from scan_manager import ScanManager
from scanner import register_path, walk_registered
from utils import is_drive_root, normalize_path_key


class ScannerTests(TempDbTest):
    def test_register_file(self) -> None:
        make_tree(self.tree, {"solo.txt": "data"})
        self.register(self.tree / "solo.txt", "file")
        stats = self.db.dashboard_stats()
        self.assertEqual(stats.files, 1)
        self.assertEqual(stats.folders, 0)
        self.assertEqual(stats.registrations, 1)

    def test_recursive_nested_and_empty(self) -> None:
        make_tree(
            self.tree,
            {
                "Tools": {"nmap.txt": "n", "scripts.py": "print(1)"},
                "Reports": {"report.docx": "r", "audit.pdf": "a"},
                "empty": {},
                "notes.txt": "hello",
            },
        )
        self.register(self.tree, "folder")
        stats = self.db.dashboard_stats()
        self.assertEqual(stats.files, 5)
        # root + Tools + Reports + empty
        self.assertEqual(stats.folders, 4)

    def test_unicode_spaces_and_no_extension(self) -> None:
        make_tree(
            self.tree,
            {
                "my file.txt": "s",
                "документ.md": "u",
                "LICENSE": "mit",
            },
        )
        self.register(self.tree, "folder")
        names = {
            r["name"]
            for r in self.db.conn.execute("SELECT name FROM entries WHERE kind='file'")
        }
        self.assertEqual(names, {"my file.txt", "документ.md", "LICENSE"})
        license_row = self.db.get_entry_by_key(
            normalize_path_key(self.tree / "LICENSE")
        )
        self.assertEqual(license_row.extension, "")

    def test_nonexistent_path_fails_without_deleting(self) -> None:
        missing = self.base / "nope"
        missing.mkdir()
        self.register(missing, "folder")
        missing.rmdir()
        from scanner import index_registration

        reg = self.db.list_registrations()[0]
        result = index_registration(self.db, reg)
        self.assertEqual(result.status, "failed")
        self.assertFalse(self.db.get_registration(reg.id).is_available)
        self.assertGreaterEqual(self.db.indexed_count(), 1)

    def test_walk_skips_reparse_points(self) -> None:
        make_tree(self.tree, {"real": {"a.txt": "a"}, "other": {"b.txt": "b"}})
        items = []

        original = None
        import scanner as scanner_mod

        def fake_reparse(entry: os.DirEntry) -> bool:
            return entry.name == "other"

        with mock.patch.object(scanner_mod, "is_reparse_point", side_effect=fake_reparse):
            for item in walk_registered(str(self.tree), "folder"):
                if item != "error":
                    items.append(item.name)
        self.assertIn("real", items)
        self.assertIn("a.txt", items)
        self.assertNotIn("other", items)
        self.assertNotIn("b.txt", items)

    def test_refuses_reparse_root(self) -> None:
        make_tree(self.tree, {"a.txt": "a"})
        with mock.patch("scanner.is_path_reparse_point", return_value=True):
            items = [
                item for item in walk_registered(str(self.tree), "folder") if item != "error"
            ]
            self.assertEqual(items, [])
            with self.assertRaises(ValueError):
                register_path(self.db, str(self.tree), "folder")

    def test_drive_root_detection(self) -> None:
        self.assertTrue(is_drive_root("C:\\"))
        self.assertFalse(is_drive_root(str(self.tree)))

    def test_walk_does_not_leave_root(self) -> None:
        make_tree(self.tree, {"inside.txt": "1"})
        outside = self.base / "outside.txt"
        outside.write_text("no", encoding="utf-8")
        names = []
        for item in walk_registered(str(self.tree), "folder"):
            if item != "error":
                names.append(item.name)
                self.assertTrue(str(item.path).startswith(str(self.tree)))
        self.assertNotIn("outside.txt", names)

    def test_scan_emit_allows_kind_payload(self) -> None:
        manager = ScanManager(self.db_path)
        manager._emit("started", path=str(self.tree), kind="folder")
        events = manager.drain()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].kind, "started")
        self.assertEqual(events[0].payload["kind"], "folder")

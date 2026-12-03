from __future__ import annotations

import threading

from helpers import TempDbTest, make_tree
from backup import create_backup, restore_backup, validate_backup_file
from scanner import index_registration
from utils import normalize_path_key


class SynchronizationTests(TempDbTest):
    def test_rescan_detects_new_and_removed(self) -> None:
        make_tree(self.tree, {"old.txt": "o"})
        self.register(self.tree, "folder")
        (self.tree / "new.txt").write_text("n", encoding="utf-8")
        (self.tree / "old.txt").unlink()
        result = index_registration(self.db, self.db.list_registrations()[0])
        self.assertEqual(result.status, "completed")
        names = {
            r["name"]: r["is_available"]
            for r in self.db.conn.execute("SELECT name, is_available FROM entries WHERE kind='file'")
        }
        self.assertEqual(names.get("new.txt"), 1)
        self.assertEqual(names.get("old.txt"), 0)

    def test_incomplete_scan_does_not_mark_missing(self) -> None:
        make_tree(self.tree, {"a.txt": "a", "b.txt": "b", "c.txt": "c"})
        self.register(self.tree, "folder")
        (self.tree / "a.txt").unlink()
        cancel = threading.Event()
        cancel.set()
        result = index_registration(
            self.db, self.db.list_registrations()[0], cancel_event=cancel
        )
        self.assertEqual(result.status, "cancelled")
        row = self.db.get_entry_by_key(normalize_path_key(self.tree / "a.txt"))
        self.assertIsNotNone(row)
        self.assertTrue(row.is_available)

    def test_overlapping_roots(self) -> None:
        make_tree(
            self.tree,
            {
                "parent.txt": "p",
                "child": {"nested.txt": "n"},
            },
        )
        self.register(self.tree, "folder")
        self.register(self.tree / "child", "folder")
        nested_key = normalize_path_key(self.tree / "child" / "nested.txt")
        count = self.db.conn.execute(
            "SELECT COUNT(*) AS n FROM entries WHERE path_key = ?",
            (nested_key,),
        ).fetchone()["n"]
        self.assertEqual(count, 1)
        links = self.db.conn.execute(
            """
            SELECT COUNT(*) AS n FROM entry_registrations er
            JOIN entries e ON e.id = er.entry_id
            WHERE e.path_key = ?
            """,
            (nested_key,),
        ).fetchone()["n"]
        self.assertEqual(links, 2)
        child_reg = next(r for r in self.db.list_registrations() if r.path.endswith("child"))
        self.db.delete_registration(child_reg.id)
        self.assertIsNotNone(self.db.get_entry_by_key(nested_key))
        self.assertIsNotNone(self.db.get_entry_by_key(normalize_path_key(self.tree / "parent.txt")))

    def test_favorites_survive_rescan(self) -> None:
        make_tree(self.tree, {"fav.txt": "f"})
        self.register(self.tree, "folder", favorite=True, tags_text="keep")
        entry = self.db.get_entry_by_key(normalize_path_key(self.tree))
        self.assertTrue(entry.is_favorite)
        index_registration(self.db, self.db.list_registrations()[0])
        again = self.db.get_entry_by_key(normalize_path_key(self.tree))
        self.assertEqual(again.id, entry.id)
        self.assertTrue(again.is_favorite)
        self.assertIn("keep", again.tags)

    def test_remap_preserves_metadata(self) -> None:
        make_tree(self.tree, {"x.txt": "x"})
        self.register(self.tree, "folder", description="moved", favorite=True)
        dest = self.base / "moved_root"
        self.tree.rename(dest)
        reg = self.db.list_registrations()[0]
        updated = self.db.remap_registration(
            reg.id, str(dest), normalize_path_key(dest)
        )
        self.assertGreaterEqual(updated, 1)
        entry = self.db.get_entry_by_key(normalize_path_key(dest))
        self.assertIsNotNone(entry)
        self.assertTrue(entry.is_favorite)
        self.assertEqual(entry.description, "moved")

    def test_backup_and_restore(self) -> None:
        make_tree(self.tree, {"z.txt": "z"})
        self.register(self.tree, "folder")
        backup_path = self.base / "backup.db"
        create_backup(self.db, backup_path, note="test")
        ok, msg = validate_backup_file(backup_path)
        self.assertTrue(ok, msg)
        self.db.conn.execute("DELETE FROM entries")
        self.assertEqual(self.db.indexed_count(), 0)
        restore_backup(self.db, backup_path, recovery_dir=self.base)
        self.db.reconnect()
        self.assertGreater(self.db.indexed_count(), 0)

    def test_invalid_backup(self) -> None:
        junk = self.base / "junk.db"
        junk.write_text("not a database", encoding="utf-8")
        ok, _msg = validate_backup_file(junk)
        self.assertFalse(ok)

from __future__ import annotations

from unittest import mock

from helpers import TempDbTest, make_tree
from file_operations import FileOperationError, inspect_path, open_containing_folder, open_path
from utils import is_executable_or_script, normalize_path_key


class FileOperationTests(TempDbTest):
    def test_inspect_and_executable_detection(self) -> None:
        make_tree(self.tree, {"readme.txt": "x", "tool.exe": "mz"})
        txt = inspect_path(str(self.tree / "readme.txt"))
        self.assertTrue(txt.exists and txt.is_file)
        self.assertFalse(txt.executable)
        self.assertTrue(is_executable_or_script(str(self.tree / "tool.exe")))
        missing = inspect_path(str(self.tree / "gone.txt"))
        self.assertFalse(missing.exists)

    def test_open_path_uses_startfile_without_shell(self) -> None:
        make_tree(self.tree, {"a.txt": "a"})
        target = str(self.tree / "a.txt")
        with mock.patch("file_operations.os.startfile") as startfile:
            with mock.patch("file_operations.os.name", "nt"):
                open_path(target)
            startfile.assert_called_once_with(target)

    def test_open_missing_raises(self) -> None:
        with self.assertRaises(FileOperationError):
            open_path(str(self.tree / "missing.txt"))

    def test_open_refuses_reparse_point(self) -> None:
        make_tree(self.tree, {"a.txt": "a"})
        target = str(self.tree / "a.txt")
        with mock.patch("file_operations.is_path_reparse_point", return_value=True):
            with mock.patch("file_operations.os.startfile") as startfile:
                with self.assertRaises(FileOperationError):
                    open_path(target)
                startfile.assert_not_called()

    def test_open_containing_uses_argument_list(self) -> None:
        make_tree(self.tree, {"a.txt": "a"})
        target = str(self.tree / "a.txt")
        with mock.patch("file_operations.subprocess.run") as run:
            with mock.patch("file_operations.os.name", "nt"):
                open_containing_folder(target)
            run.assert_called_once()
            args = run.call_args
            self.assertEqual(args.kwargs.get("check"), False)
            self.assertNotIn("shell", args.kwargs)
            self.assertEqual(args.args[0][0], "explorer")

    def test_catalog_delete_does_not_remove_file(self) -> None:
        make_tree(self.tree, {"keep.txt": "x"})
        self.register(self.tree / "keep.txt", "file")
        entry = self.db.list_registrations()[0]
        path = self.tree / "keep.txt"
        self.db.delete_registration(entry.id)
        self.assertTrue(path.is_file())

    def test_remove_from_catalog_leaves_files_on_disk(self) -> None:
        make_tree(self.tree, {"a.txt": "a", "sub": {"b.txt": "b"}})
        self.register(self.tree, "folder")
        files = [
            self.tree / "a.txt",
            self.tree / "sub" / "b.txt",
        ]
        ids = []
        for path in files:
            row = self.db.get_entry_by_key(normalize_path_key(path))
            self.assertIsNotNone(row)
            ids.append(row.id)
        removed = self.db.remove_from_catalog(ids)
        self.assertEqual(removed, 2)
        for path in files:
            self.assertTrue(path.is_file())
            self.assertTrue(self.tree.is_dir())

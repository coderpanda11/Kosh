"""Shared test helpers. Synthetic trees only — never scan user documents."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from database import Database  # noqa: E402
from scanner import register_path  # noqa: E402
from utils import normalize_path_key  # noqa: E402


def make_tree(root: Path, spec: dict) -> None:
    """Create files/folders from a nested dict. Strings are file contents."""
    root.mkdir(parents=True, exist_ok=True)
    for name, value in spec.items():
        path = root / name
        if isinstance(value, dict):
            make_tree(path, value)
        else:
            path.write_text(value if isinstance(value, str) else "", encoding="utf-8")


class TempDbTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.db_path = self.base / "filehub.db"
        self.db = Database(self.db_path)
        self.tree = self.base / "tree"

    def tearDown(self) -> None:
        self.db.close()
        self._tmp.cleanup()

    def register(self, path: Path, kind: str = "folder", **kwargs):
        return register_path(self.db, str(path), kind, **kwargs)

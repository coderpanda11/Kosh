"""Measured timings on a synthetic tree. Do not treat these as product SLAs."""

from __future__ import annotations

import time
import unittest

from helpers import TempDbTest, make_tree
from models import SearchQuery
from scanner import register_path


def _build_wide_tree(root, folders: int = 40, files_per: int = 25) -> int:
    spec = {}
    count = 0
    for i in range(folders):
        spec[f"dir_{i:03d}"] = {f"file_{j:03d}.txt": "x" * 16 for j in range(files_per)}
        count += files_per
    make_tree(root, spec)
    return count


class PerformanceTests(TempDbTest):
    def test_index_and_search_latency(self) -> None:
        files = _build_wide_tree(self.tree)
        t0 = time.perf_counter()
        register_path(self.db, str(self.tree), "folder")
        index_s = time.perf_counter() - t0
        t1 = time.perf_counter()
        page = self.db.search(SearchQuery(text="file_010", limit=50))
        search_s = time.perf_counter() - t1
        self.db.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        size = self.db_path.stat().st_size
        print(
            f"\n[FileHub perf] indexed_files={files} "
            f"index_s={index_s:.3f} search_s={search_s:.4f} "
            f"hits={page.total} db_bytes={size}"
        )
        self.assertGreaterEqual(self.db.indexed_count(), files)
        self.assertGreater(page.total, 0)
        self.assertLess(search_s, 2.0)

"""Scan history and controls."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from models import ScanRecord
from utils import format_timestamp


class ScanView(ttk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        on_rescan_all: Callable[[], None],
        on_cancel: Callable[[], None],
    ):
        super().__init__(master)
        ttk.Label(self, text="Scan Management", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(
            self,
            text="Indexing runs in the background. Cancelling a scan never removes valid records.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 10))

        btns = ttk.Frame(self)
        btns.pack(fill=tk.X, pady=(0, 10))
        ttk.Button(
            btns, text="Rescan all locations", style="Accent.TButton", command=on_rescan_all
        ).pack(side=tk.LEFT)
        ttk.Button(btns, text="Cancel current scan", command=on_cancel).pack(
            side=tk.LEFT, padx=8
        )

        self.status = ttk.Label(self, text="Idle", style="Subhead.TLabel")
        self.status.pack(anchor="w", pady=(0, 8))
        self.progress = ttk.Progressbar(self, mode="determinate")
        self.progress.pack(fill=tk.X, pady=(0, 12))

        table = ttk.Frame(self)
        table.pack(fill=tk.BOTH, expand=True)
        cols = ("status", "files", "folders", "errors", "started", "finished")
        self.tree = ttk.Treeview(table, columns=cols, show="tree headings")
        self.tree.heading("#0", text="Location")
        self.tree.column("#0", width=360)
        headings = {
            "status": "Status",
            "files": "Files",
            "folders": "Folders",
            "errors": "Errors",
            "started": "Started",
            "finished": "Finished",
        }
        for col in cols:
            self.tree.heading(col, text=headings[col])
            self.tree.column(col, width=100)
        vsb = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

    def set_status(self, text: str, scanned: int | None = None) -> None:
        self.status.configure(text=text)
        if scanned is None:
            self.progress.configure(mode="indeterminate")
        else:
            self.progress.configure(mode="determinate", maximum=max(scanned, 1), value=scanned)

    def render(self, rows: list[ScanRecord]) -> None:
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        for scan in rows:
            self.tree.insert(
                "",
                "end",
                iid=str(scan.id),
                text=scan.registration_path or "(removed location)",
                values=(
                    scan.status,
                    scan.files_seen,
                    scan.folders_seen,
                    scan.errors,
                    format_timestamp(scan.started_at),
                    format_timestamp(scan.finished_at),
                ),
            )

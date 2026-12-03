"""Backup and restore UI."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from utils import format_size, format_timestamp


class BackupView(ttk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        on_backup: Callable[[], None],
        on_export: Callable[[], None],
        on_restore: Callable[[], None],
        on_restore_selected: Callable[[str], None],
        on_validate: Callable[[], None],
    ):
        super().__init__(master)
        ttk.Label(self, text="Backup and Restore", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(
            self,
            text="Backups copy the catalog only. Original files are not included. "
            "A backup may contain filenames, paths, tags and descriptions.",
            style="Muted.TLabel",
            wraplength=720,
        ).pack(anchor="w", pady=(0, 12))

        btns = ttk.Frame(self)
        btns.pack(fill=tk.X, pady=(0, 10))
        ttk.Button(btns, text="Create backup", style="Accent.TButton", command=on_backup).pack(
            side=tk.LEFT
        )
        ttk.Button(btns, text="Export backup to…", command=on_export).pack(
            side=tk.LEFT, padx=8
        )
        ttk.Button(btns, text="Restore from file…", command=on_restore).pack(side=tk.LEFT)
        ttk.Button(btns, text="Validate catalog", command=on_validate).pack(
            side=tk.LEFT, padx=8
        )

        ttk.Label(self, text="Backup files in the portable backups folder", style="Subhead.TLabel").pack(
            anchor="w", pady=(8, 6)
        )
        table = ttk.Frame(self)
        table.pack(fill=tk.BOTH, expand=True)
        self.tree = ttk.Treeview(table, columns=("size", "modified"), show="tree headings")
        self.tree.heading("#0", text="File")
        self.tree.heading("size", text="Size")
        self.tree.heading("modified", text="Modified")
        self.tree.column("#0", width=480)
        vsb = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

        ttk.Button(
            self,
            text="Restore selected backup",
            command=lambda: self._restore_selected(on_restore_selected),
        ).pack(anchor="w", pady=10)
        self.empty = ttk.Label(self, text="No backups yet.", style="Muted.TLabel")

    def _restore_selected(self, fn: Callable[[str], None]) -> None:
        sel = self.tree.selection()
        if sel:
            fn(sel[0])

    def render(self, files: list[tuple[str, int, int]]) -> None:
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        if not files:
            self.empty.pack(anchor="w")
        else:
            self.empty.pack_forget()
        for path, size, mtime in files:
            self.tree.insert(
                "",
                "end",
                iid=path,
                text=path,
                values=(format_size(size), format_timestamp(mtime)),
            )

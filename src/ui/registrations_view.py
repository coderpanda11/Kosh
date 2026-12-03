"""Registered locations list with rescan, remap, and remove."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from models import Registration
from utils import format_timestamp


class RegistrationsView(ttk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        on_rescan: Callable[[int], None],
        on_remap: Callable[[int], None],
        on_remove: Callable[[int], None],
        on_edit: Callable[[int], None],
        on_open: Callable[[int], None],
    ):
        super().__init__(master)
        ttk.Label(self, text="Registered Locations", style="Heading.TLabel").pack(
            anchor="w"
        )
        ttk.Label(
            self,
            text="These are catalog roots. Removing a location does not delete files.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 10))

        table = ttk.Frame(self)
        table.pack(fill=tk.BOTH, expand=True)
        cols = ("kind", "count", "category", "status", "updated")
        self.tree = ttk.Treeview(table, columns=cols, show="tree headings")
        self.tree.heading("#0", text="Path")
        self.tree.column("#0", width=420)
        for col, heading, width in (
            ("kind", "Kind", 80),
            ("count", "Indexed", 80),
            ("category", "Category", 120),
            ("status", "Status", 110),
            ("updated", "Updated", 140),
        ):
            self.tree.heading(col, text=heading)
            self.tree.column(col, width=width)
        vsb = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.bind("<Double-1>", lambda _e: self._call(on_open))

        btns = ttk.Frame(self)
        btns.pack(fill=tk.X, pady=10)
        ttk.Button(btns, text="Rescan", command=lambda: self._call(on_rescan)).pack(
            side=tk.LEFT
        )
        ttk.Button(btns, text="Remap path…", command=lambda: self._call(on_remap)).pack(
            side=tk.LEFT, padx=8
        )
        ttk.Button(btns, text="Edit metadata…", command=lambda: self._call(on_edit)).pack(
            side=tk.LEFT
        )
        ttk.Button(
            btns, text="Remove from FileHub", style="Danger.TButton",
            command=lambda: self._call(on_remove),
        ).pack(side=tk.LEFT, padx=8)
        self._on_open = on_open
        self.empty = ttk.Label(
            self,
            text="No registered locations yet.",
            style="Muted.TLabel",
        )

    def _call(self, fn: Callable[[int], None]) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        fn(int(sel[0]))

    def selected_id(self) -> int | None:
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def render(self, rows: list[Registration]) -> None:
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        if not rows:
            self.empty.pack(anchor="w")
        else:
            self.empty.pack_forget()
        for reg in rows:
            self.tree.insert(
                "",
                "end",
                iid=str(reg.id),
                text=reg.path,
                values=(
                    reg.kind.title(),
                    reg.entry_count,
                    reg.category_name or "—",
                    "Available" if reg.is_available else "Unavailable",
                    format_timestamp(reg.updated_at),
                ),
            )

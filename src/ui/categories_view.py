"""User-defined categories. Deleting a category never deletes files."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from models import Category
from utils import format_timestamp


class CategoriesView(ttk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        on_add: Callable[[], None],
        on_rename: Callable[[int], None],
        on_delete: Callable[[int], None],
        on_filter: Callable[[int], None],
    ):
        super().__init__(master)
        ttk.Label(self, text="Categories", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(
            self,
            text="Organize catalog entries. Deleting a category only clears the label.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 10))

        table = ttk.Frame(self)
        table.pack(fill=tk.BOTH, expand=True)
        self.tree = ttk.Treeview(
            table, columns=("count", "created"), show="tree headings"
        )
        self.tree.heading("#0", text="Name")
        self.tree.heading("count", text="Used by")
        self.tree.heading("created", text="Created")
        self.tree.column("#0", width=280)
        vsb = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.bind("<Double-1>", lambda _e: self._call(on_filter))

        btns = ttk.Frame(self)
        btns.pack(fill=tk.X, pady=10)
        ttk.Button(btns, text="New category", style="Accent.TButton", command=on_add).pack(
            side=tk.LEFT
        )
        ttk.Button(btns, text="Rename", command=lambda: self._call(on_rename)).pack(
            side=tk.LEFT, padx=8
        )
        ttk.Button(
            btns, text="Delete category", style="Danger.TButton",
            command=lambda: self._call(on_delete),
        ).pack(side=tk.LEFT)
        ttk.Button(
            btns, text="Show items", command=lambda: self._call(on_filter)
        ).pack(side=tk.LEFT, padx=8)

    def _call(self, fn: Callable[[int], None]) -> None:
        sel = self.tree.selection()
        if sel:
            fn(int(sel[0]))

    def render(self, rows: list[Category]) -> None:
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        for cat in rows:
            self.tree.insert(
                "",
                "end",
                iid=str(cat.id),
                text=cat.name,
                values=(cat.entry_count, format_timestamp(cat.created_at)),
            )

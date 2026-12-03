"""Paginated Treeview for search results. Never builds one widget per row beyond the page."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from models import Entry, SearchPage
from ui.icons import icon_for_path
from utils import format_size, format_timestamp

COLUMNS = ("name", "type", "size", "category", "modified", "status", "location")
HEADINGS = {
    "name": "Name",
    "type": "Type",
    "size": "Size",
    "category": "Category",
    "modified": "Last modified",
    "status": "Availability",
    "location": "Location",
}


class ResultsView(ttk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        on_open: Callable[[int], None],
        on_context: Callable[[int, int, int], None],
        on_page: Callable[[int], None],
        on_sort: Callable[[str], None],
        on_filter_change: Callable[[], None],
        on_remove: Callable[[], None] | None = None,
        colors: dict[str, str] | None = None,
    ):
        super().__init__(master)
        self.on_open = on_open
        self.on_context = on_context
        self.on_page = on_page
        self.on_sort = on_sort
        self.on_filter_change = on_filter_change
        self.on_remove = on_remove
        self.colors = colors or {}
        self._images: list = []
        self._iid_to_id: dict[str, int] = {}
        self._page = SearchPage(rows=[], total=0, offset=0, limit=200)
        self._title = ttk.Label(self, text="Results", style="Heading.TLabel")
        self._title.pack(anchor="w")
        self._subtitle = ttk.Label(self, text="", style="Muted.TLabel")
        self._subtitle.pack(anchor="w", pady=(0, 8))

        filters = ttk.Frame(self)
        filters.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(filters, text="Extension").pack(side=tk.LEFT)
        self.ext_var = tk.StringVar()
        self.ext_combo = ttk.Combobox(
            filters, textvariable=self.ext_var, width=12, state="readonly"
        )
        self.ext_combo.pack(side=tk.LEFT, padx=(6, 14))
        ttk.Label(filters, text="Category").pack(side=tk.LEFT)
        self.cat_var = tk.StringVar()
        self.cat_combo = ttk.Combobox(
            filters, textvariable=self.cat_var, width=18, state="readonly"
        )
        self.cat_combo.pack(side=tk.LEFT, padx=(6, 14))
        ttk.Label(filters, text="Tag").pack(side=tk.LEFT)
        self.tag_var = tk.StringVar()
        self.tag_combo = ttk.Combobox(
            filters, textvariable=self.tag_var, width=16, state="readonly"
        )
        self.tag_combo.pack(side=tk.LEFT, padx=(6, 14))
        ttk.Label(filters, text="Availability").pack(side=tk.LEFT)
        self.avail_var = tk.StringVar(value="Any")
        self.avail_combo = ttk.Combobox(
            filters,
            textvariable=self.avail_var,
            values=["Any", "Available", "Unavailable"],
            width=14,
            state="readonly",
        )
        self.avail_combo.pack(side=tk.LEFT, padx=(6, 14))
        for widget in (self.ext_combo, self.cat_combo, self.tag_combo, self.avail_combo):
            widget.bind("<<ComboboxSelected>>", lambda _e: self.on_filter_change())

        table_frame = ttk.Frame(self)
        table_frame.pack(fill=tk.BOTH, expand=True)
        self.tree = ttk.Treeview(
            table_frame,
            columns=COLUMNS[1:],
            show="tree headings",
            selectmode="extended",
        )
        self.tree.heading("#0", text="Name", command=lambda: self.on_sort("name"))
        self.tree.column("#0", width=260, stretch=True)
        widths = {
            "type": 90,
            "size": 90,
            "category": 120,
            "modified": 140,
            "status": 110,
            "location": 320,
        }
        sort_map = {
            "type": "type",
            "size": "size",
            "category": "name",
            "modified": "mtime",
            "status": "name",
            "location": "name",
        }
        for col in COLUMNS[1:]:
            self.tree.heading(
                col,
                text=HEADINGS[col],
                command=lambda c=sort_map.get(col, col): self.on_sort(c),
            )
            self.tree.column(col, width=widths.get(col, 120), stretch=col == "location")
        vsb = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.apply_colors(self.colors)
        self.tree.bind("<Double-1>", self._dbl)
        self.tree.bind("<Return>", self._dbl)
        self.tree.bind("<Delete>", self._delete_key)
        self.tree.bind("<Button-3>", self._right)
        self.tree.bind("<Button-2>", self._right)

        pager = ttk.Frame(self)
        pager.pack(fill=tk.X, pady=(8, 0))
        self.prev_btn = ttk.Button(pager, text="Previous", command=lambda: self._page_by(-1))
        self.prev_btn.pack(side=tk.LEFT)
        self.next_btn = ttk.Button(pager, text="Next", command=lambda: self._page_by(1))
        self.next_btn.pack(side=tk.LEFT, padx=8)
        self.page_label = ttk.Label(pager, text="", style="Muted.TLabel")
        self.page_label.pack(side=tk.LEFT, padx=8)
        ttk.Button(
            pager,
            text="Remove from Kosh",
            style="Danger.TButton",
            command=self._delete_key,
        ).pack(side=tk.RIGHT)

        self.empty = ttk.Label(
            self,
            text="No matching items. Register a folder or adjust the search. "
            "Select items and use Remove from Kosh to drop them from the catalog only.",
            style="Muted.TLabel",
        )

    def set_title(self, title: str, subtitle: str = "") -> None:
        self._title.configure(text=title)
        self._subtitle.configure(text=subtitle)

    def set_filter_choices(
        self,
        extensions: list[str],
        categories: list[str],
        tags: list[str],
    ) -> None:
        self.ext_combo.configure(values=["Any"] + extensions)
        self.cat_combo.configure(values=["Any"] + categories)
        self.tag_combo.configure(values=["Any"] + tags)
        if not self.ext_var.get():
            self.ext_var.set("Any")
        if not self.cat_var.get():
            self.cat_var.set("Any")
        if not self.tag_var.get():
            self.tag_var.set("Any")

    def current_filters(self) -> dict[str, str | None]:
        def none_if_any(value: str) -> str | None:
            value = (value or "").strip()
            return None if value in ("", "Any") else value

        avail = none_if_any(self.avail_var.get())
        return {
            "extension": none_if_any(self.ext_var.get()),
            "category": none_if_any(self.cat_var.get()),
            "tag": none_if_any(self.tag_var.get()),
            "availability": avail.lower() if avail else None,
        }

    def render(self, page: SearchPage) -> None:
        self._page = page
        self._images.clear()
        self._iid_to_id.clear()
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        if not page.rows:
            self.empty.pack(anchor="w", pady=12)
        else:
            self.empty.pack_forget()
        for index, entry in enumerate(page.rows):
            row_bg = self.colors.get("tree_even" if index % 2 else "tree_odd", "#FFFFFF")
            img = icon_for_path(entry.path, entry.kind, entry.is_available, bg=row_bg)
            self._images.append(img)
            iid = str(entry.id)
            self._iid_to_id[iid] = entry.id
            self.tree.insert(
                "",
                "end",
                iid=iid,
                text=entry.name,
                image=img,
                values=(
                    entry.kind.title() if not entry.extension else entry.extension,
                    format_size(entry.size_bytes) if entry.kind == "file" else "—",
                    entry.category_name or "—",
                    format_timestamp(entry.mtime),
                    "Available" if entry.is_available else "Unavailable",
                    entry.parent_path or entry.path,
                ),
                tags=("even" if index % 2 else "odd",),
            )
        start = page.offset + 1 if page.total else 0
        end = min(page.offset + len(page.rows), page.total)
        self.page_label.configure(
            text=f"Showing {start}–{end} of {page.total}"
        )
        self.prev_btn.configure(state=tk.NORMAL if page.offset > 0 else tk.DISABLED)
        self.next_btn.configure(
            state=tk.NORMAL if page.offset + page.limit < page.total else tk.DISABLED
        )

    def apply_colors(self, colors: dict[str, str]) -> None:
        self.colors = colors
        if not colors:
            return
        self.tree.tag_configure("odd", background=colors.get("tree_odd", "#FFFFFF"))
        self.tree.tag_configure("even", background=colors.get("tree_even", "#F3F6FA"))

    def selected_id(self) -> int | None:
        ids = self.selected_ids()
        return ids[0] if ids else None

    def selected_ids(self) -> list[int]:
        ids: list[int] = []
        for iid in self.tree.selection():
            entry_id = self._iid_to_id.get(iid)
            if entry_id is not None:
                ids.append(entry_id)
        return ids

    def _dbl(self, _event: tk.Event | None = None) -> None:
        entry_id = self.selected_id()
        if entry_id is not None:
            self.on_open(entry_id)

    def _delete_key(self, _event: tk.Event | None = None) -> str | None:
        if self.on_remove:
            self.on_remove()
        return "break"

    def _right(self, event: tk.Event) -> None:
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        if iid not in self.tree.selection():
            self.tree.selection_set(iid)
        entry_id = self._iid_to_id.get(iid)
        if entry_id is not None:
            self.on_context(entry_id, event.x_root, event.y_root)

    def _page_by(self, direction: int) -> None:
        new_offset = self._page.offset + direction * self._page.limit
        if new_offset < 0:
            new_offset = 0
        self.on_page(new_offset)

"""Left navigation sidebar with a quiet navy office look."""

from __future__ import annotations

import tkinter as tk
from typing import Callable

from config import APP_NAME

NAV_ITEMS = [
    ("dashboard", "Dashboard", "\uE80F"),
    ("files", "All Files", "\uE8A5"),
    ("folders", "All Folders", "\uE8B7"),
    ("locations", "Locations", "\uE707"),
    ("favorites", "Favorites", "\uE735"),
    ("categories", "Categories", "\uE8EC"),
    ("scans", "Scan Management", "\uE895"),
    ("settings", "Settings", "\uE713"),
    ("backup", "Backup and Restore", "\uE74E"),
    ("about", "About", "\uE946"),
]

ICON_FONT = ("Segoe MDL2 Assets", 12)
TEXT_FONT = ("Segoe UI", 10)
TEXT_ACTIVE = ("Segoe UI Semibold", 10)


class Sidebar(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        colors: dict[str, str],
        on_select: Callable[[str], None],
    ):
        super().__init__(master, bg=colors["sidebar"], width=232, highlightthickness=0)
        self.pack_propagate(False)
        self.colors = colors
        self.on_select = on_select
        self._rows: dict[str, dict[str, tk.Misc]] = {}
        self._active = "dashboard"
        self._brand_frames: list[tk.Frame] = []
        self._brand_labels: list[tk.Label] = []

        brand = tk.Frame(self, bg=colors["sidebar"])
        brand.pack(fill=tk.X, padx=16, pady=(18, 16))
        mark_row = tk.Frame(brand, bg=colors["sidebar"])
        mark_row.pack(fill=tk.X)
        self._mark = tk.Label(
            mark_row,
            text="Fh",
            bg=colors["accent"],
            fg="#FFFFFF",
            font=("Segoe UI Semibold", 11),
            width=3,
            pady=6,
        )
        self._mark.pack(side=tk.LEFT)
        titles = tk.Frame(mark_row, bg=colors["sidebar"])
        titles.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(10, 0))
        title = tk.Label(
            titles,
            text=APP_NAME,
            bg=colors["sidebar"],
            fg=colors["sidebar_text"],
            font=("Segoe UI Semibold", 14),
            anchor="w",
        )
        title.pack(fill=tk.X)
        subtitle = tk.Label(
            titles,
            text="Local file catalog",
            bg=colors["sidebar"],
            fg=colors["sidebar_muted"],
            font=("Segoe UI", 8),
            anchor="w",
        )
        subtitle.pack(fill=tk.X)
        self._brand_frames = [brand, mark_row, titles]
        self._brand_labels = [title, subtitle]

        self._rule = tk.Frame(self, bg=colors["sidebar_accent"], height=2)
        self._rule.pack(fill=tk.X, padx=16, pady=(0, 10))

        for key, label, glyph in NAV_ITEMS:
            self._add_item(key, label, glyph)
        self.set_active(self._active)

    def _add_item(self, key: str, label: str, glyph: str) -> None:
        colors = self.colors
        row = tk.Frame(self, bg=colors["sidebar"], cursor="hand2")
        row.pack(fill=tk.X, padx=8, pady=1)
        bar = tk.Frame(row, bg=colors["sidebar"], width=3)
        bar.pack(side=tk.LEFT, fill=tk.Y)
        bar.pack_propagate(False)
        icon = tk.Label(
            row,
            text=glyph,
            font=ICON_FONT,
            bg=colors["sidebar"],
            fg=colors["sidebar_muted"],
            width=3,
        )
        icon.pack(side=tk.LEFT, pady=8)
        text = tk.Label(
            row,
            text=label,
            font=TEXT_FONT,
            bg=colors["sidebar"],
            fg=colors["sidebar_text"],
            anchor="w",
        )
        text.pack(side=tk.LEFT, fill=tk.X, expand=True, pady=8)
        self._rows[key] = {"row": row, "bar": bar, "icon": icon, "text": text}
        for widget in (row, bar, icon, text):
            widget.bind("<Button-1>", lambda _e, k=key: self.on_select(k))
            widget.bind("<Enter>", lambda _e, k=key: self._hover(k, True))
            widget.bind("<Leave>", lambda _e, k=key: self._hover(k, False))

    def _hover(self, key: str, entering: bool) -> None:
        if key == self._active:
            return
        colors = self.colors
        parts = self._rows[key]
        bg = colors["sidebar_active"] if entering else colors["sidebar"]
        parts["row"].configure(bg=bg)
        parts["bar"].configure(bg=bg)
        parts["icon"].configure(bg=bg)
        parts["text"].configure(bg=bg)

    def refresh_colors(self, colors: dict[str, str]) -> None:
        self.colors = colors
        self.configure(bg=colors["sidebar"])
        for frame in self._brand_frames:
            frame.configure(bg=colors["sidebar"])
        self._mark.configure(bg=colors["accent"], fg="#FFFFFF")
        self._brand_labels[0].configure(bg=colors["sidebar"], fg=colors["sidebar_text"])
        self._brand_labels[1].configure(bg=colors["sidebar"], fg=colors["sidebar_muted"])
        self._rule.configure(bg=colors["sidebar_accent"])
        self.set_active(self._active)

    def set_active(self, key: str) -> None:
        self._active = key
        colors = self.colors
        for name, parts in self._rows.items():
            active = name == key
            bg = colors["sidebar_active"] if active else colors["sidebar"]
            bar = colors["sidebar_accent"] if active else bg
            parts["row"].configure(bg=bg)
            parts["bar"].configure(bg=bar)
            parts["icon"].configure(
                bg=bg,
                fg=colors["sidebar_accent"] if active else colors["sidebar_muted"],
            )
            parts["text"].configure(
                bg=bg,
                fg=colors["sidebar_text"],
                font=TEXT_ACTIVE if active else TEXT_FONT,
            )

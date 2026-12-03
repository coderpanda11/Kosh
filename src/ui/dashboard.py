"""Dashboard summary cards, recent items, and registered location cards."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from models import DashboardStats, Entry, Registration
from utils import format_timestamp

CARD_ACCENTS = {
    "files": "#1F6F8B",
    "folders": "#C4A35A",
    "registrations": "#1A3348",
    "favorites": "#A15D5D",
    "unavailable": "#6B7C8D",
    "last_scan": "#2F6F4E",
}


class DashboardView(ttk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        colors: dict[str, str],
        on_open_recent: Callable[[int], None],
        on_open_location: Callable[[int], None],
    ):
        super().__init__(master)
        self.colors = colors
        self.on_open_recent = on_open_recent
        self.on_open_location = on_open_location
        self._values: dict[str, tk.Label] = {}
        self._card_parts: list[tuple[tk.Frame, tk.Frame, list[tk.Label]]] = []

        ttk.Label(self, text="Dashboard", style="Heading.TLabel").pack(
            anchor="w", pady=(0, 2)
        )
        ttk.Label(
            self,
            text="Catalog overview for this computer. Files stay in their original locations.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 16))

        self.card_row = ttk.Frame(self)
        self.card_row.pack(fill=tk.X)
        self._build_stat_cards()

        ttk.Label(self, text="Recently opened", style="Subhead.TLabel").pack(
            anchor="w", pady=(24, 8)
        )
        self.recent_box = ttk.Frame(self)
        self.recent_box.pack(fill=tk.X)

        ttk.Label(self, text="Registered locations", style="Subhead.TLabel").pack(
            anchor="w", pady=(24, 8)
        )
        self.locs = ttk.Frame(self)
        self.locs.pack(fill=tk.BOTH, expand=True)

    def _build_stat_cards(self) -> None:
        specs = [
            ("files", "Indexed files"),
            ("folders", "Indexed folders"),
            ("registrations", "Locations"),
            ("favorites", "Favorites"),
            ("unavailable", "Unavailable"),
            ("last_scan", "Last successful scan"),
        ]
        for i, (key, title) in enumerate(specs):
            shell = tk.Frame(self.card_row, bg=self.colors["shadow"])
            shell.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
            self.card_row.columnconfigure(i, weight=1)
            card = tk.Frame(shell, bg=self.colors["card"])
            card.pack(fill=tk.BOTH, expand=True, padx=1, pady=(0, 1))
            inner = tk.Frame(card, bg=self.colors["card"])
            inner.pack(fill=tk.BOTH, expand=True)
            stripe = tk.Frame(inner, bg=CARD_ACCENTS[key], width=4)
            stripe.pack(side=tk.LEFT, fill=tk.Y)
            body = tk.Frame(inner, bg=self.colors["card"], padx=12, pady=12)
            body.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            caption = tk.Label(
                body,
                text=title.upper(),
                bg=self.colors["card"],
                fg=self.colors["muted"],
                font=("Segoe UI Semibold", 8),
                anchor="w",
            )
            caption.pack(fill=tk.X)
            value = tk.Label(
                body,
                text="0",
                bg=self.colors["card"],
                fg=self.colors["heading"],
                font=("Segoe UI Semibold", 20),
                anchor="w",
            )
            value.pack(fill=tk.X, pady=(4, 0))
            self._values[key] = value
            self._card_parts.append((shell, card, [caption, value]))
            stripe.pack_propagate(False)

    def apply_colors(self, colors: dict[str, str]) -> None:
        self.colors = colors
        for shell, card, labels in self._card_parts:
            shell.configure(bg=colors["shadow"])
            self._paint_card(card, colors["card"])
            for label in labels:
                label.configure(bg=colors["card"])
            labels[0].configure(fg=colors["muted"])
            labels[1].configure(fg=colors["heading"])

    def _paint_card(self, widget: tk.Misc, bg: str) -> None:
        try:
            if str(widget.cget("width")) == "4":
                return
        except tk.TclError:
            pass
        try:
            widget.configure(bg=bg)
        except tk.TclError:
            return
        for child in widget.winfo_children():
            self._paint_card(child, bg)

    def render(
        self,
        stats: DashboardStats,
        recent: list[Entry],
        registrations: list[Registration],
    ) -> None:
        self._values["files"].configure(text=str(stats.files))
        self._values["folders"].configure(text=str(stats.folders))
        self._values["registrations"].configure(text=str(stats.registrations))
        self._values["favorites"].configure(text=str(stats.favorites))
        self._values["unavailable"].configure(text=str(stats.unavailable))
        last = format_timestamp(stats.last_scan_at) if stats.last_scan_at else "Never"
        self._values["last_scan"].configure(text=last)

        for child in self.recent_box.winfo_children():
            child.destroy()
        if not recent:
            ttk.Label(
                self.recent_box,
                text="Nothing opened from FileHub yet.",
                style="Muted.TLabel",
            ).pack(anchor="w")
        else:
            for entry in recent:
                self._recent_row(entry)

        for child in self.locs.winfo_children():
            child.destroy()
        if not registrations:
            ttk.Label(
                self.locs,
                text="No locations registered. Use Add File or Add Folder to begin.",
                style="Muted.TLabel",
            ).pack(anchor="w")
            return
        for i, reg in enumerate(registrations):
            shell = tk.Frame(self.locs, bg=self.colors["shadow"])
            shell.grid(row=i // 2, column=i % 2, sticky="nsew", padx=(0, 12), pady=(0, 12))
            self.locs.columnconfigure(0, weight=1)
            self.locs.columnconfigure(1, weight=1)
            card = tk.Frame(shell, bg=self.colors["card"])
            card.pack(fill=tk.BOTH, expand=True, padx=1, pady=(0, 1))
            stripe = tk.Frame(
                card,
                bg=self.colors["success"] if reg.is_available else self.colors["danger"],
                width=4,
            )
            stripe.pack(side=tk.LEFT, fill=tk.Y)
            stripe.pack_propagate(False)
            body = tk.Frame(card, bg=self.colors["card"], padx=14, pady=12)
            body.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            status = "Available" if reg.is_available else "Unavailable"
            tk.Label(
                body,
                text=reg.path,
                bg=self.colors["card"],
                fg=self.colors["heading"],
                font=("Segoe UI Semibold", 10),
                wraplength=420,
                justify="left",
                anchor="w",
            ).pack(fill=tk.X)
            tk.Label(
                body,
                text=f"{reg.kind.title()}  ·  {reg.entry_count} indexed  ·  {status}"
                + (f"  ·  {reg.category_name}" if reg.category_name else ""),
                bg=self.colors["card"],
                fg=self.colors["muted"],
                font=("Segoe UI", 9),
                anchor="w",
            ).pack(fill=tk.X, pady=(4, 8))
            ttk.Button(
                body,
                text="View in catalog",
                command=lambda r=reg: self.on_open_location(r.id),
            ).pack(anchor="w")

    def _recent_row(self, entry: Entry) -> None:
        row = tk.Frame(self.recent_box, bg=self.colors["card"], padx=10, pady=6)
        row.pack(fill=tk.X, pady=3)
        ttk.Button(
            row, text=entry.name, command=lambda e=entry: self.on_open_recent(e.id)
        ).pack(side=tk.LEFT)
        tk.Label(
            row,
            text=entry.path,
            bg=self.colors["card"],
            fg=self.colors["muted"],
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(side=tk.LEFT, padx=12, fill=tk.X, expand=True)

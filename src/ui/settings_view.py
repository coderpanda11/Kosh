"""Appearance and behavior settings."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Callable


class SettingsView(ttk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        settings: dict[str, Any],
        on_change: Callable[[dict[str, Any]], None],
    ):
        super().__init__(master)
        self.on_change = on_change
        ttk.Label(self, text="Settings", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(
            self,
            text="Preferences are stored in the portable data folder next to Kosh.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 16))

        self.theme_var = tk.StringVar(value=settings.get("theme", "light"))
        box = ttk.Labelframe(self, text="Appearance", padding=12)
        box.pack(fill=tk.X, pady=4)
        ttk.Radiobutton(
            box, text="Light", value="light", variable=self.theme_var, command=self._save
        ).pack(anchor="w")
        ttk.Radiobutton(
            box, text="Dark", value="dark", variable=self.theme_var, command=self._save
        ).pack(anchor="w")

        box2 = ttk.Labelframe(self, text="Behavior", padding=12)
        box2.pack(fill=tk.X, pady=12)
        self.recent_var = tk.BooleanVar(value=bool(settings.get("record_recent", True)))
        self.exec_var = tk.BooleanVar(value=bool(settings.get("confirm_executables", True)))
        ttk.Checkbutton(
            box2,
            text="Remember recently opened items on the dashboard",
            variable=self.recent_var,
            command=self._save,
        ).pack(anchor="w")
        ttk.Checkbutton(
            box2,
            text="Warn before opening executables and scripts",
            variable=self.exec_var,
            command=self._save,
        ).pack(anchor="w", pady=(6, 0))

        ttk.Label(
            self,
            text="Kosh never connects to the internet. There are no online updates, "
            "accounts, or telemetry settings. Forks can replace assets/logo.png and "
            "edit assets/branding.json to change the name, tagline, and logo.",
            style="Muted.TLabel",
            wraplength=640,
        ).pack(anchor="w", pady=16)

    def _save(self) -> None:
        self.on_change(
            {
                "theme": self.theme_var.get(),
                "record_recent": bool(self.recent_var.get()),
                "confirm_executables": bool(self.exec_var.get()),
            }
        )

    def sync(self, settings: dict[str, Any]) -> None:
        self.theme_var.set(settings.get("theme", "light"))
        self.recent_var.set(bool(settings.get("record_recent", True)))
        self.exec_var.set(bool(settings.get("confirm_executables", True)))

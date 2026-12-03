"""ttk themes for a calm professional office look — not default grey, not glossy."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

THEMES = {
    "light": {
        "bg": "#E8EDF3",
        "surface": "#F7F9FC",
        "sidebar": "#1A3348",
        "sidebar_text": "#F2F6FA",
        "sidebar_muted": "#9BB0C3",
        "sidebar_active": "#254A66",
        "sidebar_accent": "#C4A35A",
        "accent": "#1F6F8B",
        "accent_hover": "#185A70",
        "text": "#1C2834",
        "muted": "#5E6E7D",
        "border": "#C5D0DB",
        "danger": "#B42318",
        "success": "#2F6F4E",
        "warning": "#9A6700",
        "card": "#FFFFFF",
        "tree_odd": "#FFFFFF",
        "tree_even": "#F3F6FA",
        "select": "#D7E8F0",
        "entry_bg": "#FFFFFF",
        "status_bg": "#DDE3EB",
        "heading": "#1A3348",
        "toolbar": "#F7F9FC",
        "shadow": "#D0D7E0",
    },
    "dark": {
        "bg": "#121A22",
        "surface": "#1A2430",
        "sidebar": "#0E1620",
        "sidebar_text": "#E8EEF4",
        "sidebar_muted": "#8A9AAB",
        "sidebar_active": "#1E3348",
        "sidebar_accent": "#C4A35A",
        "accent": "#4F9BB5",
        "accent_hover": "#3D8299",
        "text": "#E4EBF1",
        "muted": "#9AA8B6",
        "border": "#2A3A4A",
        "danger": "#E08080",
        "success": "#7BC49A",
        "warning": "#E0B35A",
        "card": "#1C2834",
        "tree_odd": "#1A2430",
        "tree_even": "#16202A",
        "select": "#1F4A5C",
        "entry_bg": "#121A22",
        "status_bg": "#0E1620",
        "heading": "#F2F6FA",
        "toolbar": "#1A2430",
        "shadow": "#0A1016",
    },
}


def palette(theme: str) -> dict[str, str]:
    return THEMES["dark" if theme == "dark" else "light"]


def apply_theme(root: tk.Tk, theme: str) -> dict[str, str]:
    colors = palette(theme)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    root.configure(bg=colors["bg"])
    style.configure(".", background=colors["bg"], foreground=colors["text"])
    style.configure("TFrame", background=colors["bg"])
    style.configure("Surface.TFrame", background=colors["surface"])
    style.configure("Toolbar.TFrame", background=colors["toolbar"])
    style.configure("Card.TFrame", background=colors["card"])
    style.configure("Status.TFrame", background=colors["status_bg"])
    style.configure(
        "TLabel",
        background=colors["bg"],
        foreground=colors["text"],
        font=("Segoe UI", 10),
    )
    style.configure(
        "Surface.TLabel",
        background=colors["surface"],
        foreground=colors["text"],
        font=("Segoe UI", 10),
    )
    style.configure(
        "Toolbar.TLabel",
        background=colors["toolbar"],
        foreground=colors["muted"],
        font=("Segoe UI", 10),
    )
    style.configure(
        "Card.TLabel",
        background=colors["card"],
        foreground=colors["text"],
        font=("Segoe UI", 10),
    )
    style.configure(
        "Muted.TLabel",
        background=colors["bg"],
        foreground=colors["muted"],
        font=("Segoe UI", 9),
    )
    style.configure(
        "CardMuted.TLabel",
        background=colors["card"],
        foreground=colors["muted"],
        font=("Segoe UI", 9),
    )
    style.configure(
        "Heading.TLabel",
        background=colors["bg"],
        foreground=colors["heading"],
        font=("Segoe UI Semibold", 18),
    )
    style.configure(
        "Subhead.TLabel",
        background=colors["bg"],
        foreground=colors["heading"],
        font=("Segoe UI Semibold", 11),
    )
    style.configure(
        "CardValue.TLabel",
        background=colors["card"],
        foreground=colors["heading"],
        font=("Segoe UI Semibold", 22),
    )
    style.configure(
        "Status.TLabel",
        background=colors["status_bg"],
        foreground=colors["muted"],
        font=("Segoe UI", 9),
    )
    style.configure(
        "TButton",
        font=("Segoe UI", 10),
        padding=(14, 7),
        background=colors["card"],
        foreground=colors["text"],
        bordercolor=colors["border"],
        lightcolor=colors["card"],
        darkcolor=colors["border"],
        relief="flat",
    )
    style.map(
        "TButton",
        background=[("active", colors["select"]), ("pressed", colors["select"])],
        foreground=[("disabled", colors["muted"])],
        bordercolor=[("active", colors["accent"])],
    )
    style.configure(
        "Accent.TButton",
        background=colors["accent"],
        foreground="#FFFFFF",
        bordercolor=colors["accent"],
        lightcolor=colors["accent"],
        darkcolor=colors["accent"],
        font=("Segoe UI Semibold", 10),
        padding=(14, 7),
    )
    style.map(
        "Accent.TButton",
        background=[("active", colors["accent_hover"]), ("pressed", colors["accent_hover"])],
        foreground=[("active", "#FFFFFF")],
    )
    style.configure(
        "Danger.TButton",
        foreground=colors["danger"],
        bordercolor=colors["border"],
    )
    style.configure(
        "TEntry",
        fieldbackground=colors["entry_bg"],
        foreground=colors["text"],
        insertcolor=colors["text"],
        bordercolor=colors["border"],
        lightcolor=colors["border"],
        darkcolor=colors["border"],
        padding=8,
        font=("Segoe UI", 10),
    )
    style.configure(
        "Search.TEntry",
        fieldbackground=colors["entry_bg"],
        foreground=colors["text"],
        padding=(10, 9),
        font=("Segoe UI", 11),
    )
    style.map(
        "Search.TEntry",
        bordercolor=[("focus", colors["accent"])],
        lightcolor=[("focus", colors["accent"])],
        darkcolor=[("focus", colors["accent"])],
    )
    style.configure(
        "TCombobox",
        fieldbackground=colors["entry_bg"],
        foreground=colors["text"],
        background=colors["card"],
        arrowcolor=colors["text"],
        bordercolor=colors["border"],
        padding=5,
        font=("Segoe UI", 10),
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", colors["entry_bg"])],
        foreground=[("readonly", colors["text"])],
        bordercolor=[("focus", colors["accent"])],
    )
    style.configure(
        "TCheckbutton",
        background=colors["bg"],
        foreground=colors["text"],
        font=("Segoe UI", 10),
    )
    style.configure(
        "TRadiobutton",
        background=colors["bg"],
        foreground=colors["text"],
        font=("Segoe UI", 10),
    )
    style.configure(
        "TLabelframe",
        background=colors["bg"],
        foreground=colors["text"],
        bordercolor=colors["border"],
    )
    style.configure(
        "TLabelframe.Label",
        background=colors["bg"],
        foreground=colors["heading"],
        font=("Segoe UI Semibold", 10),
    )
    style.configure(
        "Treeview",
        background=colors["tree_odd"],
        fieldbackground=colors["tree_odd"],
        foreground=colors["text"],
        bordercolor=colors["border"],
        rowheight=30,
        font=("Segoe UI", 10),
    )
    style.configure(
        "Treeview.Heading",
        background=colors["surface"],
        foreground=colors["heading"],
        font=("Segoe UI Semibold", 9),
        bordercolor=colors["border"],
        relief="flat",
        padding=(6, 8),
    )
    style.map(
        "Treeview",
        background=[("selected", colors["select"])],
        foreground=[("selected", colors["text"])],
    )
    style.map(
        "Treeview.Heading",
        background=[("active", colors["select"])],
    )
    style.configure(
        "TScrollbar",
        background=colors["surface"],
        troughcolor=colors["bg"],
        bordercolor=colors["border"],
        arrowcolor=colors["muted"],
        relief="flat",
    )
    style.configure("TSeparator", background=colors["border"])
    style.configure(
        "TProgressbar",
        background=colors["accent"],
        troughcolor=colors["border"],
        bordercolor=colors["border"],
        thickness=8,
    )
    style.configure("TNotebook", background=colors["bg"], borderwidth=0)
    style.configure(
        "TNotebook.Tab",
        background=colors["surface"],
        foreground=colors["text"],
        padding=(12, 6),
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", colors["select"])],
    )
    return colors

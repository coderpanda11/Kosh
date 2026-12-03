"""Modal dialogs for registration, metadata, confirmations, and about."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable

from config import APP_NAME, APP_VERSION
from models import Category, Entry, Registration
from utils import (
    REPARSE_REFUSED,
    format_size,
    format_timestamp,
    is_drive_root,
    is_path_reparse_point,
    parse_tags,
)


def center_on_parent(window: tk.Toplevel, parent: tk.Tk | tk.Toplevel) -> None:
    window.update_idletasks()
    pw = parent.winfo_width()
    ph = parent.winfo_height()
    px = parent.winfo_rootx()
    py = parent.winfo_rooty()
    w = window.winfo_width()
    h = window.winfo_height()
    window.geometry(f"+{px + (pw - w) // 2}+{py + (ph - h) // 2}")


def confirm(parent: tk.Misc, title: str, message: str) -> bool:
    return messagebox.askyesno(title, message, parent=parent)


def show_error(parent: tk.Misc, message: str, title: str = APP_NAME) -> None:
    messagebox.showerror(title, message, parent=parent)


def show_info(parent: tk.Misc, message: str, title: str = APP_NAME) -> None:
    messagebox.showinfo(title, message, parent=parent)


def warn_executable(parent: tk.Misc, path: str) -> bool:
    name = os.path.basename(path)
    return messagebox.askyesno(
        "Open executable or script?",
        f"'{name}' looks like an executable or script.\n\n"
        "Kosh will ask Windows to launch it with the associated application.\n"
        "Only continue if you trust this file.\n\nOpen it?",
        parent=parent,
        icon="warning",
    )


class RegistrationDialog(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Tk,
        kind: str,
        categories: list[Category],
        initial_path: str = "",
        colors: dict[str, str] | None = None,
    ):
        super().__init__(parent)
        self.result: dict[str, Any] | None = None
        self.kind = kind
        self.title("Add Folder" if kind == "folder" else "Add File")
        self.transient(parent)
        self.resizable(False, False)
        self.configure(bg=colors["bg"] if colors else None)

        pad = {"padx": 14, "pady": 6}
        body = ttk.Frame(self, padding=16)
        body.pack(fill=tk.BOTH, expand=True)

        ttk.Label(body, text="Path").grid(row=0, column=0, sticky="w")
        path_row = ttk.Frame(body)
        path_row.grid(row=1, column=0, columnspan=2, sticky="ew", **pad)
        self.path_var = tk.StringVar(value=initial_path)
        ttk.Entry(path_row, textvariable=self.path_var, width=56).pack(
            side=tk.LEFT, fill=tk.X, expand=True
        )
        ttk.Button(path_row, text="Browse…", command=self._browse).pack(
            side=tk.LEFT, padx=(8, 0)
        )

        ttk.Label(body, text="Category").grid(row=2, column=0, sticky="w")
        self.category_var = tk.StringVar(value="Uncategorized")
        names = [c.name for c in categories] or ["Uncategorized"]
        self._categories = {c.name: c.id for c in categories}
        combo = ttk.Combobox(
            body, textvariable=self.category_var, values=names, state="readonly", width=40
        )
        combo.grid(row=3, column=0, sticky="w", **pad)
        if "Uncategorized" in names:
            self.category_var.set("Uncategorized")

        ttk.Label(body, text="Tags (comma separated)").grid(row=4, column=0, sticky="w")
        self.tags_var = tk.StringVar()
        ttk.Entry(body, textvariable=self.tags_var, width=56).grid(
            row=5, column=0, sticky="ew", **pad
        )

        ttk.Label(body, text="Description").grid(row=6, column=0, sticky="w")
        self.desc = tk.Text(body, height=4, width=56, wrap="word")
        self.desc.grid(row=7, column=0, sticky="ew", **pad)

        self.fav_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(body, text="Add to favorites", variable=self.fav_var).grid(
            row=8, column=0, sticky="w", **pad
        )

        buttons = ttk.Frame(body)
        buttons.grid(row=9, column=0, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side=tk.RIGHT)
        ttk.Button(
            buttons, text="Register", style="Accent.TButton", command=self._ok
        ).pack(side=tk.RIGHT, padx=(0, 8))

        self.bind("<Return>", lambda _e: self._ok())
        self.bind("<Escape>", lambda _e: self.destroy())
        self.grab_set()
        center_on_parent(self, parent)
        self.path_var.set(initial_path)

    def _browse(self) -> None:
        if self.kind == "folder":
            chosen = filedialog.askdirectory(parent=self, title="Select folder")
        else:
            chosen = filedialog.askopenfilename(parent=self, title="Select file")
        if chosen:
            self.path_var.set(os.path.normpath(chosen))

    def _ok(self) -> None:
        path = self.path_var.get().strip().strip('"')
        if not path:
            show_error(self, "Enter or browse to a path.")
            return
        if self.kind == "folder" and not os.path.isdir(path):
            show_error(self, "That path is not an accessible folder.")
            return
        if self.kind == "file" and not os.path.isfile(path):
            show_error(self, "That path is not an accessible file.")
            return
        if is_path_reparse_point(path):
            show_error(self, REPARSE_REFUSED)
            return
        if self.kind == "folder" and is_drive_root(path):
            if not messagebox.askyesno(
                "Register an entire drive?",
                "That path is a drive root. Kosh will index every accessible "
                "folder under it. This can take a long time and produce a large catalog.\n\n"
                "Continue?",
                parent=self,
                icon="warning",
            ):
                return
        cat_name = self.category_var.get()
        self.result = {
            "path": path,
            "kind": self.kind,
            "category_id": self._categories.get(cat_name),
            "description": self.desc.get("1.0", "end").strip() or None,
            "favorite": bool(self.fav_var.get()),
            "tags_text": self.tags_var.get(),
        }
        self.destroy()


class MetadataDialog(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Tk,
        entry: Entry,
        categories: list[Category],
        colors: dict[str, str] | None = None,
    ):
        super().__init__(parent)
        self.result: dict[str, Any] | None = None
        self.title(entry.name)
        self.transient(parent)
        self.resizable(False, False)
        body = ttk.Frame(self, padding=16)
        body.pack(fill=tk.BOTH, expand=True)

        info = [
            ("Path", entry.path),
            ("Type", entry.kind.title()),
            ("Extension", entry.extension or "—"),
            ("Size", format_size(entry.size_bytes)),
            ("Modified", format_timestamp(entry.mtime)),
            ("Indexed", format_timestamp(entry.last_indexed_at)),
            ("Available", "Yes" if entry.is_available else "No"),
        ]
        for i, (label, value) in enumerate(info):
            ttk.Label(body, text=label, style="Muted.TLabel").grid(
                row=i, column=0, sticky="nw", padx=(0, 12), pady=2
            )
            ttk.Label(body, text=str(value), wraplength=480).grid(
                row=i, column=1, sticky="w", pady=2
            )

        row = len(info)
        ttk.Label(body, text="Category").grid(row=row, column=0, sticky="w", pady=(10, 2))
        self._categories = {c.name: c.id for c in categories}
        names = [c.name for c in categories]
        current = entry.category_name or "Uncategorized"
        self.category_var = tk.StringVar(value=current if current in names else "")
        ttk.Combobox(
            body, textvariable=self.category_var, values=names, state="readonly", width=40
        ).grid(row=row, column=1, sticky="w", pady=(10, 2))

        ttk.Label(body, text="Tags").grid(row=row + 1, column=0, sticky="w")
        self.tags_var = tk.StringVar(value=", ".join(entry.tags))
        ttk.Entry(body, textvariable=self.tags_var, width=48).grid(
            row=row + 1, column=1, sticky="ew", pady=4
        )

        ttk.Label(body, text="Description").grid(row=row + 2, column=0, sticky="nw")
        self.desc = tk.Text(body, height=4, width=48, wrap="word")
        self.desc.grid(row=row + 2, column=1, sticky="ew", pady=4)
        if entry.description:
            self.desc.insert("1.0", entry.description)

        self.fav_var = tk.BooleanVar(value=entry.is_favorite)
        ttk.Checkbutton(body, text="Favorite", variable=self.fav_var).grid(
            row=row + 3, column=1, sticky="w", pady=4
        )

        buttons = ttk.Frame(body)
        buttons.grid(row=row + 4, column=1, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="Close", command=self.destroy).pack(side=tk.RIGHT)
        ttk.Button(
            buttons, text="Save", style="Accent.TButton", command=self._save
        ).pack(side=tk.RIGHT, padx=(0, 8))
        self.grab_set()
        center_on_parent(self, parent)

    def _save(self) -> None:
        cat = self.category_var.get()
        self.result = {
            "category_id": self._categories.get(cat),
            "description": self.desc.get("1.0", "end").strip() or None,
            "favorite": bool(self.fav_var.get()),
            "tags_text": self.tags_var.get(),
            "tags": parse_tags(self.tags_var.get()),
        }
        self.destroy()


class RemapDialog(tk.Toplevel):
    def __init__(self, parent: tk.Tk, registration: Registration):
        super().__init__(parent)
        self.result: str | None = None
        self.title("Remap registered location")
        self.transient(parent)
        self.resizable(False, False)
        body = ttk.Frame(self, padding=16)
        body.pack(fill=tk.BOTH, expand=True)
        ttk.Label(
            body,
            text="Use this when a drive letter or folder moved but the files are the same.",
            wraplength=460,
            style="Muted.TLabel",
        ).pack(anchor="w")
        ttk.Label(body, text="Current path").pack(anchor="w", pady=(12, 2))
        ttk.Label(body, text=registration.path, wraplength=460).pack(anchor="w")
        ttk.Label(body, text="New path").pack(anchor="w", pady=(12, 2))
        row = ttk.Frame(body)
        row.pack(fill=tk.X)
        self.path_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.path_var, width=52).pack(
            side=tk.LEFT, fill=tk.X, expand=True
        )
        ttk.Button(row, text="Browse…", command=self._browse).pack(side=tk.LEFT, padx=8)
        buttons = ttk.Frame(body)
        buttons.pack(fill=tk.X, pady=(16, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side=tk.RIGHT)
        ttk.Button(
            buttons, text="Remap", style="Accent.TButton", command=self._ok
        ).pack(side=tk.RIGHT, padx=8)
        self.grab_set()
        center_on_parent(self, parent)

    def _browse(self) -> None:
        chosen = filedialog.askdirectory(parent=self, title="New folder location")
        if chosen:
            self.path_var.set(os.path.normpath(chosen))

    def _ok(self) -> None:
        path = self.path_var.get().strip().strip('"')
        if not path:
            show_error(self, "Choose the new location.")
            return
        self.result = path
        self.destroy()


def prompt_text(parent: tk.Tk, title: str, label: str, initial: str = "") -> str | None:
    win = tk.Toplevel(parent)
    win.title(title)
    win.transient(parent)
    win.resizable(False, False)
    result: dict[str, str | None] = {"value": None}
    body = ttk.Frame(win, padding=16)
    body.pack(fill=tk.BOTH, expand=True)
    ttk.Label(body, text=label).pack(anchor="w")
    var = tk.StringVar(value=initial)
    entry = ttk.Entry(body, textvariable=var, width=40)
    entry.pack(fill=tk.X, pady=8)
    entry.focus_set()

    def ok() -> None:
        text = var.get().strip()
        if not text:
            show_error(win, "A name is required.")
            return
        result["value"] = text
        win.destroy()

    buttons = ttk.Frame(body)
    buttons.pack(fill=tk.X)
    ttk.Button(buttons, text="Cancel", command=win.destroy).pack(side=tk.RIGHT)
    ttk.Button(buttons, text="Save", style="Accent.TButton", command=ok).pack(
        side=tk.RIGHT, padx=8
    )
    win.bind("<Return>", lambda _e: ok())
    win.grab_set()
    center_on_parent(win, parent)
    parent.wait_window(win)
    return result["value"]


def about_dialog(parent: tk.Tk) -> None:
    messagebox.showinfo(
        f"About {APP_NAME}",
        f"{APP_NAME} {APP_VERSION}\n\n"
        "Offline portable catalog for files and folders on this computer.\n"
        "Original files are never moved, renamed, or deleted by Kosh.\n\n"
        "The catalog database and its backups may contain filenames, folder "
        "paths, tags and descriptions. Ordinary SQLite storage is not encryption.",
        parent=parent,
    )

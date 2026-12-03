"""Kosh entry point."""

from __future__ import annotations

import sys
from pathlib import Path

# Do not prepend paths when frozen. PyInstaller loads modules from its PYZ
# archive; inserting _internal on sys.path makes "import config" look for a
# loose config.py on disk and fail with ModuleNotFoundError.
if not getattr(sys, "frozen", False):
    SRC = Path(__file__).resolve().parent
    if str(SRC) not in sys.path:
        sys.path.insert(0, str(SRC))

import tkinter as tk
from tkinter import messagebox

from config import APP_NAME, load_settings
from database import Database
from logging_setup import setup_logging
from paths import DataDirectoryError, database_path, ensure_writable_layout
from ui.main_window import MainWindow


def main() -> int:
    try:
        ensure_writable_layout()
    except DataDirectoryError as exc:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(APP_NAME, str(exc))
        root.destroy()
        return 1

    logger = setup_logging()
    logger.info("%s starting", APP_NAME)
    settings = load_settings()
    db = Database(database_path())
    root = tk.Tk()
    MainWindow(root, db, settings)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

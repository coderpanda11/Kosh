"""GUI smoke test. Does not click through every control; starts and destroys the window."""

from __future__ import annotations

import tkinter as tk
import unittest

from helpers import TempDbTest, make_tree
from config import APP_NAME, load_settings
from ui.main_window import MainWindow


class GuiSmokeTests(TempDbTest):
    def test_main_window_starts(self) -> None:
        make_tree(self.tree, {"a.txt": "a"})
        self.register(self.tree, "folder")
        root = tk.Tk()
        root.withdraw()
        try:
            window = MainWindow(root, self.db, load_settings())
            root.update_idletasks()
            root.update()
            self.assertEqual(root.title(), APP_NAME)
            self.assertTrue(hasattr(window.sidebar, "_logo_image"))
            window.scan_manager.shutdown(timeout=1.0)
            if window._poll_after:
                root.after_cancel(window._poll_after)
                window._poll_after = None
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass

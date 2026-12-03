"""Main Kosh window: layout, navigation, search, and scan event pump."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, ttk
from typing import Any

from backup import BackupError, create_backup, list_backup_files, restore_backup, validate_backup_file
from config import APP_NAME, QUEUE_POLL_MS, SEARCH_DEBOUNCE_MS, SEARCH_PAGE_SIZE, save_settings
from database import Database
from file_operations import FileOperationError, inspect_path, open_containing_folder, open_path
from models import SearchQuery
from search import SEARCH_HINTS, SEARCH_MODES, mode_key, mode_label
from paths import backups_dir
from scan_manager import ScanBusyError, ScanManager
from ui.backup_view import BackupView
from ui.categories_view import CategoriesView
from ui.dashboard import DashboardView
from ui.dialogs import (
    MetadataDialog,
    RegistrationDialog,
    RemapDialog,
    about_dialog,
    confirm,
    prompt_text,
    show_error,
    show_info,
    warn_executable,
)
from ui.registrations_view import RegistrationsView
from ui.results_view import ResultsView
from ui.scan_view import ScanView
from ui.settings_view import SettingsView
from ui.sidebar import Sidebar
from ui.styles import apply_theme
from utils import is_executable_or_script, normalize_path_key
from logging_setup import get_logger

logger = get_logger()


class MainWindow:
    def __init__(self, root: tk.Tk, db: Database, settings: dict[str, Any]):
        self.root = root
        self.db = db
        self.settings = settings
        self.scan_manager = ScanManager(db.db_path)
        self.colors = apply_theme(root, settings.get("theme", "light"))
        self.query = SearchQuery(
            limit=int(settings.get("page_size", SEARCH_PAGE_SIZE)),
            mode=str(settings.get("search_mode") or "all"),
        )
        self.nav = "dashboard"
        self._search_after: str | None = None
        self._poll_after: str | None = None
        self._context: tk.Menu | None = None

        root.title(APP_NAME)
        width = int(settings.get("window_width") or 1280)
        height = int(settings.get("window_height") or 800)
        root.geometry(f"{width}x{height}")
        root.minsize(960, 600)
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        self._build()
        self._show("dashboard")
        self.refresh_dashboard()
        self._set_status("Ready")
        self._poll_scan()

    def _build(self) -> None:
        self.root.columnconfigure(1, weight=1)
        self.root.rowconfigure(0, weight=1)

        self.sidebar = Sidebar(self.root, self.colors, self._on_nav)
        self.sidebar.grid(row=0, column=0, rowspan=3, sticky="nsw")

        shell = ttk.Frame(self.root)
        shell.grid(row=0, column=1, sticky="nsew")
        shell.columnconfigure(0, weight=1)
        shell.rowconfigure(1, weight=1)

        top = ttk.Frame(shell, style="Toolbar.TFrame", padding=(16, 12, 16, 10))
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(1, weight=1)
        self._search_hint = SEARCH_HINTS.get(self.query.mode, SEARCH_HINTS["all"])
        self._search_placeholder = True
        self.search_var = tk.StringVar(value=self._search_hint)
        self._search_icon = tk.Label(
            top,
            text="\uE721",
            font=("Segoe MDL2 Assets", 12),
            bg=self.colors["toolbar"],
            fg=self.colors["muted"],
        )
        self._search_icon.grid(row=0, column=0, padx=(0, 8))
        search = ttk.Entry(top, textvariable=self.search_var, style="Search.TEntry")
        search.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        search.bind("<KeyRelease>", self._on_search_key)
        search.bind("<Return>", lambda _e: self._run_search())
        search.bind("<FocusIn>", self._search_focus_in)
        search.bind("<FocusOut>", self._search_focus_out)
        self.search_entry = search
        self.mode_var = tk.StringVar(value=mode_label(self.query.mode))
        self._mode_combo = ttk.Combobox(
            top,
            textvariable=self.mode_var,
            values=[label for _key, label in SEARCH_MODES],
            state="readonly",
            width=24,
        )
        self._mode_combo.grid(row=0, column=2, padx=(0, 12))
        self._mode_combo.bind("<<ComboboxSelected>>", self._on_mode_change)
        ttk.Button(
            top, text="Add File", style="Accent.TButton", command=lambda: self._add("file")
        ).grid(row=0, column=3, padx=3)
        ttk.Button(top, text="Add Folder", command=lambda: self._add("folder")).grid(
            row=0, column=4, padx=3
        )
        ttk.Button(top, text="Refresh", command=self._refresh_clicked).grid(
            row=0, column=5, padx=3
        )

        self.content = ttk.Frame(shell, padding=(16, 4, 16, 8))
        self.content.grid(row=1, column=0, sticky="nsew")
        self.content.columnconfigure(0, weight=1)
        self.content.rowconfigure(0, weight=1)

        self.dashboard = DashboardView(
            self.content, self.colors, self._open_entry, self._open_registration_results
        )
        self.results = ResultsView(
            self.content,
            on_open=self._open_entry,
            on_context=self._show_context,
            on_page=self._change_page,
            on_sort=self._change_sort,
            on_filter_change=self._filters_changed,
            on_remove=self._remove_selected,
            colors=self.colors,
        )
        self.registrations = RegistrationsView(
            self.content,
            on_rescan=self._rescan_one,
            on_remap=self._remap,
            on_remove=self._remove_registration,
            on_edit=self._edit_registration,
            on_open=self._open_registration_results,
        )
        self.categories = CategoriesView(
            self.content,
            on_add=self._add_category,
            on_rename=self._rename_category,
            on_delete=self._delete_category,
            on_filter=self._filter_category,
        )
        self.scans = ScanView(
            self.content,
            on_rescan_all=self._rescan_all,
            on_cancel=self._cancel_scan,
        )
        self.settings_view = SettingsView(self.content, self.settings, self._update_settings)
        self.backup_view = BackupView(
            self.content,
            on_backup=self._backup,
            on_export=self._export_backup,
            on_restore=self._restore_from_dialog,
            on_restore_selected=self._restore_path,
            on_validate=self._validate_db,
        )
        self._views = {
            "dashboard": self.dashboard,
            "files": self.results,
            "folders": self.results,
            "favorites": self.results,
            "locations": self.registrations,
            "categories": self.categories,
            "scans": self.scans,
            "settings": self.settings_view,
            "backup": self.backup_view,
        }

        hairline = tk.Frame(self.root, bg=self.colors.get("border", "#C5D0DB"), height=1)
        hairline.grid(row=1, column=1, sticky="ew")
        self._status_hairline = hairline
        status = ttk.Frame(self.root, style="Status.TFrame", padding=(12, 7))
        status.grid(row=2, column=1, sticky="ew")
        self.status_var = tk.StringVar(value="Ready")
        self.count_var = tk.StringVar(value="")
        self.scan_var = tk.StringVar(value="Idle")
        self.index_var = tk.StringVar(value="")
        ttk.Label(status, textvariable=self.status_var, style="Status.TLabel").pack(
            side=tk.LEFT
        )
        ttk.Label(status, textvariable=self.count_var, style="Status.TLabel").pack(
            side=tk.LEFT, padx=16
        )
        ttk.Label(status, textvariable=self.index_var, style="Status.TLabel").pack(
            side=tk.LEFT, padx=8
        )
        self.cancel_btn = ttk.Button(status, text="Cancel scan", command=self._cancel_scan)
        ttk.Label(status, textvariable=self.scan_var, style="Status.TLabel").pack(
            side=tk.RIGHT
        )

        self._context = tk.Menu(self.root, tearoff=0)
        self._context.add_command(label="Open", command=self._ctx_open)
        self._context.add_command(label="Open containing folder", command=self._ctx_folder)
        self._context.add_separator()
        self._context.add_command(label="Copy full path", command=self._ctx_copy_path)
        self._context.add_command(label="Copy filename", command=self._ctx_copy_name)
        self._context.add_separator()
        self._context.add_command(label="Details…", command=self._ctx_details)
        self._context.add_command(label="Toggle favorite", command=self._ctx_favorite)
        self._context.add_command(label="Check availability", command=self._ctx_check)
        self._context.add_separator()
        self._context.add_command(
            label="Remove from Kosh", command=self._remove_selected
        )
        self._ctx_remove_index = self._context.index("end")
        self._ctx_id: int | None = None

    def _show(self, name: str) -> None:
        for view in set(self._views.values()):
            view.grid_forget()
        view = self._views[name]
        view.grid(row=0, column=0, sticky="nsew")
        self.nav = name
        self.sidebar.set_active(name)

    def _on_nav(self, key: str) -> None:
        if key == "about":
            about_dialog(self.root)
            return
        self.query.offset = 0
        self.query.path_contains = None
        if key == "files":
            self.query.kind = "file"
            self.query.favorites_only = False
            self.query.category_id = None
            self._reset_result_filters()
            self.results.set_title("All Files", "Indexed files from registered locations.")
            self._show("files")
            self._run_search()
        elif key == "folders":
            self.query.kind = "folder"
            self.query.favorites_only = False
            self.query.category_id = None
            self._reset_result_filters()
            self.results.set_title("All Folders", "Indexed folders from registered locations.")
            self._show("folders")
            self._run_search()
        elif key == "favorites":
            self.query.kind = None
            self.query.favorites_only = True
            self.query.category_id = None
            self._reset_result_filters()
            self.results.set_title("Favorites", "Items you marked as favorites.")
            self._show("favorites")
            self._run_search()
        elif key == "dashboard":
            self._show("dashboard")
            self.refresh_dashboard()
        elif key == "locations":
            self._show("locations")
            self.registrations.render(self.db.list_registrations())
        elif key == "categories":
            self._show("categories")
            self.categories.render(self.db.list_categories())
        elif key == "scans":
            self._show("scans")
            self.scans.render(self.db.list_scans())
        elif key == "settings":
            self._show("settings")
        elif key == "backup":
            self._show("backup")
            self._refresh_backups()

    def _reset_result_filters(self) -> None:
        self.results.ext_var.set("Any")
        self.results.cat_var.set("Any")
        self.results.tag_var.set("Any")
        self.results.avail_var.set("Any")

    def _search_text(self) -> str:
        if getattr(self, "_search_placeholder", False):
            return ""
        return self.search_var.get()

    def _search_focus_in(self, _event: tk.Event) -> None:
        if self._search_placeholder:
            self.search_var.set("")
            self._search_placeholder = False

    def _search_focus_out(self, _event: tk.Event) -> None:
        if not self.search_var.get().strip():
            self._search_placeholder = True
            self.search_var.set(self._search_hint)

    def _on_mode_change(self, _event: tk.Event | None = None) -> None:
        mode = mode_key(self.mode_var.get())
        self.query.mode = mode
        self.settings["search_mode"] = mode
        save_settings(self.settings)
        hint = SEARCH_HINTS.get(mode, SEARCH_HINTS["all"])
        if self._search_placeholder:
            self._search_hint = hint
            self.search_var.set(hint)
        else:
            self._search_hint = hint
        self.query.offset = 0
        self._run_search()

    def _on_search_key(self, _event: tk.Event) -> None:
        if self._search_placeholder:
            return
        if self._search_after:
            self.root.after_cancel(self._search_after)
        self._search_after = self.root.after(SEARCH_DEBOUNCE_MS, self._run_search)

    def _filters_changed(self) -> None:
        self.query.offset = 0
        self._run_search()

    def _change_page(self, offset: int) -> None:
        self.query.offset = offset
        self._run_search()

    def _change_sort(self, column: str) -> None:
        if self.query.sort == column:
            self.query.descending = not self.query.descending
        else:
            self.query.sort = column
            self.query.descending = column in ("size", "mtime", "indexed")
        self.query.offset = 0
        self._run_search()

    def _apply_result_filters(self) -> None:
        filters = self.results.current_filters()
        self.query.extension = filters.get("extension")
        tag = filters.get("tag")
        self.query.tag = tag
        avail = filters.get("availability")
        self.query.availability = avail
        cat_name = filters.get("category")
        if cat_name:
            cat = self.db.get_category_by_name(cat_name)
            self.query.category_id = cat.id if cat else None
        else:
            self.query.category_id = None

    def _run_search(self) -> None:
        self._search_after = None
        self.query.text = self._search_text()
        self.query.mode = mode_key(self.mode_var.get())
        if self.nav == "dashboard" and self.query.text.strip():
            self.query.kind = None
            self.query.favorites_only = False
            self.results.set_title("Search results", "Matches from the local catalog.")
            self._show("files")
        if self.nav not in ("files", "folders", "favorites"):
            if self.query.text.strip():
                self.query.kind = None
                self.query.favorites_only = False
                self.results.set_title("Search results", "Matches from the local catalog.")
                self._show("files")
            else:
                return
        self._apply_result_filters()
        cats = [c.name for c in self.db.list_categories()]
        exts = [e for e, _n in self.db.list_extensions()]
        tags = self.db.list_tags()
        self.results.set_filter_choices(exts, cats, tags)
        page = self.db.search(self.query)
        self.results.render(page)
        self.count_var.set(f"{page.total} results")
        self._update_index_count()

    def refresh_dashboard(self) -> None:
        stats = self.db.dashboard_stats()
        recent = self.db.recent_entries() if self.settings.get("record_recent", True) else []
        self.dashboard.render(stats, recent, self.db.list_registrations())
        self._update_index_count()

    def _update_index_count(self) -> None:
        self.index_var.set(f"{self.db.indexed_count()} indexed")

    def _set_status(self, text: str) -> None:
        self.status_var.set(text)

    def _add(self, kind: str) -> None:
        if self.scan_manager.busy:
            show_error(self.root, "Wait for the current scan to finish.")
            return
        dlg = RegistrationDialog(self.root, kind, self.db.list_categories(), colors=self.colors)
        self.root.wait_window(dlg)
        if not dlg.result:
            return
        data = dlg.result
        key = normalize_path_key(data["path"])
        if self.db.get_registration_by_key(key):
            show_error(self.root, "That location is already registered.")
            return
        try:
            self.scan_manager.register_and_scan(
                path=data["path"],
                kind=data["kind"],
                category_id=data["category_id"],
                description=data["description"],
                favorite=data["favorite"],
                tags_text=data["tags_text"],
            )
        except ScanBusyError as exc:
            show_error(self.root, str(exc))
            return
        self._set_scan_busy(True, "Indexing…")
        self._on_nav("scans")

    def _refresh_clicked(self) -> None:
        """Reload the current view from SQLite. Filesystem rescan is explicit."""
        if self.nav in ("files", "folders", "favorites"):
            self._run_search()
        elif self.nav == "dashboard":
            self.refresh_dashboard()
        elif self.nav == "locations":
            self.registrations.render(self.db.list_registrations())
        elif self.nav == "categories":
            self.categories.render(self.db.list_categories())
        elif self.nav == "scans":
            self.scans.render(self.db.list_scans())
        elif self.nav == "backup":
            self._refresh_backups()
        self._update_index_count()
        self._set_status("Catalog reloaded")

    def _rescan_all(self) -> None:
        if self.scan_manager.busy:
            show_error(self.root, "A scan is already running.")
            return
        if not self.db.list_registrations():
            show_info(self.root, "Register a file or folder first.")
            return
        try:
            self.scan_manager.rescan()
        except ScanBusyError as exc:
            show_error(self.root, str(exc))
            return
        self._set_scan_busy(True, "Rescanning…")

    def _rescan_one(self, registration_id: int) -> None:
        if self.scan_manager.busy:
            show_error(self.root, "A scan is already running.")
            return
        try:
            self.scan_manager.rescan(registration_id)
        except ScanBusyError as exc:
            show_error(self.root, str(exc))
            return
        self._set_scan_busy(True, "Rescanning…")

    def _cancel_scan(self) -> None:
        if self.scan_manager.busy:
            self.scan_manager.cancel()
            self._set_status("Cancelling scan…")

    def _set_scan_busy(self, busy: bool, label: str | None = None) -> None:
        if busy:
            self.scan_var.set(label or "Scanning…")
            self.cancel_btn.pack(side=tk.RIGHT, padx=8)
            self.scans.set_status(label or "Scanning…")
            self.scans.progress.configure(mode="indeterminate")
            self.scans.progress.start(12)
        else:
            self.scan_var.set("Idle")
            self.cancel_btn.pack_forget()
            self.scans.progress.stop()
            self.scans.set_status("Idle", 0)

    def _poll_scan(self) -> None:
        for event in self.scan_manager.drain():
            kind = event.kind
            data = event.payload
            if kind == "started":
                self._set_status(f"Scanning {data.get('path', '')}")
                self._set_scan_busy(True, "Scanning…")
            elif kind == "progress":
                scanned = data.get("scanned", 0)
                self.scan_var.set(f"Scanning… {scanned} items")
                self.scans.set_status(
                    f"Scanning {data.get('path', '')} — {scanned} items",
                    scanned,
                )
            elif kind == "finished":
                status = data.get("status")
                msg = data.get("message")
                files = data.get("files", 0)
                folders = data.get("folders", 0)
                if status == "completed":
                    self._set_status(f"Scan complete — {files} files, {folders} folders")
                elif status == "cancelled":
                    self._set_status(msg or "Scan cancelled")
                else:
                    self._set_status(msg or "Scan finished with errors")
                self.scans.render(self.db.list_scans())
            elif kind == "duplicate":
                show_error(self.root, data.get("message", "Already registered."))
            elif kind == "error":
                show_error(self.root, data.get("message", "Scan error."))
            elif kind == "idle":
                self._set_scan_busy(False)
                self.refresh_dashboard()
                if self.nav in ("files", "folders", "favorites"):
                    self._run_search()
                elif self.nav == "locations":
                    self.registrations.render(self.db.list_registrations())
                elif self.nav == "scans":
                    self.scans.render(self.db.list_scans())
        self._poll_after = self.root.after(QUEUE_POLL_MS, self._poll_scan)

    def _open_entry(self, entry_id: int) -> None:
        entry = self.db.get_entry(entry_id)
        if not entry:
            return
        status = inspect_path(entry.path)
        if not status.exists:
            show_error(self.root, "The original path is not accessible.")
            return
        if self.settings.get("confirm_executables", True) and is_executable_or_script(entry.path):
            if not warn_executable(self.root, entry.path):
                return
        try:
            open_path(entry.path)
        except FileOperationError as exc:
            show_error(self.root, str(exc))
            return
        if self.settings.get("record_recent", True):
            self.db.record_access(entry_id)

    def _open_registration_results(self, registration_id: int) -> None:
        reg = self.db.get_registration(registration_id)
        if not reg:
            return
        self.query = SearchQuery(
            path_contains=reg.path,
            limit=self.query.limit,
            mode=self.query.mode,
        )
        self.results.set_title(reg.path, "Indexed items under this registration.")
        self._show("files")
        self._run_search()

    def _show_context(self, entry_id: int, x: int, y: int) -> None:
        self._ctx_id = entry_id
        n = len(self.results.selected_ids())
        label = "Remove from Kosh" if n <= 1 else f"Remove {n} items from Kosh"
        if self._context:
            self._context.entryconfigure(self._ctx_remove_index, label=label)
            self._context.tk_popup(x, y)

    def _ctx_entry(self):
        if self._ctx_id is None:
            return None
        return self.db.get_entry(self._ctx_id)

    def _ctx_open(self) -> None:
        if self._ctx_id:
            self._open_entry(self._ctx_id)

    def _ctx_folder(self) -> None:
        entry = self._ctx_entry()
        if not entry:
            return
        try:
            open_containing_folder(entry.path)
        except FileOperationError as exc:
            show_error(self.root, str(exc))

    def _ctx_copy_path(self) -> None:
        entry = self._ctx_entry()
        if entry:
            self._clipboard(entry.path)

    def _ctx_copy_name(self) -> None:
        entry = self._ctx_entry()
        if entry:
            self._clipboard(entry.name)

    def _clipboard(self, text: str) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self._set_status("Copied to clipboard")

    def _ctx_details(self) -> None:
        if self._ctx_id:
            self._edit_entry(self._ctx_id)

    def _ctx_favorite(self) -> None:
        entry = self._ctx_entry()
        if not entry:
            return
        self.db.set_favorite(entry.id, not entry.is_favorite)
        self._run_search() if self.nav in ("files", "folders", "favorites") else None
        if self.nav == "dashboard":
            self.refresh_dashboard()

    def _ctx_check(self) -> None:
        entry = self._ctx_entry()
        if not entry:
            return
        status = inspect_path(entry.path)
        if status.exists:
            show_info(self.root, f"Accessible.\n\n{entry.path}")
        else:
            show_error(self.root, f"Not accessible.\n\n{entry.path}")

    def _remove_selected(self) -> None:
        ids = self.results.selected_ids()
        if not ids and self._ctx_id is not None:
            ids = [self._ctx_id]
        if not ids:
            show_info(
                self.root,
                "Select one or more files or folders first.\n\n"
                "Tip: Ctrl+click or Shift+click to select several items.",
            )
            return
        if self.scan_manager.busy:
            show_error(self.root, "Wait for the current scan to finish.")
            return
        if len(ids) == 1:
            entry = self.db.get_entry(ids[0])
            name = entry.name if entry else "this item"
            message = (
                f"Remove '{name}' from Kosh?\n\n"
                "The original file or folder stays on disk. Only the catalog entry is removed."
            )
        else:
            message = (
                f"Remove {len(ids)} items from Kosh?\n\n"
                "Original files and folders stay on disk. Only catalog entries are removed.\n\n"
                "If an item still sits inside a registered folder, a later Rescan can list it again. "
                "To keep a whole location out of Kosh, remove it under Registered Locations."
            )
        if not confirm(self.root, "Remove from Kosh", message):
            return
        removed = self.db.remove_from_catalog(ids)
        self._run_search()
        self._update_index_count()
        self._set_status(f"Removed {removed} item(s) from Kosh. Original files were not deleted.")

    def _edit_entry(self, entry_id: int) -> None:
        entry = self.db.get_entry(entry_id)
        if not entry:
            return
        dlg = MetadataDialog(self.root, entry, self.db.list_categories(), self.colors)
        self.root.wait_window(dlg)
        if not dlg.result:
            return
        data = dlg.result
        self.db.update_entry_user_data(
            entry_id, data["category_id"], data["description"], data["favorite"]
        )
        self.db.apply_tags_text(entry_id, data["tags_text"])
        self._run_search() if self.nav in ("files", "folders", "favorites") else None

    def _edit_registration(self, registration_id: int) -> None:
        reg = self.db.get_registration(registration_id)
        if not reg:
            return
        entry = self.db.get_entry_by_key(reg.path_key)
        if entry:
            self._edit_entry(entry.id)
            updated = self.db.get_entry(entry.id)
            if updated:
                self.db.update_registration(
                    registration_id, updated.category_id, updated.description
                )
        self.registrations.render(self.db.list_registrations())

    def _remove_registration(self, registration_id: int) -> None:
        reg = self.db.get_registration(registration_id)
        if not reg:
            return
        if not confirm(
            self.root,
            "Remove registration",
            f"Remove this location from Kosh?\n\n{reg.path}\n\n"
            "Original files are not deleted. Entries that only belong to this "
            "location will leave the catalog.",
        ):
            return
        if self.scan_manager.busy:
            show_error(self.root, "Wait for the current scan to finish.")
            return
        self.db.delete_registration(registration_id)
        self.registrations.render(self.db.list_registrations())
        self.refresh_dashboard()

    def _remap(self, registration_id: int) -> None:
        if self.scan_manager.busy:
            show_error(self.root, "Wait for the current scan to finish.")
            return
        reg = self.db.get_registration(registration_id)
        if not reg:
            return
        dlg = RemapDialog(self.root, reg)
        self.root.wait_window(dlg)
        if not dlg.result:
            return
        new_path = os.path.abspath(dlg.result)
        new_key = normalize_path_key(new_path)
        try:
            updated = self.db.remap_registration(registration_id, new_path, new_key)
        except ValueError as exc:
            show_error(self.root, str(exc))
            return
        self.registrations.render(self.db.list_registrations())
        if confirm(
            self.root,
            "Rescan remapped location",
            f"Updated {updated} catalog paths.\n\nRescan the new location now?",
        ):
            self._rescan_one(registration_id)

    def _add_category(self) -> None:
        name = prompt_text(self.root, "New category", "Category name")
        if not name:
            return
        try:
            self.db.add_category(name)
        except Exception:
            show_error(self.root, "A category with that name already exists.")
            return
        self.categories.render(self.db.list_categories())

    def _rename_category(self, category_id: int) -> None:
        rows = {c.id: c for c in self.db.list_categories()}
        cat = rows.get(category_id)
        if not cat:
            return
        name = prompt_text(self.root, "Rename category", "New name", cat.name)
        if not name:
            return
        try:
            self.db.rename_category(category_id, name)
        except Exception:
            show_error(self.root, "Could not rename that category.")
            return
        self.categories.render(self.db.list_categories())

    def _delete_category(self, category_id: int) -> None:
        rows = {c.id: c for c in self.db.list_categories()}
        cat = rows.get(category_id)
        if not cat:
            return
        if not confirm(
            self.root,
            "Delete category",
            f"Delete category '{cat.name}'?\n\nFiles are not deleted. "
            "Items using this category become uncategorized.",
        ):
            return
        self.db.delete_category(category_id)
        self.categories.render(self.db.list_categories())

    def _filter_category(self, category_id: int) -> None:
        self.query = SearchQuery(category_id=category_id, limit=self.query.limit)
        cat = next((c for c in self.db.list_categories() if c.id == category_id), None)
        self.results.set_title(
            cat.name if cat else "Category",
            "Items assigned to this category.",
        )
        self._show("files")
        if cat:
            self.results.cat_var.set(cat.name)
        self._run_search()

    def _update_settings(self, updates: dict[str, Any]) -> None:
        old_theme = self.settings.get("theme")
        self.settings.update(updates)
        save_settings(self.settings)
        if updates.get("theme") and updates["theme"] != old_theme:
            self.colors = apply_theme(self.root, updates["theme"])
            self.sidebar.refresh_colors(self.colors)
            self.dashboard.apply_colors(self.colors)
            self.results.apply_colors(self.colors)
            self._status_hairline.configure(bg=self.colors["border"])
            self._search_icon.configure(bg=self.colors["toolbar"], fg=self.colors["muted"])
            self.refresh_dashboard()

    def _backup(self) -> None:
        if self.scan_manager.busy:
            show_error(self.root, "Wait for the current scan to finish.")
            return
        try:
            path = create_backup(self.db, note="Manual backup")
        except BackupError as exc:
            show_error(self.root, str(exc))
            return
        show_info(self.root, f"Backup created:\n{path}")
        self._refresh_backups()

    def _export_backup(self) -> None:
        if self.scan_manager.busy:
            show_error(self.root, "Wait for the current scan to finish.")
            return
        dest = filedialog.asksaveasfilename(
            parent=self.root,
            title="Export catalog backup",
            defaultextension=".db",
            initialdir=str(backups_dir()),
            filetypes=[("SQLite database", "*.db"), ("All files", "*.*")],
        )
        if not dest:
            return
        try:
            create_backup(self.db, dest, note="Exported backup")
        except BackupError as exc:
            show_error(self.root, str(exc))
            return
        show_info(self.root, f"Backup exported:\n{dest}")
        self._refresh_backups()

    def _restore_from_dialog(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Restore catalog backup",
            initialdir=str(backups_dir()),
            filetypes=[("SQLite database", "*.db"), ("All files", "*.*")],
        )
        if path:
            self._restore_path(path)

    def _restore_path(self, path: str) -> None:
        if self.scan_manager.busy:
            show_error(self.root, "Wait for the current scan to finish.")
            return
        ok, message = validate_backup_file(path)
        if not ok:
            show_error(self.root, message)
            return
        if not confirm(
            self.root,
            "Restore backup",
            "Restoring replaces the current catalog. A recovery snapshot of the "
            "current database will be created first.\n\nContinue?",
        ):
            return
        try:
            recovery = restore_backup(self.db, path)
        except BackupError as exc:
            show_error(self.root, str(exc))
            self.db = Database(self.db.db_path)
            return
        db_path = self.db.db_path
        self.db = Database(db_path)
        self.scan_manager = ScanManager(db_path)
        show_info(self.root, f"Catalog restored.\nRecovery snapshot:\n{recovery}")
        self.refresh_dashboard()
        self._refresh_backups()
        if self.nav in ("files", "folders", "favorites"):
            self._run_search()

    def _validate_db(self) -> None:
        ok, message = self.db.integrity_ok()
        if ok:
            show_info(self.root, "Catalog integrity check passed.")
        else:
            show_error(self.root, f"Integrity check failed:\n{message}")

    def _refresh_backups(self) -> None:
        rows = []
        for path in list_backup_files():
            try:
                st = path.stat()
            except OSError:
                continue
            rows.append((str(path), st.st_size, int(st.st_mtime)))
        self.backup_view.render(rows)

    def on_close(self) -> None:
        if self.scan_manager.busy:
            if not confirm(
                self.root,
                "Scan in progress",
                "A scan is running. Cancel it and exit?",
            ):
                return
            self.scan_manager.cancel()
        if self._poll_after:
            self.root.after_cancel(self._poll_after)
        self.scan_manager.shutdown()
        geo = self.root.geometry()
        try:
            wh, _, _rest = geo.partition("+")
            w, h = wh.split("x")
            self.settings["window_width"] = int(w)
            self.settings["window_height"] = int(h)
        except ValueError:
            pass
        save_settings(self.settings)
        self.db.close()
        logger.info("Application shutdown")
        self.root.destroy()

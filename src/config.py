"""Application settings defaults and JSON overlay.

SQLite also stores a few settings for catalog-tied preferences. The JSON file
is the portable overlay for UI/theme choices so they survive a database restore
when the user wants that, while remaining editable by hand.
"""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from branding import app_name
from paths import settings_path

APP_NAME = app_name()
APP_VERSION = "1.1.0"
SCHEMA_VERSION = 2

DEFAULT_CATEGORIES = (
    "Documents",
    "Reports",
    "Tools",
    "Projects",
    "Applications",
    "Personal",
    "Work",
    "Uncategorized",
)

SEARCH_DEBOUNCE_MS = 250
SEARCH_PAGE_SIZE = 200
SCAN_BATCH_SIZE = 500
QUEUE_POLL_MS = 50
RECENT_ACCESS_LIMIT = 20

EXECUTABLE_EXTENSIONS = frozenset(
    {
        ".exe",
        ".bat",
        ".cmd",
        ".com",
        ".msi",
        ".ps1",
        ".scr",
        ".js",
        ".jse",
        ".vbs",
        ".vbe",
        ".wsf",
        ".wsh",
        ".msc",
        ".reg",
        ".lnk",
    }
)

DEFAULT_SETTINGS: dict[str, Any] = {
    "theme": "light",
    "window_width": 1280,
    "window_height": 800,
    "window_x": None,
    "window_y": None,
    "record_recent": True,
    "confirm_executables": True,
    "page_size": SEARCH_PAGE_SIZE,
    "search_mode": "all",
}


def load_settings() -> dict[str, Any]:
    path = settings_path()
    settings = deepcopy(DEFAULT_SETTINGS)
    if not path.is_file():
        return settings
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return settings
    if not isinstance(raw, dict):
        return settings
    for key, value in raw.items():
        if key in DEFAULT_SETTINGS:
            settings[key] = value
    return settings


def save_settings(settings: dict[str, Any]) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    merged = deepcopy(DEFAULT_SETTINGS)
    merged.update(settings)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(merged, indent=2), encoding="utf-8")
    tmp.replace(path)


def settings_file_exists() -> bool:
    return settings_path().is_file()

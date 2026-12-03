"""Path normalization, size formatting, and small helpers.

``format_size`` continues the idea from the original ``path.py`` experiment:
store raw bytes in the database and format only in the presentation layer.
"""

from __future__ import annotations

import os
import stat
import time
from datetime import datetime, timezone
from typing import Any

from config import EXECUTABLE_EXTENSIONS

# Windows FILE_ATTRIBUTE_REPARSE_POINT
_REPARSE = 0x400

REPARSE_REFUSED = (
    "Kosh does not follow junctions, symbolic links, or other reparse points."
)


def now_ts() -> int:
    return int(time.time())


def format_size(size: int | None) -> str:
    if size is None:
        return "—"
    value = float(size)
    if value < 1024:
        return f"{int(value)} B"
    if value < 1024**2:
        return f"{value / 1024:.2f} KB"
    if value < 1024**3:
        return f"{value / 1024 ** 2:.2f} MB"
    if value < 1024**4:
        return f"{value / 1024 ** 3:.2f} GB"
    return f"{value / 1024 ** 4:.2f} TB"


def format_timestamp(ts: int | None) -> str:
    if not ts:
        return "—"
    return datetime.fromtimestamp(ts, tz=timezone.utc).astimezone().strftime(
        "%Y-%m-%d %H:%M"
    )


def normalize_path_key(path: str | os.PathLike[str]) -> str:
    """Absolute, case-normalized identity key. Does not follow reparse points.

    SECURITY: ``os.path.realpath`` would resolve junctions/symlinks and could
    walk outside the registered root. ``abspath`` + ``normcase`` is the identity.
    """
    raw = os.fspath(path)
    if raw.startswith("\\\\?\\"):
        raw = raw[4:]
        if raw.startswith("UNC\\"):
            raw = "\\\\" + raw[4:]
    absolute = os.path.abspath(raw)
    return os.path.normcase(os.path.normpath(absolute))


def display_path(path: str) -> str:
    if path.startswith("\\\\?\\"):
        path = path[4:]
        if path.startswith("UNC\\"):
            path = "\\\\" + path[4:]
    return path


def is_under_root(path: str, root: str) -> bool:
    """True if ``path`` stays inside ``root`` without resolving links."""
    path_key = normalize_path_key(path)
    root_key = normalize_path_key(root)
    if path_key == root_key:
        return True
    try:
        common = os.path.commonpath([path_key, root_key])
    except ValueError:
        return False
    return os.path.normcase(common) == root_key


def is_reparse_point(dir_entry: os.DirEntry[str]) -> bool:
    """True for symlinks, junctions, and other Windows reparse points."""
    try:
        if dir_entry.is_symlink():
            return True
    except OSError:
        return True
    try:
        st = dir_entry.stat(follow_symlinks=False)
    except OSError:
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    if attrs & _REPARSE:
        return True
    return stat.S_ISLNK(st.st_mode)


def is_path_reparse_point(path: str | os.PathLike[str]) -> bool:
    """True if the path itself is a symlink, junction, or other reparse point."""
    raw = os.fspath(path)
    try:
        if os.path.islink(raw):
            return True
        st = os.lstat(raw)
    except OSError:
        return False
    attrs = getattr(st, "st_file_attributes", 0)
    if attrs & _REPARSE:
        return True
    return stat.S_ISLNK(st.st_mode)


def is_drive_root(path: str | os.PathLike[str]) -> bool:
    """True for a Windows volume root such as C:\\. Not a UNC share root."""
    abs_path = os.path.abspath(os.fspath(path))
    drive, tail = os.path.splitdrive(abs_path)
    if not drive:
        return False
    return tail.replace("/", "\\").strip("\\") == ""


def is_executable_or_script(path: str) -> bool:
    ext = os.path.splitext(path)[1].lower()
    return ext in EXECUTABLE_EXTENSIONS


def like_escape(term: str) -> str:
    """Escape LIKE wildcards so user input cannot change match semantics."""
    return (
        term.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def parse_tags(raw: str) -> list[str]:
    parts = []
    seen: set[str] = set()
    for piece in raw.replace(";", ",").split(","):
        tag = piece.strip()
        if not tag:
            continue
        key = tag.casefold()
        if key in seen:
            continue
        seen.add(key)
        parts.append(tag[:64])
    return parts[:30]


def extension_of(name: str, kind: str) -> str:
    if kind != "file":
        return ""
    suffix = os.path.splitext(name)[1]
    return suffix.lower()


def safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default

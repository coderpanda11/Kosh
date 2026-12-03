"""Portable path resolution for development and packaged builds.

Writable application data always lives beside the application root, never
inside PyInstaller's temporary extraction directory and never based on cwd.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


class DataDirectoryError(RuntimeError):
    """Raised when the portable data directory cannot be created or written."""


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_root() -> Path:
    """Directory that owns the portable FileHub layout.

    Development: the project root (parent of ``src/``).
    Frozen onedir: the directory containing ``FileHub.exe``.
    """
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_dir() -> Path:
    """Read-only bundled resources (icons, etc.)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if is_frozen() and meipass:
        bundled = Path(meipass)
        assets = bundled / "assets"
        return assets if assets.is_dir() else bundled
    return app_root() / "assets"


def data_dir() -> Path:
    return app_root() / "data"


def backups_dir() -> Path:
    return app_root() / "backups"


def logs_dir() -> Path:
    return app_root() / "logs"


def database_path() -> Path:
    return data_dir() / "filehub.db"


def settings_path() -> Path:
    return data_dir() / "settings.json"


def _is_writable(directory: Path) -> bool:
    probe = directory / ".filehub_write_test"
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        if probe.exists():
            try:
                probe.unlink()
            except OSError:
                pass
        return False


def ensure_writable_layout() -> None:
    """Create data/backups/logs and fail loudly if the portable root is read-only.

    SECURITY: do not silently fall back to %APPDATA% or the temp directory.
    A portable catalog must stay next to the executable so moving the folder
    keeps the user's index with them.
    """
    for directory in (data_dir(), backups_dir(), logs_dir()):
        if not _is_writable(directory):
            raise DataDirectoryError(
                f"FileHub cannot write to '{directory}'. "
                "The portable folder must be writable. "
                "Move FileHub to a writable location (for example your user "
                "Documents folder) and try again. Data is not stored elsewhere."
            )


def long_path(path: str | os.PathLike[str]) -> str:
    """Prefix a Windows path with \\\\?\\ when it exceeds MAX_PATH."""
    raw = os.path.abspath(os.fspath(path))
    if os.name != "nt":
        return raw
    if raw.startswith("\\\\?\\") or raw.startswith("\\\\.\\"):
        return raw
    if raw.startswith("\\\\"):
        # UNC: \\server\share -> \\?\UNC\server\share
        return "\\\\?\\UNC\\" + raw[2:]
    if len(raw) >= 248:
        return "\\\\?\\" + raw
    return raw

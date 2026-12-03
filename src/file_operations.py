"""Open files and folders using Windows-native APIs. Never builds a shell string.

SECURITY: user-controlled paths are passed as argument-list elements or to
``os.startfile``. Catalog remove operations live in the database layer and
must never call ``os.remove`` / ``shutil``.
"""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass

from utils import REPARSE_REFUSED, is_executable_or_script, is_path_reparse_point


class FileOperationError(RuntimeError):
    pass


@dataclass(slots=True)
class PathStatus:
    exists: bool
    is_file: bool
    is_dir: bool
    executable: bool


def inspect_path(path: str) -> PathStatus:
    exists = os.path.exists(path)
    is_file = os.path.isfile(path) if exists else False
    is_dir = os.path.isdir(path) if exists else False
    return PathStatus(
        exists=exists,
        is_file=is_file,
        is_dir=is_dir,
        executable=is_executable_or_script(path),
    )


def open_path(path: str) -> None:
    if not os.path.exists(path):
        raise FileOperationError("The original path is not accessible.")
    if is_path_reparse_point(path):
        raise FileOperationError(REPARSE_REFUSED)
    if os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
        return
    if sys.platform == "darwin":
        subprocess.run(["open", path], check=False)
        return
    subprocess.run(["xdg-open", path], check=False)


def open_containing_folder(path: str) -> None:
    if is_path_reparse_point(path):
        raise FileOperationError(REPARSE_REFUSED)
    folder = path if os.path.isdir(path) else os.path.dirname(path)
    if not folder or not os.path.isdir(folder):
        raise FileOperationError("The containing folder is not accessible.")
    if is_path_reparse_point(folder):
        raise FileOperationError(REPARSE_REFUSED)
    if os.name == "nt":
        if os.path.isfile(path):
            # Argument list only — never shell=True.
            subprocess.run(
                ["explorer", "/select,", os.path.normpath(path)],
                check=False,
            )
            return
        os.startfile(folder)  # type: ignore[attr-defined]
        return
    open_path(folder)


def open_folder(path: str) -> None:
    if not os.path.isdir(path):
        raise FileOperationError("That location is not an accessible folder.")
    if is_path_reparse_point(path):
        raise FileOperationError(REPARSE_REFUSED)
    open_path(path)

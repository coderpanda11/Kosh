"""Programmatic icons so Kosh stays offline without extra icon packs."""

from __future__ import annotations

import os
import tkinter as tk

_CACHE: dict[str, tk.PhotoImage] = {}

FOLDER = "#C3922E"
FOLDER_DARK = "#A67B25"
FOLDER_LIGHT = "#E8C56B"
FILE_BLUE = "#3B6EA5"
UNAVAILABLE = "#8B97A6"

EXT_COLORS = {
    ".pdf": "#B42318",
    ".doc": "#2B5C9A",
    ".docx": "#2B5C9A",
    ".xls": "#217346",
    ".xlsx": "#217346",
    ".ppt": "#C43E1C",
    ".pptx": "#C43E1C",
    ".txt": "#5B6775",
    ".csv": "#217346",
    ".py": "#3B6EA5",
    ".json": "#5B4B8A",
    ".xml": "#5B4B8A",
    ".zip": "#7A5420",
    ".7z": "#7A5420",
    ".png": "#2F7D4A",
    ".jpg": "#2F7D4A",
    ".jpeg": "#2F7D4A",
    ".gif": "#2F7D4A",
    ".mp4": "#5B4B8A",
    ".exe": "#B42318",
}


def _fill(img: tk.PhotoImage, x: int, y: int, w: int, h: int, color: str) -> None:
    img.put(color, to=(x, y, x + w, y + h))


def _blank(size: int, bg: str) -> tk.PhotoImage:
    img = tk.PhotoImage(width=size, height=size)
    _fill(img, 0, 0, size, size, bg)
    return img


def folder_icon(size: int = 16, bg: str = "#FFFFFF") -> tk.PhotoImage:
    key = f"folder:{size}:{bg}"
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    img = _blank(size, bg)
    _fill(img, 1, 4, 6, 3, FOLDER_DARK)
    _fill(img, 1, 6, 14, 9, FOLDER)
    _fill(img, 1, 6, 14, 1, FOLDER_LIGHT)
    _CACHE[key] = img
    return img


def file_icon(extension: str = "", size: int = 16, bg: str = "#FFFFFF") -> tk.PhotoImage:
    color = EXT_COLORS.get(extension.lower(), FILE_BLUE)
    key = f"file:{color}:{size}:{bg}"
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    img = _blank(size, bg)
    _fill(img, 3, 1, 10, 14, color)
    _fill(img, 9, 1, 4, 4, _blend_white(color))
    _fill(img, 5, 7, 6, 1, "#FFFFFF")
    _fill(img, 5, 9, 6, 1, "#FFFFFF")
    _fill(img, 5, 11, 4, 1, "#FFFFFF")
    _CACHE[key] = img
    return img


def _blend_white(hex_color: str) -> str:
    r = int(hex_color[1:3], 16)
    g = int(hex_color[3:5], 16)
    b = int(hex_color[5:7], 16)
    r = min(255, r + 40)
    g = min(255, g + 40)
    b = min(255, b + 40)
    return f"#{r:02X}{g:02X}{b:02X}"


def unavailable_icon(size: int = 16, bg: str = "#FFFFFF") -> tk.PhotoImage:
    key = f"unavail:{size}:{bg}"
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    img = _blank(size, bg)
    _fill(img, 3, 1, 10, 14, UNAVAILABLE)
    _fill(img, 5, 7, 6, 2, "#FFFFFF")
    _CACHE[key] = img
    return img


def status_icon(
    available: bool,
    kind: str,
    extension: str = "",
    bg: str = "#FFFFFF",
) -> tk.PhotoImage:
    if not available:
        return unavailable_icon(bg=bg)
    if kind == "folder":
        return folder_icon(bg=bg)
    return file_icon(extension, bg=bg)


def icon_for_path(path: str, kind: str, available: bool = True, bg: str = "#FFFFFF") -> tk.PhotoImage:
    ext = os.path.splitext(path)[1] if kind == "file" else ""
    return status_icon(available, kind, ext, bg=bg)


def keep(*images: tk.PhotoImage) -> list[tk.PhotoImage]:
    return list(images)

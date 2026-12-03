"""Extract plain text from allow-listed files for local content search.

No parsers for Office/PDF (those need extra libraries). Size is capped so a
scan cannot pull a multi-gigabyte log into SQLite. Paths come from the scanner,
which already stayed inside the registered root and skipped reparse points.
"""

from __future__ import annotations

import os
import re

from paths import long_path

# ponytail: lexical extract only. Office/PDF would need extra deps or a later parser plugin.
TEXT_EXTENSIONS = frozenset(
    {
        ".txt",
        ".md",
        ".markdown",
        ".rst",
        ".log",
        ".csv",
        ".tsv",
        ".json",
        ".xml",
        ".html",
        ".htm",
        ".css",
        ".svg",
        ".ini",
        ".cfg",
        ".conf",
        ".toml",
        ".yml",
        ".yaml",
        ".py",
        ".pyw",
        ".js",
        ".ts",
        ".jsx",
        ".tsx",
        ".c",
        ".h",
        ".cpp",
        ".hpp",
        ".cs",
        ".java",
        ".go",
        ".rs",
        ".sql",
        ".bat",
        ".cmd",
        ".ps1",
        ".sh",
        ".tex",
        ".rtf",
    }
)

MAX_READ_BYTES = 2 * 1024 * 1024
MAX_STORE_CHARS = 200_000
_TOKEN = re.compile(r"[^\W_]{1,40}", re.UNICODE)


def fts_match_query(text: str) -> str:
    """Build a parameterized FTS5 MATCH string from user text.

    Only quoted alphanumeric tokens are kept, so the MATCH argument cannot
    inject FTS operators from the search box.
    """
    tokens: list[str] = []
    for raw in _TOKEN.findall(text.casefold()):
        cleaned = raw.replace('"', "")
        if len(cleaned) < 2:
            continue
        tokens.append(cleaned)
        if len(tokens) >= 12:
            break
    if not tokens:
        return ""
    return " AND ".join(f'"{t}"' for t in tokens)


def extract_text(path: str, size_bytes: int | None, extension: str = "") -> tuple[str, str]:
    """Return ``(body, status)`` where status is ok, skip, binary, too_large, or error."""
    ext = (extension or os.path.splitext(path)[1]).lower()
    if ext not in TEXT_EXTENSIONS:
        return "", "skip"
    if size_bytes is not None and size_bytes > MAX_READ_BYTES:
        return "", "too_large"
    try:
        with open(long_path(path), "rb") as handle:
            data = handle.read(MAX_READ_BYTES + 1)
    except OSError:
        return "", "error"
    if len(data) > MAX_READ_BYTES:
        return "", "too_large"
    if b"\x00" in data[:8192]:
        return "", "binary"
    text = _decode(data)
    if text is None:
        return "", "binary"
    if len(text) > MAX_STORE_CHARS:
        text = text[:MAX_STORE_CHARS]
    return text, "ok"


def _decode(data: bytes) -> str | None:
    for encoding in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")

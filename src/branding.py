"""Load fork-friendly branding from assets/branding.json.

Replace ``assets/logo.png`` (or ``logo.jpg``) and edit ``assets/branding.json``
to rebrand a downstream build without touching Python.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from paths import resource_dir

_DEFAULTS = {
    "app_name": "Kosh",
    "tagline": "A local collection of files",
    "logo": "logo.png",
    "logo_fallback": "logo.jpg",
    "accent": "#1F6F8B",
}


@lru_cache(maxsize=1)
def load_branding() -> dict[str, str]:
    data = dict(_DEFAULTS)
    path = resource_dir() / "branding.json"
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raw = {}
        if isinstance(raw, dict):
            for key, value in raw.items():
                if key in _DEFAULTS and isinstance(value, str) and value.strip():
                    data[key] = value.strip()
    return data


def app_name() -> str:
    return load_branding()["app_name"]


def tagline() -> str:
    return load_branding()["tagline"]


def logo_path() -> Path | None:
    assets = resource_dir()
    branding = load_branding()
    for name in (branding.get("logo"), branding.get("logo_fallback"), "logo.png", "logo.jpg"):
        if not name:
            continue
        path = assets / name
        if path.is_file():
            return path
    return None

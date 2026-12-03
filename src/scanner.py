"""Iterative filesystem indexing. Does not follow reparse points.

The original ``experiments/recursiv_path.py`` used recursive pathlib.iterdir.
This module walks with a stack and ``os.scandir`` so large trees cannot hit
Python's recursion limit, and so junctions/symlinks cannot pull the scan
outside the registered root.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from config import SCAN_BATCH_SIZE
from database import Database
from models import FsItem, Registration
from paths import long_path
from utils import (
    REPARSE_REFUSED,
    extension_of,
    is_path_reparse_point,
    is_reparse_point,
    is_under_root,
    normalize_path_key,
    now_ts,
)
from logging_setup import get_logger

logger = get_logger()

ProgressCallback = Callable[[str, int, int, int], None]


@dataclass(slots=True)
class ScanResult:
    status: str  # completed | cancelled | failed
    files_seen: int = 0
    folders_seen: int = 0
    errors: int = 0
    message: str | None = None
    scan_id: int | None = None
    unmarked: int = 0


def _stat_item(path: str, name: str, kind_hint: str | None = None) -> FsItem:
    kind = kind_hint or "file"
    size = None
    mtime = None
    try:
        st = os.lstat(path)
        mtime = int(st.st_mtime)
        if stat_is_dir(st):
            kind = "folder"
        else:
            kind = "file"
            size = int(st.st_size)
    except OSError:
        if kind_hint:
            kind = kind_hint
    parent = os.path.dirname(path) or None
    return FsItem(
        path=path,
        path_key=normalize_path_key(path),
        name=name or os.path.basename(path),
        parent_path=parent,
        kind=kind,
        extension=extension_of(name or os.path.basename(path), kind),
        size_bytes=size,
        mtime=mtime,
    )


def stat_is_dir(st: os.stat_result) -> bool:
    import stat as statmod

    return statmod.S_ISDIR(st.st_mode)


def walk_registered(
    root: str,
    kind: str,
    cancel_event: threading.Event | None = None,
) -> Iterator[FsItem | str]:
    """Yield ``FsItem`` rows, or the string ``'error'`` for access failures.

    Yields the registered root first, then descendants for folders.
    """
    root_abs = os.path.abspath(root)
    if is_path_reparse_point(root_abs):
        # SECURITY: do not scandir a junction/symlink root (that would index the target).
        return
    root_name = os.path.basename(root_abs.rstrip("\\/")) or root_abs
    yield _stat_item(root_abs, root_name, kind_hint=kind)

    if kind != "folder":
        return

    seen_dirs: set[str] = {normalize_path_key(root_abs)}
    stack = [root_abs]

    while stack:
        if cancel_event is not None and cancel_event.is_set():
            return
        current = stack.pop()
        scan_path = long_path(current)
        try:
            iterator = os.scandir(scan_path)
        except FileNotFoundError:
            yield "error"
            continue
        except PermissionError:
            yield "error"
            continue
        except OSError:
            yield "error"
            continue

        with iterator:
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    return
                try:
                    entry = next(iterator)
                except StopIteration:
                    break
                except OSError:
                    yield "error"
                    break

                try:
                    if is_reparse_point(entry):
                        # SECURITY: never follow or index reparse points.
                        continue
                    child_abs = os.path.join(current, entry.name)
                    if not is_under_root(child_abs, root_abs):
                        continue
                    is_dir = entry.is_dir(follow_symlinks=False)
                    is_file = entry.is_file(follow_symlinks=False)
                except OSError:
                    yield "error"
                    continue

                if not is_dir and not is_file:
                    continue

                child_kind = "folder" if is_dir else "file"
                size = None
                mtime = None
                try:
                    st = entry.stat(follow_symlinks=False)
                    mtime = int(st.st_mtime)
                    if not is_dir:
                        size = int(st.st_size)
                except OSError:
                    yield "error"

                yield FsItem(
                    path=child_abs,
                    path_key=normalize_path_key(child_abs),
                    name=entry.name,
                    parent_path=current,
                    kind=child_kind,
                    extension=extension_of(entry.name, child_kind),
                    size_bytes=size,
                    mtime=mtime,
                )

                if is_dir:
                    child_key = normalize_path_key(child_abs)
                    if child_key in seen_dirs:
                        continue
                    seen_dirs.add(child_key)
                    stack.append(child_abs)


def index_registration(
    db: Database,
    registration: Registration,
    cancel_event: threading.Event | None = None,
    progress: ProgressCallback | None = None,
    batch_size: int = SCAN_BATCH_SIZE,
) -> ScanResult:
    """Index one registration. Incomplete scans do not mark unseen rows unavailable."""
    root = registration.path
    if not os.path.exists(root):
        db.set_registration_available(registration.id, False)
        generation = db.next_generation(registration.id)
        scan_id = db.start_scan(registration.id, generation)
        msg = "Path is not accessible. Existing catalog entries were left unchanged."
        db.finish_scan(scan_id, "failed", 0, 0, 1, msg)
        db.set_registration_last_scan(registration.id, scan_id)
        logger.info("Scan failed (inaccessible) registration_id=%s", registration.id)
        return ScanResult(status="failed", errors=1, message=msg, scan_id=scan_id)

    if is_path_reparse_point(root):
        generation = db.next_generation(registration.id)
        scan_id = db.start_scan(registration.id, generation)
        db.finish_scan(scan_id, "failed", 0, 0, 1, REPARSE_REFUSED)
        db.set_registration_last_scan(registration.id, scan_id)
        logger.info("Scan refused reparse root registration_id=%s", registration.id)
        return ScanResult(status="failed", errors=1, message=REPARSE_REFUSED, scan_id=scan_id)

    db.set_registration_available(registration.id, True)
    generation = db.next_generation(registration.id)
    scan_id = db.start_scan(registration.id, generation)
    db.set_registration_last_scan(registration.id, scan_id)

    files_seen = 0
    folders_seen = 0
    errors = 0
    pending = 0
    indexed_at = now_ts()

    def flush_progress() -> None:
        db.update_scan_progress(scan_id, files_seen, folders_seen, errors)
        if progress:
            progress(root, files_seen, folders_seen, errors)

    db.begin()
    try:
        for item in walk_registered(root, registration.kind, cancel_event):
            if item == "error":
                errors += 1
                continue
            assert isinstance(item, FsItem)
            entry_id = db.upsert_entry(
                path=item.path,
                path_key=item.path_key,
                name=item.name,
                parent_path=item.parent_path,
                kind=item.kind,
                extension=item.extension,
                size_bytes=item.size_bytes,
                mtime=item.mtime,
                generation=generation,
                indexed_at=indexed_at,
            )
            db.link_entry_registration(entry_id, registration.id)
            if item.kind == "file":
                db.index_file_content(
                    entry_id,
                    item.path,
                    item.size_bytes,
                    item.mtime,
                    item.extension,
                )
            if item.kind == "folder":
                folders_seen += 1
            else:
                files_seen += 1
            pending += 1
            if pending >= batch_size:
                db.commit()
                db.begin()
                pending = 0
                indexed_at = now_ts()
                flush_progress()

        if cancel_event is not None and cancel_event.is_set():
            db.commit()
            db.finish_scan(
                scan_id,
                "cancelled",
                files_seen,
                folders_seen,
                errors,
                "Scan cancelled by user.",
            )
            logger.info(
                "Scan cancelled registration_id=%s files=%s folders=%s",
                registration.id,
                files_seen,
                folders_seen,
            )
            return ScanResult(
                status="cancelled",
                files_seen=files_seen,
                folders_seen=folders_seen,
                errors=errors,
                scan_id=scan_id,
                message="Scan cancelled by user.",
            )

        unmarked = db.mark_unseen_unavailable(registration.id, generation)
        db.commit()
        db.finish_scan(scan_id, "completed", files_seen, folders_seen, errors, None)
        flush_progress()
        logger.info(
            "Scan completed registration_id=%s files=%s folders=%s errors=%s unmarked=%s",
            registration.id,
            files_seen,
            folders_seen,
            errors,
            unmarked,
        )
        return ScanResult(
            status="completed",
            files_seen=files_seen,
            folders_seen=folders_seen,
            errors=errors,
            scan_id=scan_id,
            unmarked=unmarked,
        )
    except Exception as exc:
        db.rollback()
        db.finish_scan(
            scan_id,
            "failed",
            files_seen,
            folders_seen,
            errors + 1,
            "Scan failed.",
        )
        logger.exception("Scan failed registration_id=%s", registration.id)
        return ScanResult(
            status="failed",
            files_seen=files_seen,
            folders_seen=folders_seen,
            errors=errors + 1,
            scan_id=scan_id,
            message="Scan failed.",
        )


def register_path(
    db: Database,
    path: str,
    kind: str,
    category_id: int | None = None,
    description: str | None = None,
    favorite: bool = False,
    tags_text: str = "",
    cancel_event: threading.Event | None = None,
    progress: ProgressCallback | None = None,
) -> tuple[Registration, ScanResult]:
    path_key = normalize_path_key(path)
    if db.get_registration_by_key(path_key):
        raise ValueError("That location is already registered.")
    abs_path = os.path.abspath(path)
    if is_path_reparse_point(abs_path):
        raise ValueError(REPARSE_REFUSED)
    if kind == "folder" and not os.path.isdir(abs_path):
        raise FileNotFoundError("Folder is not accessible.")
    if kind == "file" and not os.path.isfile(abs_path):
        raise FileNotFoundError("File is not accessible.")
    reg_id = db.add_registration(abs_path, path_key, kind, category_id, description)
    registration = db.get_registration(reg_id)
    assert registration is not None
    result = index_registration(
        db, registration, cancel_event=cancel_event, progress=progress
    )
    entry = db.get_entry_by_key(path_key)
    if entry:
        apply_registration_metadata(
            db, entry.id, category_id, description, favorite, tags_text
        )
    return registration, result


def apply_registration_metadata(
    db: Database,
    entry_id: int,
    category_id: int | None,
    description: str | None,
    favorite: bool,
    tags_text: str,
) -> None:
    db.update_entry_user_data(entry_id, category_id, description, favorite)
    db.apply_tags_text(entry_id, tags_text)

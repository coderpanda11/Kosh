"""Transactionally safe SQLite backup and restore."""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path

from database import Database
from logging_setup import get_logger
from paths import backups_dir
from utils import now_ts

logger = get_logger()


class BackupError(RuntimeError):
    pass


def _timestamp_name() -> str:
    return datetime.now().strftime("kosh-%Y%m%d-%H%M%S.db")


def create_backup(
    db: Database,
    dest: str | Path | None = None,
    note: str | None = None,
) -> Path:
    """Copy the live database with sqlite3's backup API (safe with WAL)."""
    target = Path(dest) if dest else backups_dir() / _timestamp_name()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    if tmp.exists():
        tmp.unlink()
    dest_conn = sqlite3.connect(str(tmp))
    try:
        db.conn.backup(dest_conn)
        dest_conn.execute("PRAGMA integrity_check")
    except sqlite3.Error as exc:
        dest_conn.close()
        if tmp.exists():
            tmp.unlink()
        raise BackupError(f"Backup failed: {exc}") from exc
    dest_conn.close()
    tmp.replace(target)
    size = target.stat().st_size
    try:
        db.add_backup_history(str(target), size, note)
    except sqlite3.Error:
        logger.warning("Could not record backup history")
    logger.info("Database backup created")
    return target


def validate_backup_file(path: str | Path) -> tuple[bool, str]:
    source = Path(path)
    if not source.is_file():
        return False, "Backup file not found."
    try:
        conn = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
        try:
            row = conn.execute("PRAGMA integrity_check").fetchone()
            message = row[0] if row else "unknown"
            if message != "ok":
                return False, f"Integrity check failed: {message}"
            tables = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            required = {
                "entries",
                "registrations",
                "schema_migrations",
                "categories",
            }
            missing = required - tables
            if missing:
                return False, "Backup is missing required catalog tables."
        finally:
            conn.close()
    except sqlite3.Error:
        return False, "The file is not a readable SQLite database."
    return True, "ok"


def restore_backup(
    live_db: Database,
    backup_file: str | Path,
    recovery_dir: Path | None = None,
) -> Path:
    """Stop using the live DB, snapshot it, then replace it from a validated backup."""
    source = Path(backup_file)
    ok, message = validate_backup_file(source)
    if not ok:
        raise BackupError(message)

    recovery_dir = recovery_dir or backups_dir()
    recovery = recovery_dir / f"pre-restore-{now_ts()}.db"
    create_backup(live_db, recovery, note="Automatic recovery snapshot before restore")

    live_path = Path(live_db.db_path)
    staging = live_path.with_name(live_path.name + ".restore.tmp")
    if staging.exists():
        staging.unlink()

    dest_conn = sqlite3.connect(str(staging))
    src_conn = sqlite3.connect(str(source))
    try:
        src_conn.backup(dest_conn)
    except sqlite3.Error as exc:
        dest_conn.close()
        src_conn.close()
        if staging.exists():
            staging.unlink()
        raise BackupError(f"Restore failed: {exc}") from exc
    dest_conn.close()
    src_conn.close()

    live_db.close()
    for sidecar in (Path(str(live_path) + "-wal"), Path(str(live_path) + "-shm")):
        if sidecar.exists():
            try:
                sidecar.unlink()
            except OSError:
                pass
    staging.replace(live_path)

    logger.info("Database restored from backup")
    return recovery


def list_backup_files() -> list[Path]:
    folder = backups_dir()
    if not folder.is_dir():
        return []
    files = [
        p
        for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() == ".db" and not p.name.endswith(".tmp")
    ]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return files

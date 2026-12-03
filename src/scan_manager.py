"""Background scan orchestration. Tkinter never runs inside the worker."""

from __future__ import annotations

import os
import queue
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from database import Database
from logging_setup import get_logger
from models import Registration
from scanner import ScanResult, index_registration, register_path
from utils import normalize_path_key, now_ts

logger = get_logger()


@dataclass(slots=True)
class ScanEvent:
    kind: str
    payload: dict[str, Any]


class ScanBusyError(RuntimeError):
    pass


class ScanManager:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.events: queue.Queue[ScanEvent] = queue.Queue()
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._busy = False
        self._status = "Idle"

    @property
    def busy(self) -> bool:
        return self._busy

    @property
    def status(self) -> str:
        return self._status

    def cancel(self) -> None:
        self._cancel.set()

    def drain(self) -> list[ScanEvent]:
        items: list[ScanEvent] = []
        while True:
            try:
                items.append(self.events.get_nowait())
            except queue.Empty:
                break
        return items

    def _emit(self, event: str, **payload: Any) -> None:
        # First arg is the queue event name. Payload may also contain
        # ``kind`` (file/folder) — that must not bind to this parameter.
        self.events.put(ScanEvent(kind=event, payload=payload))

    def _run(
        self,
        work: Callable[[Database], None],
    ) -> None:
        worker_db = Database(self.db_path)
        try:
            work(worker_db)
        except Exception:
            logger.exception("Background scan worker failed")
            self._emit("error", message="A background scan failed unexpectedly.")
        finally:
            worker_db.close()
            with self._lock:
                self._busy = False
                self._status = "Idle"
                self._thread = None
            self._emit("idle")

    def start_work(self, label: str, work: Callable[[Database], None]) -> None:
        with self._lock:
            if self._busy:
                raise ScanBusyError("A scan or maintenance task is already running.")
            self._busy = True
            self._status = label
            self._cancel.clear()
            thread = threading.Thread(
                target=self._run,
                args=(work,),
                name="FileHubScanner",
                daemon=True,
            )
            self._thread = thread
        thread.start()

    def register_and_scan(
        self,
        path: str,
        kind: str,
        category_id: int | None,
        description: str | None,
        favorite: bool,
        tags_text: str,
    ) -> None:
        path_key = normalize_path_key(path)

        def work(db: Database) -> None:
            if db.get_registration_by_key(path_key):
                self._emit(
                    "duplicate",
                    message="That location is already registered.",
                    path=path,
                )
                return
            abs_path = os.path.abspath(path)
            self._emit(
                "started",
                path=abs_path,
                kind=kind,
            )
            try:
                registration, result = register_path(
                    db,
                    path,
                    kind,
                    category_id=category_id,
                    description=description,
                    favorite=favorite,
                    tags_text=tags_text,
                    cancel_event=self._cancel,
                    progress=lambda root, files, folders, errors: self._emit(
                        "progress",
                        path=root,
                        files=files,
                        folders=folders,
                        errors=errors,
                        scanned=files + folders,
                    ),
                )
            except (ValueError, FileNotFoundError, OSError) as exc:
                self._emit("error", message=str(exc) or "Could not register that path.")
                return
            self._emit_result(result, registration)

        self.start_work("Indexing…", work)

    def rescan(self, registration_id: int | None = None) -> None:
        def work(db: Database) -> None:
            if registration_id is None:
                regs = db.list_registrations()
            else:
                one = db.get_registration(registration_id)
                regs = [one] if one else []
            if not regs:
                self._emit("error", message="Nothing to rescan.")
                return
            for registration in regs:
                if self._cancel.is_set():
                    self._emit(
                        "finished",
                        status="cancelled",
                        message="Scan cancelled by user.",
                    )
                    return
                self._emit(
                    "started",
                    registration_id=registration.id,
                    path=registration.path,
                    kind=registration.kind,
                )
                result = self._index(db, registration)
                self._emit_result(result, registration)
                if result.status == "cancelled":
                    return

        label = "Rescanning…" if registration_id else "Rescanning all locations…"
        self.start_work(label, work)

    def _index(self, db: Database, registration: Registration) -> ScanResult:
        def progress(root: str, files: int, folders: int, errors: int) -> None:
            self._emit(
                "progress",
                path=root,
                files=files,
                folders=folders,
                errors=errors,
                scanned=files + folders,
            )

        return index_registration(
            db,
            registration,
            cancel_event=self._cancel,
            progress=progress,
        )

    def _emit_result(self, result: ScanResult, registration: Registration) -> None:
        self._emit(
            "finished",
            status=result.status,
            registration_id=registration.id,
            path=registration.path,
            files=result.files_seen,
            folders=result.folders_seen,
            errors=result.errors,
            message=result.message,
            scan_id=result.scan_id,
            unmarked=result.unmarked,
            at=now_ts(),
        )

    def shutdown(self, timeout: float = 4.0) -> None:
        self.cancel()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=timeout)

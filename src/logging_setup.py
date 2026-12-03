"""Rotating local-only logging. No network, no telemetry."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from paths import logs_dir

LOG_NAME = "filehub"
MAX_BYTES = 1_000_000
BACKUP_COUNT = 5


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(LOG_NAME)
    if logger.handlers:
        return logger
    logger.setLevel(level)
    logger.propagate = False

    log_path: Path = logs_dir() / "filehub.log"
    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=MAX_BYTES,
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(threadName)s %(message)s"
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    console = logging.StreamHandler()
    console.setLevel(logging.WARNING)
    console.setFormatter(formatter)
    logger.addHandler(console)
    return logger


def get_logger() -> logging.Logger:
    return logging.getLogger(LOG_NAME)

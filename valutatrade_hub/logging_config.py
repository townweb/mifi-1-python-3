from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from valutatrade_hub.infra.settings import SettingsLoader


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def configure_logging() -> None:
    """Configure root logging and dedicated loggers with rotation."""
    settings = SettingsLoader()
    log_dir = settings.log_dir
    _ensure_dir(log_dir)
    level = settings.log_level

    fmt = "%(levelname)s %(asctime)s %(name)s %(message)s"
    datefmt = "%Y-%m-%dT%H:%M:%S%z"
    formatter = logging.Formatter(fmt=fmt, datefmt=datefmt)

    root = logging.getLogger()
    root.setLevel(level)
    # Avoid duplicate handlers if configure_logging called twice
    if root.handlers:
        return

    # Console handler
    ch = logging.StreamHandler()
    ch.setLevel(level)
    ch.setFormatter(formatter)
    root.addHandler(ch)

    # Core actions log
    actions_path = log_dir / "actions.log"
    ah = RotatingFileHandler(actions_path, maxBytes=512_000, backupCount=3, encoding="utf-8")
    ah.setLevel(level)
    ah.setFormatter(formatter)
    logging.getLogger("valutatrade.actions").addHandler(ah)
    logging.getLogger("valutatrade.actions").setLevel(level)
    logging.getLogger("valutatrade.actions").propagate = False

    # Parser log
    parser_path = log_dir / "parser.log"
    ph = RotatingFileHandler(parser_path, maxBytes=512_000, backupCount=3, encoding="utf-8")
    ph.setLevel(level)
    ph.setFormatter(formatter)
    logging.getLogger("valutatrade.parser").addHandler(ph)
    logging.getLogger("valutatrade.parser").setLevel(level)
    logging.getLogger("valutatrade.parser").propagate = False

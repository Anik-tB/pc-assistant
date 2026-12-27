"""Log file in the data directory. Commands are not logged, they are in the history database."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def setup_logger(directory: Path) -> logging.Logger:
    logger = logging.getLogger("pc_assistant")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = RotatingFileHandler(directory / "assistant.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    return logger

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from phantom.core.config import get_logs_directory


_INITIALIZED = False


def setup_logging() -> None:
    """Initialize Phantom's central application logging."""
    global _INITIALIZED
    if _INITIALIZED:
        return

    logs_dir = get_logs_directory()
    log_file = logs_dir / "phantom.log"

    root_logger = logging.getLogger("phantom")
    root_logger.setLevel(logging.INFO)

    # Avoid duplicate handlers on reload
    if not root_logger.handlers:
        formatter = logging.Formatter(
            "[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=5 * 1024 * 1024,  # 5 MB
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.setLevel(logging.INFO)
        root_logger.addHandler(file_handler)

        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        console_handler.setLevel(logging.INFO)
        root_logger.addHandler(console_handler)

    _INITIALIZED = True


def get_logger(name: str) -> logging.Logger:
    """Return a logger instance under the phantom namespace."""
    if not _INITIALIZED:
        setup_logging()
    return logging.getLogger(f"phantom.{name}")

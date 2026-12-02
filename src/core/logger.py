"""Central logging setup for Khawhom Core.

Loguru is the single logging backend for every module. Call
:func:`configure_logging` once during startup, then use :func:`get_logger`
everywhere else.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from loguru import logger as _logger

CONSOLE_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>"
)
FILE_FORMAT = "{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function} - {message}"


def configure_logging(
    level: str = "INFO",
    *,
    sink: str | Path | None = None,
    console: bool = True,
) -> Any:
    """Configure global logging and return the Loguru logger.

    Args:
        level: Minimum level to emit.
        sink: Optional log file. Parent directories are created automatically.
        console: Whether to also log to stderr.
    """
    _logger.remove()

    if console:
        _logger.add(
            sys.stderr,
            level=level,
            format=CONSOLE_FORMAT,
            colorize=True,
            backtrace=True,
            diagnose=False,
        )

    if sink is not None:
        path = Path(sink)
        path.parent.mkdir(parents=True, exist_ok=True)
        _logger.add(
            path,
            level=level,
            format=FILE_FORMAT,
            rotation="10 MB",
            retention=5,
            encoding="utf-8",
            backtrace=True,
            diagnose=False,
        )

    return _logger


def get_logger() -> Any:
    """Return the shared Loguru logger."""
    return _logger


def bind_logger(**context: Any) -> Any:
    """Return a logger with structured context bound to every record."""
    return _logger.bind(**context)


def reset_logging() -> Any:
    """Restore Loguru's default stderr handler (useful in tests)."""
    _logger.remove()
    _logger.add(sys.stderr, level="DEBUG")
    return _logger

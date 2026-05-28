"""Logging для EMS Assistant — файловый rotating log + traceback hook.

Не спамит консоль. Все логи пишутся в ems_assistant.log рядом с приложением.
"""
import logging
import os
import sys
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path


def _get_app_dir() -> Path:
    """Возвращает директорию приложения с учётом PyInstaller."""
    if getattr(sys, "_MEIPASS", None):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


_LOG_DIR = _get_app_dir()
_LOG_FILE = _LOG_DIR / "ems_assistant.log"

# Rotating: 2 MB × 3 backup файла
_MAX_BYTES = 2 * 1024 * 1024
_BACKUP_COUNT = 3

_formatter = logging.Formatter(
    fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


def _setup_root_logger() -> logging.Logger:
    """Настраивает корневой logger один раз."""
    logger = logging.getLogger("ems")
    if logger.handlers:
        return logger
    logger.setLevel(logging.DEBUG)

    # Файловый rotating handler
    try:
        file_handler = RotatingFileHandler(
            _LOG_FILE,
            maxBytes=_MAX_BYTES,
            backupCount=_BACKUP_COUNT,
            encoding="utf-8",
        )
        file_handler.setFormatter(_formatter)
        file_handler.setLevel(logging.ERROR)
        logger.addHandler(file_handler)
    except Exception:
        # Если не удалось создать файл лога — молча игнорируем
        pass

    # Console handler только для ERROR+
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(_formatter)
    console_handler.setLevel(logging.ERROR)
    logger.addHandler(console_handler)

    return logger


_root_logger = _setup_root_logger()


def get_logger(name: str = "ems") -> logging.Logger:
    """Возвращает именованный logger-потомок."""
    return logging.getLogger(name)


def log_exception(exc: Exception, context: str = "") -> None:
    """Логирует exception с traceback."""
    msg = f"Exception{' [' + context + ']' if context else ''}: {exc}"
    _root_logger.error(msg, exc_info=exc)


def _excepthook(exc_type, exc_value, exc_tb):
    """Глобальный hook для непойманных исключений."""
    _root_logger.critical(
        "Unhandled exception: %s", "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    )
    # Также вызываем стандартный hook
    sys.__excepthook__(exc_type, exc_value, exc_tb)


sys.excepthook = _excepthook

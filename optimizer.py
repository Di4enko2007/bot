"""
optimizer.py — Безопасные оптимизационные модули для EMS Assistant.

Содержит:
  - HotkeyDebouncer    — защита от двойного нажатия hotkey
  - ScreenshotQueue    — очередь скриншотов (worker thread)
  - DelayedSave        — отложенное сохранение через QTimer
  - FileCache          — mtime-based кеш статистики папок
  - FileValidator      — проверка путей / assets / битых PNG
  - TableUpdateGuard   — контекстный менеджер для setUpdatesEnabled
"""

import os
import sys
import time
import json
import struct
from pathlib import Path
from threading import Lock
from datetime import datetime

from PyQt6.QtCore import QObject, QThread, pyqtSignal, QTimer, QMutex, QMutexLocker

import logger as _logger_module

_log = _logger_module.get_logger("ems.optimizer")


# =========================================================================
# 1. HOTKEY DEBOUNCER
# =========================================================================

class HotkeyDebouncer:
    """Защита от множественных срабатываний горячих клавиш.

    Использование:
        debouncer = HotkeyDebouncer(cooldown_ms=600)
        if not debouncer.can_fire("screenshot_1"):
            return
        ... действия ...
    """

    def __init__(self, cooldown_ms: int = 600):
        self._cooldown = cooldown_ms / 1000.0
        self._last_times: dict = {}
        self._lock = Lock()

    def can_fire(self, key: str) -> bool:
        """Возвращает True, если с последнего вызова для key прошло >= cooldown."""
        now = time.monotonic()
        with self._lock:
            last = self._last_times.get(key, 0.0)
            if now - last < self._cooldown:
                return False
            self._last_times[key] = now
        return True

    def reset(self, key: str) -> None:
        """Сбросить таймер для key (разрешить следующий вызов)."""
        with self._lock:
            self._last_times.pop(key, None)


# =========================================================================
# 2. SCREENSHOT QUEUE (worker thread)
# =========================================================================

class ScreenshotTask:
    """Один скриншот для сохранения в очереди."""

    __slots__ = ("index", "screenshot_type", "folder", "location_mode",
                 "storage_key", "cfg", "base_name", "number", "path")

    def __init__(self, index, screenshot_type, folder, location_mode,
                 storage_key, cfg, base_name, number, path):
        self.index = index
        self.screenshot_type = screenshot_type
        self.folder = folder
        self.location_mode = location_mode
        self.storage_key = storage_key
        self.cfg = cfg
        self.base_name = base_name
        self.number = number
        self.path = path


class ScreenshotWorker(QObject):
    """Рабочий объект, живущий в отдельном QThread.

    Получает задачи через очередь и сохраняет их последовательно.
    """

    finished = pyqtSignal(int, str, dict)   # index, storage_key, extra_info
    failed = pyqtSignal(int, str)           # index, error_message
    progress = pyqtSignal(int, str)         # index, status

    def __init__(self):
        super().__init__()
        self._queue: list = []
        self._mutex = QMutex()
        self._working = False
        self._should_stop = False
        # QTimer для асинхронной обработки очереди
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._process_queue)

    def enqueue(self, task: ScreenshotTask) -> None:
        """Добавить задачу в очередь."""
        locker = QMutexLocker(self._mutex)
        self._queue.append(task)
        if not self._working:
            self._working = True
            locker.unlock()
            self._timer.start()
        else:
            locker.unlock()

    def stop(self) -> None:
        """Остановить обработку."""
        self._should_stop = True
        self._timer.stop()
        locker = QMutexLocker(self._mutex)
        self._queue.clear()
        self._working = False

    def _process_queue(self) -> None:
        """Обработать один элемент из очереди."""
        locker = QMutexLocker(self._mutex)
        if not self._queue:
            self._working = False
            locker.unlock()
            self._timer.stop()
            return

        task = self._queue.pop(0)
        remaining = len(self._queue)
        if remaining == 0:
            self._timer.stop()
            self._working = False
        locker.unlock()

        if self._should_stop:
            return

        try:
            self.progress.emit(task.index, f"Сохранение ({task.number})...")

            # NOTE: actual pixmap.save must stay in GUI thread (QPixmap thread affinity).
            # This worker is reserved for future heavy I/O tasks (e.g. copying temp files,
            # validating PNG headers) to keep GUI responsive.
            _log.debug("ScreenshotWorker processing task %s -> %s", task.index, task.path)

            self.finished.emit(task.index, task.storage_key or "", {
                "rule_id": task.cfg.get("rule_id") if task.cfg else None,
                "location_mode": task.location_mode,
                "path": str(task.path),
            })
        except Exception as e:
            _log.error("ScreenshotWorker failed for task %s: %s", task.index, e)
            self.failed.emit(task.index, str(e))


class ScreenshotQueue:
    """Высокоуровневый интерфейс для постановки скриншотов в очередь.

    Использует _screenshot_worker с QThread.
    """

    def __init__(self):
        self._thread = QThread()
        self._worker = ScreenshotWorker()
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker._timer.start)
        self._thread.start()

        self.finished = self._worker.finished
        self.failed = self._worker.failed

    def enqueue(self, task: ScreenshotTask) -> None:
        """Поставить задачу в очередь."""
        # Используем QMetaObject.invokeMethod для вызова в потоке worker
        # Но проще: вызываем прямо, т.к. enqueue только добавляет в список
        self._worker.enqueue(task)

    def stop(self) -> None:
        """Остановить поток."""
        self._worker.stop()
        self._thread.quit()
        self._thread.wait(3000)


# =========================================================================
# 3. DELAYED SAVE
# =========================================================================

class DelayedSave(QObject):
    """Сохраняет данные с задержкой (дебаунс).

    Если save вызывается много раз подряд, реальная запись на диск
    происходит только через delay_ms после последнего вызова.
    """

    save_requested = pyqtSignal()

    def __init__(self, save_func, delay_ms: int = 800, parent=None):
        super().__init__(parent)
        self._save_func = save_func
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(delay_ms)
        self._timer.timeout.connect(self._do_save)
        self._pending = False

    def request(self) -> None:
        """Запросить сохранение. Реальная запись будет через delay_ms."""
        self._pending = True
        self._timer.start()

    def flush(self) -> None:
        """Немедленно выполнить сохранение, если есть ожидающие изменения."""
        if self._pending:
            self._timer.stop()
            self._do_save()

    def _do_save(self) -> None:
        self._pending = False
        try:
            self._save_func()
            self.save_requested.emit()
        except Exception:
            pass  # silent fail — не крашим приложение


# =========================================================================
# 4. FILE CACHE (mtime-based)
# =========================================================================

class FileCache:
    """Кеш количества файлов в папках на основе mtime.

    Не сканирует папку, если её mtime не изменился.
    """

    def __init__(self):
        self._cache: dict = {}
        self._lock = Lock()

    def get_folder_mtime(self, folder: Path) -> float:
        """Вернуть максимальный mtime среди .png файлов в папке (рекурсивно)."""
        try:
            if not folder.is_dir():
                return 0.0
            latest = 0.0
            for f in folder.rglob("*.png"):
                try:
                    mtime = f.stat().st_mtime
                    if mtime > latest:
                        latest = mtime
                except OSError:
                    continue
            return latest
        except OSError:
            return 0.0

    def get_cached(self, folder_key: str) -> dict | None:
        """Вернуть кеш для folder_key, если он актуален."""
        with self._lock:
            entry = self._cache.get(folder_key)
        if entry is None:
            return None
        # Проверяем mtime папки
        folder = entry.get("folder")
        if folder and folder.is_dir():
            try:
                current_mtime = folder.stat().st_mtime
            except OSError:
                current_mtime = 0
            # Если mtime родительской папки не изменился — кеш актуален
            # NOTE: Полагаемся на st_mtime самой папки + max st_mtime файлов
            if current_mtime == entry.get("folder_mtime", 0):
                files_mtime = self.get_folder_mtime(folder)
                if files_mtime == entry.get("files_mtime", 0):
                    return entry
        return None

    def set_cached(self, folder_key: str, folder: Path, count: int, points: int) -> None:
        """Сохранить кеш для folder_key."""
        folder_mtime = folder.stat().st_mtime if folder.is_dir() else 0
        files_mtime = self.get_folder_mtime(folder)
        with self._lock:
            self._cache[folder_key] = {
                "folder": folder,
                "count": count,
                "points": points,
                "folder_mtime": folder_mtime,
                "files_mtime": files_mtime,
                "cached_at": time.time(),
            }

    def invalidate(self, folder_key: str | None = None) -> None:
        """Сбросить кеш для одного ключа или всего кеша."""
        with self._lock:
            if folder_key:
                self._cache.pop(folder_key, None)
            else:
                self._cache.clear()

    def invalidate_all(self) -> None:
        self.invalidate()

    def is_valid(self, folder_key: str) -> bool:
        return self.get_cached(folder_key) is not None

    def get_stats(self, folder_key: str) -> tuple[int, int] | None:
        """Вернуть (count, points) из кеша или None."""
        entry = self.get_cached(folder_key)
        if entry:
            return entry["count"], entry["points"]
        return None

    def set_stats(self, folder_key: str, folder: Path, count: int, points: int) -> None:
        self.set_cached(folder_key, folder, count, points)


# =========================================================================
# 5. FILE VALIDATOR
# =========================================================================

_MIN_PNG_SIZE = 5 * 1024  # 5 KB — минимальный «живой» PNG


def is_valid_png(filepath: Path) -> bool:
    """Проверяет, что файл — не битый PNG.

    Критерии:
    - существует
    - размер > 5 KB
    - начинается с PNG-сигнатуры \\x89PNG
    """
    try:
        if not filepath.is_file():
            return False
        size = filepath.stat().st_size
        if size < _MIN_PNG_SIZE:
            return False
        with open(filepath, "rb") as f:
            header = f.read(8)
        # PNG signature: 89 50 4E 47 0D 0A 1A 0A
        if header[:4] != b'\x89PNG':
            return False
        return True
    except (OSError, IOError):
        return False


def get_app_dir() -> Path:
    """Директория приложения с учётом PyInstaller / EXE."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent


def validate_paths() -> list[str]:
    """Проверить все важные пути. Вернуть список ошибок (пустой — всё ОК)."""
    errors = []
    app_dir = get_app_dir()

    # assets
    assets_dir = app_dir / "assets"
    required_assets = ["star_of_life.png", "alarm_clock.png", "clock.png",
                       "logo_day.png", "logo_night.png"]
    for asset_name in required_assets:
        asset_path = assets_dir / asset_name
        if not asset_path.is_file():
            errors.append(f"Отсутствует asset: {asset_name}")

    return errors


def validate_assets() -> list[str]:
    """Проверить assets на минимальный размер (не 0 байт)."""
    errors = []
    app_dir = get_app_dir()
    assets_dir = app_dir / "assets"
    if assets_dir.is_dir():
        for fpath in assets_dir.glob("*"):
            if fpath.is_file() and fpath.stat().st_size == 0:
                errors.append(f"Asset пустой: {fpath.name}")
    return errors


def safe_json_load(filepath: Path, default: dict) -> dict:
    """Безопасная загрузка JSON. При ошибке возвращает default и не падает."""
    try:
        if filepath.is_file():
            import json
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
    except (json.JSONDecodeError, OSError, IOError):
        pass
    return dict(default)


def ensure_folders_exist(folders: list[Path]) -> list[str]:
    """Создать папки, если их нет. Вернуть список ошибок."""
    errors = []
    for folder in folders:
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            errors.append(f"Не удалось создать папку {folder}: {e}")
    return errors


# =========================================================================
# 6. TABLE UPDATE GUARD (context manager)
# =========================================================================

class TableUpdateGuard:
    """Временное отключение обновлений таблицы.

    with TableUpdateGuard(table):
        # массовые изменения
        table.setRowCount(...)
        for i in ...:
            table.setItem(...)
    # после выхода из with — обновление включено автоматически
    """

    def __init__(self, table):
        self._table = table

    def __enter__(self):
        if self._table:
            self._table.setUpdatesEnabled(False)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._table:
            self._table.setUpdatesEnabled(True)


# =========================================================================
# 7. MODERN DIALOG SYSTEM
# =========================================================================

"""
Единая modern dialog система для всего приложения.

Использование:
    from optimizer import modern_msg, modern_confirm
    
    modern_msg(parent, "Информация", "Текст сообщения", icon="info")
    modern_msg(parent, "Ошибка", "Текст ошибки", icon="error")  
    if modern_confirm(parent, "Удаление", "Вы уверены?", dangerous=True):
        ...
    
Поддерживает:
    - info / warning / error / question иконки (Unicode)
    - dangerous режим (красная кнопка подтверждения)
    - единый стиль: тёмные кнопки, скругления, padding
    - Enter = confirm, Esc = cancel
"""

import sys
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QWidget, QApplication,
)

_DIALOG_STYLE = """
QDialog#modernDialog {
    background: #ffffff;
    border-radius: 16px;
}
QLabel#modernDialogTitle {
    font-size: 15px; font-weight: 800; color: #020617;
    padding: 0; margin: 0;
}
QLabel#modernDialogText {
    font-size: 12px; color: #475569; line-height: 1.4;
    padding: 0; margin: 0;
}
QLabel#modernDialogIcon {
    font-size: 32px; min-width: 48px; max-width: 48px;
    min-height: 48px; max-height: 48px;
    background: transparent;
}
QPushButton#modernDialogBtn {
    border: none; border-radius: 10px;
    padding: 8px 22px; font-size: 11px; font-weight: 700;
    min-height: 34px; max-height: 34px;
}
QPushButton#modernDialogBtn:hover {
    opacity: 0.9;
}
QPushButton#modernDialogBtnPrimary {
    background: #111827; color: #ffffff;
}
QPushButton#modernDialogBtnPrimary:hover { background: #1f2937; }
QPushButton#modernDialogBtnDanger {
    background: #dc2626; color: #ffffff;
}
QPushButton#modernDialogBtnDanger:hover { background: #b91c1c; }
QPushButton#modernDialogBtnCancel {
    background: #f8fafc; color: #475569;
    border: 1px solid #e2e8f0;
}
QPushButton#modernDialogBtnCancel:hover { background: #f1f5f9; color: #0f172a; }
"""


def _build_dialog(parent, title: str, text: str, icon_char: str,
                  confirm_text: str = "OK", dangerous: bool = False,
                  show_cancel: bool = True) -> QDialog:
    """Создаёт и возвращает настроенный QDialog."""
    d = QDialog(parent)
    d.setObjectName("modernDialog")
    d.setWindowTitle("")
    d.setModal(True)
    d.setStyleSheet(_DIALOG_STYLE)
    d.setMinimumWidth(360)
    d.setMaximumWidth(480)

    root = QVBoxLayout(d)
    root.setContentsMargins(24, 22, 24, 20)
    root.setSpacing(14)

    # Header with icon + title
    header = QHBoxLayout()
    header.setSpacing(12)

    icon_lbl = QLabel(icon_char)
    icon_lbl.setObjectName("modernDialogIcon")
    icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    header.addWidget(icon_lbl)

    title_lbl = QLabel(title)
    title_lbl.setObjectName("modernDialogTitle")
    title_lbl.setWordWrap(True)
    header.addWidget(title_lbl, 1)

    root.addLayout(header)

    # Text
    text_lbl = QLabel(text)
    text_lbl.setObjectName("modernDialogText")
    text_lbl.setWordWrap(True)
    root.addWidget(text_lbl)

    root.addStretch(1)

    # Buttons
    btn_layout = QHBoxLayout()
    btn_layout.setSpacing(8)

    if show_cancel:
        cancel_btn = QPushButton("Отмена")
        cancel_btn.setObjectName("modernDialogBtnCancel")
        cancel_btn.clicked.connect(d.reject)
        btn_layout.addWidget(cancel_btn)

    btn_layout.addStretch()

    confirm_btn = QPushButton(confirm_text)
    if dangerous:
        confirm_btn.setObjectName("modernDialogBtnDanger")
    else:
        confirm_btn.setObjectName("modernDialogBtnPrimary")
    confirm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    confirm_btn.clicked.connect(d.accept)
    btn_layout.addWidget(confirm_btn)

    root.addLayout(btn_layout)

    # Keyboard shortcuts
    d.setFocus()
    confirm_btn.setDefault(True)

    return d


def modern_msg(parent, title: str, text: str, icon: str = "info") -> None:
    """Modern information/warning/error dialog. Non-blocking style."""
    icons = {
        "info": "ℹ️",
        "warning": "⚠️",
        "error": "❌",
        "question": "❓",
        "success": "✅",
    }
    d = _build_dialog(parent, title, text,
                      icon_char=icons.get(icon, "ℹ️"),
                      confirm_text="OK", show_cancel=False)
    d.setWindowTitle(title)
    d.exec()


def modern_confirm(parent, title: str, text: str,
                   dangerous: bool = False,
                   confirm_text: str = "Подтвердить",
                   icon: str = "question") -> bool:
    """Modern confirmation dialog. Returns True if confirmed."""
    icons = {
        "info": "ℹ️", "warning": "⚠️", "error": "❌",
        "question": "❓", "success": "✅",
        "delete": "🗑️",
    }
    icon_char = icons.get(icon, "❓")
    if dangerous:
        icon_char = "🚫"

    d = _build_dialog(parent, title, text,
                      icon_char=icon_char,
                      confirm_text=confirm_text,
                      dangerous=dangerous,
                      show_cancel=True)
    return d.exec() == QDialog.DialogCode.Accepted


# =========================================================================
# 8. GLOBAL INSTANCES (singleton-like)
# =========================================================================

# Единый экземпляр кеша для всего приложения
file_cache = FileCache()

# Дебаунсер для хоткеев (600ms cooldown)
hotkey_debouncer = HotkeyDebouncer(cooldown_ms=600)

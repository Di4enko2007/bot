"""ToastManager — глобальный менеджер toast-уведомлений для PyQt/PySide.

Архитектура:
  - ToastManager — синглтон-менеджер с очередью и настройками
  - ToastWidget — отдельное overlay-окно на каждое уведомление
  - Позиции: 8 preset + свободное перемещение
  - Сохранение настроек в data.json через storage
  - Signal/slot интеграция с приложением
  - Fade-in / fade-out анимация через QPropertyAnimation
  - WA_TransparentForMouseEvents — не мешает кликам
"""
import json
from typing import Optional
from PyQt6.QtCore import (
    Qt, QObject, pyqtSignal, QTimer, QPoint, QRect,
    QEasingCurve, QPropertyAnimation, QEvent,
)
from PyQt6.QtGui import QGuiApplication, QMouseEvent, QCursor
from PyQt6.QtWidgets import QApplication, QWidget

from toast_widget import ToastWidget, TOAST_TYPES
import logger as _logger_module

_log = _logger_module.get_logger("ems.toast")

# ─── Константы позиций ──────────────────────────────────
POSITIONS = {
    "top-left":      Qt.AlignmentFlag.AlignLeft   | Qt.AlignmentFlag.AlignTop,
    "top-right":     Qt.AlignmentFlag.AlignRight  | Qt.AlignmentFlag.AlignTop,
    "bottom-left":   Qt.AlignmentFlag.AlignLeft   | Qt.AlignmentFlag.AlignBottom,
    "bottom-right":  Qt.AlignmentFlag.AlignRight  | Qt.AlignmentFlag.AlignBottom,
    "center-left":   Qt.AlignmentFlag.AlignLeft   | Qt.AlignmentFlag.AlignVCenter,
    "center-right":  Qt.AlignmentFlag.AlignRight  | Qt.AlignmentFlag.AlignVCenter,
    "top-center":    Qt.AlignmentFlag.AlignHCenter| Qt.AlignmentFlag.AlignTop,
    "bottom-center": Qt.AlignmentFlag.AlignHCenter| Qt.AlignmentFlag.AlignBottom,
}

DEFAULT_POSITION = "bottom-right"

# Настройки по умолчанию (без opacity/width — прозрачность всегда 100%, ширина через scale)
DEFAULT_TOAST_CONFIG = {
    "position": DEFAULT_POSITION,
    "offset_x": 20,
    "offset_y": 20,
    "scale": 1.0,
    "duration_sec": 2,
    "max_visible": 3,
    "gap": 10,
    "free_x": -1,
    "free_y": -1,
    "free_screen": "",
}


class ToastManager(QObject):
    """Глобальный менеджер toast-уведомлений. Один на всё приложение."""

    # Сигналы для интеграции с UI
    toast_shown = pyqtSignal(str, str, str)       # title, message, type
    toast_closed = pyqtSignal(str, str, str)       # title, message, type
    config_changed = pyqtSignal(dict)              # новый config
    position_changed = pyqtSignal(str, int, int)   # mode, x, y

    _instance = None

    @classmethod
    def instance(cls) -> "ToastManager":
        """Глобальный экземпляр (ленивая инициализация)."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        super().__init__()
        if ToastManager._instance is not None:
            raise RuntimeError("ToastManager is a singleton. Use ToastManager.instance()")
        ToastManager._instance = self

        # ── Конфигурация ──
        self._config = dict(DEFAULT_TOAST_CONFIG)

        # ── Очередь уведомлений ──
        self._queue: list[dict] = []          # отложенные уведомления
        self._active: list[ToastWidget] = []  # видимые в данный момент

        # ── Таймер для обработки очереди ──
        self._process_timer = QTimer(self)
        self._process_timer.setSingleShot(True)
        self._process_timer.timeout.connect(self._process_queue)

        # ── Свободное перемещение ──
        self._editing_mode = False
        self._edit_toast: Optional[ToastWidget] = None
        self._edit_drag_offset = QPoint(0, 0)

        _log.info("ToastManager initialized")

    # ════════════════════════════════════════════════════════
    # Публичное API
    # ════════════════════════════════════════════════════════

    def show_toast(
        self,
        title: str,
        message: str = "",
        toast_type: str = "info",
        duration_sec: Optional[float] = None,
    ):
        """Показать toast-уведомление. Если достигнут лимит — ставит в очередь.

        Пример:
            toast_manager.show_toast("Скриншот сохранён", "Медкарта обработана", type="success")
        """
        if toast_type not in TOAST_TYPES:
            toast_type = "info"

        duration_ms = int((duration_sec or self._config["duration_sec"]) * 1000)
        payload = {
            "title": title,
            "message": message,
            "type": toast_type,
            "duration_ms": duration_ms,
        }

        # Пробуем показать сразу
        if len(self._active) < self._config["max_visible"]:
            self._show_now(payload)
        else:
            self._queue.append(payload)
            _log.debug("Toast queued (active=%d): %s", len(self._active), title)

        self.toast_shown.emit(title, message, toast_type)

    def show_screenshot_saved(self, type_name: str, folder: str = ""):
        """Удобный метод для уведомления о сохранении скриншота."""
        msg = type_name
        if folder:
            from pathlib import Path
            msg = f"{type_name} · {Path(folder).name}"
        self.show_toast(
            title="Скриншот сохранён",
            message=msg,
            toast_type="screenshot",
        )

    def show_medcard_recognized(self, result: str = ""):
        """Уведомление об успешном распознавании медкарты."""
        self.show_toast(
            title="Медкарта распознана",
            message=result or "Текст успешно извлечён",
            toast_type="success",
        )

    def show_error(self, title: str, message: str = ""):
        """Уведомление об ошибке."""
        self.show_toast(title=title, message=message, toast_type="error")

    def clear_all(self):
        """Мгновенно закрыть все активные уведомления и очистить очередь."""
        for toast in list(self._active):
            toast.dismiss_immediately()
        self._queue.clear()
        self._active.clear()

    def dismiss(self, toast: ToastWidget):
        """Закрыть конкретное уведомление."""
        if toast in self._active:
            toast.start_fade_out()

    # ════════════════════════════════════════════════════════
    # Конфигурация
    # ════════════════════════════════════════════════════════

    def load_config(self, data: dict):
        """Загрузить конфигурацию из data.json (секция 'toast_settings')."""
        saved = data.get("toast_settings", {})
        for key in self._config:
            if key in saved:
                value = saved[key]
                if isinstance(value, type(self._config[key])):
                    self._config[key] = value
        self._log_config()
        self.config_changed.emit(dict(self._config))

    def save_config(self, data: dict) -> dict:
        """Сохранить текущую конфигурацию в data.json."""
        data["toast_settings"] = dict(self._config)
        return data

    def get_config(self) -> dict:
        """Вернуть копию текущей конфигурации."""
        return dict(self._config)

    def update_config(self, **kwargs):
        """Обновить выбранные параметры конфигурации."""
        changed = False
        for key, value in kwargs.items():
            if key in self._config and self._config[key] != value:
                # Валидация
                if key == "position" and value not in POSITIONS and value != "free":
                    continue
                if key == "scale":
                    value = max(0.5, min(1.5, float(value)))
                if key == "duration_sec":
                    value = max(1.0, min(15.0, float(value)))
                if key == "max_visible":
                    value = max(1, min(10, int(value)))
                if key == "offset_x":
                    value = max(0, min(500, int(value)))
                if key == "offset_y":
                    value = max(0, min(500, int(value)))
                if key == "gap":
                    value = max(0, min(50, int(value)))

                self._config[key] = value
                changed = True

        if changed:
            self._log_config()
            self.config_changed.emit(dict(self._config))

    def get_available_screens(self) -> list:
        """Вернуть список доступных мониторов."""
        return list(QGuiApplication.screens())

    # ════════════════════════════════════════════════════════
    # Режим редактирования позиции (свободное перемещение)
    # ════════════════════════════════════════════════════════

    def start_position_editing(self, parent_widget: QWidget = None):
        """Запускает режим редактирования позиции: показывает тестовый toast
        и позволяет перетаскивать его мышкой."""
        if self._editing_mode:
            return

        self._editing_mode = True

        self._edit_toast = ToastWidget(
            title="Перетащите меня",
            message="Нажмите Enter чтобы сохранить, Esc — отменить",
            toast_type="info",
            duration_ms=0,
            scale=self._config["scale"],
        )
        self._edit_toast.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, False
        )
        self._edit_toast.closed.connect(self._on_edit_closed)

        x, y, _ = self._calculate_toast_position(self._edit_toast)
        self._edit_toast.move(x, y)
        self._edit_toast.show()
        self._edit_toast.raise_()

        self._edit_toast.mousePressEvent = lambda e: self._on_edit_mouse_press(e)
        self._edit_toast.mouseMoveEvent = lambda e: self._on_edit_mouse_move(e)
        self._edit_toast.mouseReleaseEvent = lambda e: self._on_edit_mouse_release(e)
        self._edit_toast.keyPressEvent = lambda e: self._on_edit_key_press(e)
        self._edit_toast.setFocus()

        _log.info("Toast position editing started")

    def stop_position_editing(self, save: bool = True):
        """Завершить режим редактирования позиции."""
        if not self._editing_mode:
            return

        if save and self._edit_toast:
            pos = self._edit_toast.geometry()
            screen = QGuiApplication.screenAt(pos.center())
            screen_name = screen.name() if screen else ""

            self._config["position"] = "free"
            self._config["free_x"] = pos.x()
            self._config["free_y"] = pos.y()
            self._config["free_screen"] = screen_name
            self.config_changed.emit(dict(self._config))
            self.position_changed.emit("free", pos.x(), pos.y())

        if self._edit_toast:
            self._edit_toast.dismiss_immediately()
            self._edit_toast = None

        self._editing_mode = False
        _log.info("Toast position editing stopped (save=%s)", save)

    # ════════════════════════════════════════════════════════
    # Внутренние методы
    # ════════════════════════════════════════════════════════

    def _show_now(self, payload: dict):
        """Создаёт и показывает ToastWidget в правильной позиции."""
        toast = ToastWidget(
            title=payload["title"],
            message=payload["message"],
            toast_type=payload["type"],
            duration_ms=payload["duration_ms"],
            scale=self._config["scale"],
        )
        toast.closed.connect(self._on_toast_closed)

        x, y, screen_name = self._calculate_toast_position(toast)

        toast.move(x, y)
        toast.show_with_animation()
        self._active.append(toast)

        _log.debug(
            "Toast shown at (%d, %d) on %s: %s",
            x, y, screen_name, payload["title"],
        )

    def _calculate_toast_position(
        self, toast: ToastWidget
    ) -> tuple[int, int, str]:
        """
        Вычисляет (x, y, screen_name) для toast.
        Учитывает позицию preset/free и уже видимые уведомления.
        """
        config = self._config
        position_mode = config["position"]

        # Определяем целевой экран
        target_screen = None
        if position_mode == "free" and config["free_screen"]:
            for s in QGuiApplication.screens():
                if s.name() == config["free_screen"]:
                    target_screen = s
                    break

        if not target_screen:
            target_screen = QGuiApplication.screenAt(QCursor.pos())
        if not target_screen:
            target_screen = QApplication.primaryScreen()
        if not target_screen:
            return 100, 100, ""

        geo = target_screen.availableGeometry()
        screen_name = target_screen.name()
        toast_w = toast.width()
        toast_h = toast.height()
        ox = config["offset_x"]
        oy = config["offset_y"]
        gap = config["gap"]

        if position_mode == "free" and config["free_x"] >= 0 and config["free_y"] >= 0:
            base_x = config["free_x"]
            base_y = config["free_y"]
        else:
            align = POSITIONS.get(position_mode, POSITIONS[DEFAULT_POSITION])

            if align & Qt.AlignmentFlag.AlignLeft:
                base_x = geo.left() + ox
            elif align & Qt.AlignmentFlag.AlignRight:
                base_x = geo.right() - toast_w - ox
            elif align & Qt.AlignmentFlag.AlignHCenter:
                base_x = geo.left() + (geo.width() - toast_w) // 2
            else:
                base_x = geo.right() - toast_w - ox

            if align & Qt.AlignmentFlag.AlignTop:
                base_y = geo.top() + oy
            elif align & Qt.AlignmentFlag.AlignBottom:
                base_y = geo.bottom() - toast_h - oy
            elif align & Qt.AlignmentFlag.AlignVCenter:
                base_y = geo.top() + (geo.height() - toast_h) // 2
            else:
                base_y = geo.bottom() - toast_h - oy

        y_offset = 0
        for active_toast in self._active:
            if active_toast.is_closing():
                continue
            y_offset += active_toast.height() + gap

        if position_mode == "free":
            base_y += y_offset
        elif position_mode in ("top-left", "top-right", "top-center"):
            base_y += y_offset
        else:
            base_y -= y_offset

        x = max(geo.left(), min(base_x, geo.right() - toast_w))
        y = max(geo.top(), min(base_y, geo.bottom() - toast_h))

        if y < geo.top():
            y = geo.top() + oy

        return x, y, screen_name

    def _on_toast_closed(self, toast: ToastWidget):
        """Обработчик закрытия toast — удаляем из active и запускаем очередь."""
        if toast in self._active:
            self._active.remove(toast)
        self.toast_closed.emit(
            toast._title, toast._message, toast._toast_type
        )
        self._process_timer.start(50)

    def _process_queue(self):
        """Показать следующее уведомление из очереди, если есть место."""
        while self._queue and len(self._active) < self._config["max_visible"]:
            payload = self._queue.pop(0)
            self._show_now(payload)

    # ════════════════════════════════════════════════════════
    # Режим редактирования — события мыши/клавиатуры
    # ════════════════════════════════════════════════════════

    def _on_edit_mouse_press(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton and self._edit_toast:
            self._edit_drag_offset = event.globalPosition().toPoint() - self._edit_toast.geometry().topLeft()
            event.accept()

    def _on_edit_mouse_move(self, event: QMouseEvent):
        if self._edit_toast and event.buttons() == Qt.MouseButton.LeftButton:
            new_pos = event.globalPosition().toPoint() - self._edit_drag_offset
            self._edit_toast.move(new_pos)
            event.accept()

    def _on_edit_mouse_release(self, event: QMouseEvent):
        pass

    def _on_edit_key_press(self, event):
        if not self._edit_toast:
            return
        if event.key() == Qt.Key.Key_Escape:
            self.stop_position_editing(save=False)
            event.accept()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.stop_position_editing(save=True)
            event.accept()
        else:
            super(ToastWidget, self._edit_toast).keyPressEvent(event)

    def _on_edit_closed(self, toast):
        self._edit_toast = None
        self._editing_mode = False

    # ════════════════════════════════════════════════════════
    # Утилиты
    # ════════════════════════════════════════════════════════

    def _log_config(self):
        _log.debug("Toast config: %s", json.dumps(self._config, ensure_ascii=False))
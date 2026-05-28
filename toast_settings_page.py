"""ToastSettingsPage — UI настроек toast-уведомлений.

Позволяет:
  - Выбрать позицию (preset + свободное перемещение)
  - Размер уведомления (0.5x, 0.75x, 1x, 1.25x, 1.5x)
  - Длительность показа (в секундах)
  - Лимит видимых уведомлений
  - Отступ между уведомлениями
"""
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QSpinBox, QComboBox, QSizePolicy,
)

from toast_manager import ToastManager, POSITIONS, DEFAULT_POSITION
import logger as _logger_module

_log = _logger_module.get_logger("ems.toast_settings")


class _SectionHeader(QLabel):
    def __init__(self, text: str):
        super().__init__(text)
        self.setObjectName("cardTitle")
        self.setStyleSheet("font-size: 13px; font-weight: 700; color: #111827; margin-top: 4px;")


class _SpinRow(QWidget):
    """Строка: label + spin box."""

    def __init__(self, label: str, min_val: int, max_val: int, default: int, suffix: str = ""):
        super().__init__()
        self._value_changed_callbacks = []

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(8)

        self.label = QLabel(label)
        self.label.setFixedWidth(160)
        self.label.setStyleSheet("font-size: 12px; color: #374151; font-weight: 500;")
        lay.addWidget(self.label)

        self.spin = QSpinBox()
        self.spin.setRange(min_val, max_val)
        self.spin.setValue(default)
        self.spin.setSuffix(suffix)
        self.spin.setFixedWidth(100)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin.setStyleSheet("""
            QSpinBox {
                background: white;
                border: 1px solid #d1d5db;
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 12px;
                font-weight: 600;
            }
            QSpinBox:focus { border-color: #3b82f6; }
            QSpinBox::up-button, QSpinBox::down-button {
                width: 20px;
                border: none;
                background: transparent;
            }
        """)
        lay.addWidget(self.spin)
        lay.addStretch()

        self.spin.valueChanged.connect(self._on_value_changed)

    def _on_value_changed(self, value: int):
        for cb in self._value_changed_callbacks:
            cb(value)

    def value(self) -> int:
        return self.spin.value()

    def set_value(self, v: int):
        self.spin.blockSignals(True)
        self.spin.setValue(v)
        self.spin.blockSignals(False)

    def on_value_changed(self, callback):
        self._value_changed_callbacks.append(callback)

    def setEnabled(self, enabled: bool):
        super().setEnabled(enabled)
        self.spin.setEnabled(enabled)


class _DoubleSpinRow(QWidget):
    """Строка: label + double spin box."""

    def __init__(self, label: str, min_val: float, max_val: float, default: float,
                 step: float = 0.1, suffix: str = "", decimals: int = 1):
        super().__init__()
        self._value_changed_callbacks = []

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(8)

        self.label = QLabel(label)
        self.label.setFixedWidth(160)
        self.label.setStyleSheet("font-size: 12px; color: #374151; font-weight: 500;")
        lay.addWidget(self.label)

        self.spin = QSpinBox()
        self.spin.setRange(int(min_val * 10), int(max_val * 10))
        self.spin.setValue(int(default * 10))
        self.spin.setSuffix(suffix)
        self.spin.setFixedWidth(100)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin.setStyleSheet("""
            QSpinBox {
                background: white;
                border: 1px solid #d1d5db;
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 12px;
                font-weight: 600;
            }
            QSpinBox:focus { border-color: #3b82f6; }
            QSpinBox::up-button, QSpinBox::down-button {
                width: 20px;
                border: none;
                background: transparent;
            }
        """)
        lay.addWidget(self.spin)
        lay.addStretch()

        self.spin.valueChanged.connect(self._on_value_changed)

    def _on_value_changed(self, value: int):
        for cb in self._value_changed_callbacks:
            cb(value)

    def value(self) -> float:
        return self.spin.value() / 10.0

    def set_value(self, v: float):
        self.spin.blockSignals(True)
        self.spin.setValue(int(v * 10))
        self.spin.blockSignals(False)

    def on_value_changed(self, callback):
        self._value_changed_callbacks.append(callback)


class ToastSettingsPage(QWidget):
    """Страница настроек toast-уведомлений."""

    SCALE_OPTIONS = [
        ("0.5x", 0.5),
        ("0.75x", 0.75),
        ("1x", 1.0),
        ("1.25x", 1.25),
        ("1.5x", 1.5),
    ]

    def __init__(self, toast_manager: ToastManager, save_cb=None):
        super().__init__()
        self._tm = toast_manager
        self._save_cb = save_cb

        self.setObjectName("toastSettingsPage")

        # ── Root layout ──
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        # Card
        card = QFrame()
        card.setObjectName("card")
        card.setStyleSheet("""
            QFrame#card {
                background: white;
                border-radius: 12px;
            }
        """)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        # ── Header ──
        header = QHBoxLayout()
        col = QVBoxLayout()
        t = QLabel("Уведомления (Toast)")
        t.setObjectName("sectionTitle")
        s = QLabel("Настройка глобальных toast-уведомлений поверх всех окон")
        s.setObjectName("sectionSubtitle")
        col.addWidget(t)
        col.addWidget(s)
        header.addLayout(col)
        header.addStretch()

        test_btn = QPushButton("🔔  Тест")
        test_btn.setObjectName("primary")
        test_btn.setFixedHeight(36)
        test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        test_btn.clicked.connect(self._test_toast)
        header.addWidget(test_btn)
        layout.addLayout(header)

        # ── Позиция ──
        self._build_position_section(layout)

        # ── Внешний вид ──
        self._build_appearance_section(layout)

        # ── Поведение ──
        self._build_behavior_section(layout)

        # ── Footer ──
        footer = QHBoxLayout()
        footer.addStretch()
        save_btn = QPushButton("Сохранить настройки")
        save_btn.setObjectName("primary")
        save_btn.setFixedHeight(36)
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self._save_settings)
        footer.addWidget(save_btn)
        layout.addLayout(footer)

        root.addWidget(card)
        root.addStretch()

        self._load_config()

    # ─── Секции ──────────────────────────────────────────

    def _build_position_section(self, layout: QVBoxLayout):
        """Секция выбора позиции."""
        layout.addWidget(_SectionHeader("📌  Позиция"))

        row = QHBoxLayout()
        row.setSpacing(8)

        pos_label = QLabel("Пресет:")
        pos_label.setStyleSheet("font-size: 12px; color: #374151;")
        row.addWidget(pos_label)

        self._position_combo = QComboBox()
        self._position_combo.setFixedWidth(180)
        _pos_names = {
            "top-left": "Слева сверху",
            "top-right": "Справа сверху",
            "bottom-left": "Слева снизу",
            "bottom-right": "Справа снизу",
            "center-left": "Слева по центру",
            "center-right": "Справа по центру",
            "top-center": "По центру сверху",
            "bottom-center": "По центру снизу",
        }
        for key in sorted(POSITIONS.keys()):
            self._position_combo.addItem(_pos_names.get(key, key), key)
        self._position_combo.setStyleSheet("""
            QComboBox {
                background: white;
                border: 1px solid #d1d5db;
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QComboBox:focus { border-color: #3b82f6; }
            QComboBox::drop-down { border: none; width: 24px; }
        """)
        self._position_combo.currentIndexChanged.connect(self._on_position_changed)
        row.addWidget(self._position_combo)

        row.addStretch()

        layout.addLayout(row)

    def _build_appearance_section(self, layout: QVBoxLayout):
        """Секция внешнего вида."""
        layout.addWidget(_SectionHeader("🎨  Размер"))

        row = QHBoxLayout()
        row.setSpacing(8)

        scale_label = QLabel("Размер уведомления:")
        scale_label.setStyleSheet("font-size: 12px; color: #374151;")
        row.addWidget(scale_label)

        self._scale_combo = QComboBox()
        self._scale_combo.setFixedWidth(140)
        for display, val in self.SCALE_OPTIONS:
            self._scale_combo.addItem(display, val)
        self._scale_combo.setStyleSheet("""
            QComboBox {
                background: white;
                border: 1px solid #d1d5db;
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QComboBox:focus { border-color: #3b82f6; }
            QComboBox::drop-down { border: none; width: 24px; }
        """)
        self._scale_combo.currentIndexChanged.connect(self._mark_dirty)
        row.addWidget(self._scale_combo)
        row.addStretch()
        layout.addLayout(row)

    def _build_behavior_section(self, layout: QVBoxLayout):
        """Секция поведения."""
        layout.addWidget(_SectionHeader("⚙  Поведение"))

        # Длительность в секундах
        self._duration_spin = _SpinRow("Длительность:", 1, 15, 2, suffix=" сек")
        self._duration_spin.on_value_changed(self._mark_dirty)
        layout.addWidget(self._duration_spin)

        # Макс. видимых
        self._max_visible_spin = _SpinRow("Макс. видимых:", 1, 10, 3)
        self._max_visible_spin.on_value_changed(self._mark_dirty)
        layout.addWidget(self._max_visible_spin)

        # Расстояние между уведомлениями
        self._gap_spin = _SpinRow("Отступ между:", 0, 50, 10, "px")
        self._gap_spin.on_value_changed(self._mark_dirty)
        layout.addWidget(self._gap_spin)

    # ─── Обработчики ─────────────────────────────────────

    def _on_position_changed(self, index: int):
        mode = self._position_combo.currentData()
        if mode:
            self._tm.update_config(position=mode)
        self._mark_dirty()

    def _on_edit_position(self):
        self._tm.start_position_editing(self)

    def _test_toast(self):
        """Показать тестовое уведомление."""
        self._sync_to_manager()
        QTimer.singleShot(0, lambda: self._tm.show_toast(
            "Тестовое уведомление",
            "Уведомления работают поверх всех окон!",
            "success",
        ))
        QTimer.singleShot(500, lambda: self._tm.show_toast(
            "Скриншот сохранён",
            "Таблетки · таблетки город",
            "screenshot",
        ))
        QTimer.singleShot(1000, lambda: self._tm.show_toast(
            "Информация",
            "Это обычное информационное уведомление",
            "info",
        ))

    def _mark_dirty(self, _=None):
        pass

    def _sync_to_manager(self):
        """Синхронизировать текущие значения UI с менеджером."""
        self._tm.update_config(
            position=self._position_combo.currentData() or DEFAULT_POSITION,
            scale=self._scale_combo.currentData() or 1.0,
            duration_sec=self._duration_spin.value(),
            max_visible=self._max_visible_spin.value(),
            gap=self._gap_spin.value(),
        )

    def _save_settings(self):
        """Сохранить настройки через колбэк."""
        self._sync_to_manager()
        if self._save_cb:
            self._save_cb()
        _log.info("Toast settings saved")

    def _load_config(self):
        """Загрузить текущую конфигурацию из менеджера в UI."""
        config = self._tm.get_config()

        # Позиция
        mode = config.get("position", DEFAULT_POSITION)
        idx = self._position_combo.findData(mode)
        if idx >= 0:
            self._position_combo.setCurrentIndex(idx)

        # Масштаб
        scale = config.get("scale", 1.0)
        for i in range(self._scale_combo.count()):
            if abs(self._scale_combo.itemData(i) - scale) < 0.01:
                self._scale_combo.setCurrentIndex(i)
                break

        # Поведение
        self._duration_spin.set_value(int(config.get("duration_sec", 2)))
        self._max_visible_spin.set_value(config.get("max_visible", 3))
        self._gap_spin.set_value(config.get("gap", 10))

        _log.debug("Toast settings loaded into UI")
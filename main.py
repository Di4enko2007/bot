"""EMS Assistant — главное окно."""
import signal
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

import keyboard

from PyQt6.QtCore import Qt, QTimer, QSize, QDate, QObject, pyqtSignal, QUrl, QEvent
from PyQt6.QtGui import QFont, QColor, QPixmap, QKeySequence, QDesktopServices, QPalette, QPainter
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QStackedWidget, QProgressBar, QScrollArea,
    QTableWidget, QTableWidgetItem, QHeaderView, QLineEdit,
    QTextEdit, QComboBox, QMessageBox, QSizePolicy, QStyle, QCheckBox,
    QAbstractItemView, QGridLayout, QInputDialog, QMenu, QDialog, QSpinBox,
)

import storage
from hotkey_system import HotkeyRegistry
from style import STYLE
from binder_page import BinderPage
from bot_settings_page import BotSettingsPage
from overlay import OverlayWindow
from toast_manager import ToastManager
from toast_settings_page import ToastSettingsPage
from optimizer import (
    hotkey_debouncer, TableUpdateGuard,
    validate_paths, validate_assets,
    is_valid_png,
)

import logger as _logger_module

_log = _logger_module.get_logger("ems.main")

LOCATION_MODES = ["city", "other"]


APP_DIR = storage.get_app_dir()
STAR_LOGO_PATH = APP_DIR / "assets" / "star_of_life.png"
ALARM_ICON_PATH = APP_DIR / "assets" / "alarm_clock.png"
CLOCK_ICON_PATH = APP_DIR / "assets" / "clock.png"
LOGO_DAY_PATH = APP_DIR / "assets" / "logo_day.png"
LOGO_NIGHT_PATH = APP_DIR / "assets" / "logo_night.png"

WEEKDAYS_RU = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
MONTHS_RU = ["января", "февраля", "марта", "апреля", "мая", "июня",
             "июля", "августа", "сентября", "октября", "ноября", "декабря"]
MONTHS_NOM_RU = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
                 "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]
WEEKDAYS_SHORT = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]

_CAL_NAV_BTN = """
QPushButton {
    background: transparent;
    border: none;
    color: #9ca3af;
    font-size: 18px;
    font-weight: 400;
}
QPushButton:hover { color: #374151; background: #f3f4f6; border-radius: 6px; }
"""


def _pixmap_label(path, size):
    label = QLabel()
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setFixedSize(size, size)
    label.setStyleSheet("background: transparent;")
    if path.is_file():
        pixmap = QPixmap(str(path))
        label.setPixmap(
            pixmap.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
    return label


def star_of_life_label(size=96):
    """Логотип Star of Life для карточки «Общие баллы»."""
    return _pixmap_label(STAR_LOGO_PATH, size)


def card(layout_cls=QVBoxLayout, padding=14):
    f = QFrame()
    f.setObjectName("card")
    lay = layout_cls(f)
    lay.setContentsMargins(padding, padding, padding, padding)
    lay.setSpacing(10)
    return f, lay


def fixed_card_height(frame, height):
    frame.setFixedHeight(height)
    frame.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)


class HotkeyEdit(QLineEdit):
    def __init__(self, text=""):
        super().__init__(text)
        self.is_binding = False
        self.setReadOnly(True)
        self.setPlaceholderText("Нажмите комбинацию")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def start_binding(self):
        self.is_binding = True
        self.setFocus()
        self.selectAll()
        self.setText("Нажмите клавиши...")

    def mousePressEvent(self, event):
        self.start_binding()
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (
            Qt.Key.Key_Control,
            Qt.Key.Key_Shift,
            Qt.Key.Key_Alt,
            Qt.Key.Key_Meta,
            Qt.Key.Key_AltGr,
            Qt.Key.Key_NumLock,
        ):
            parts = self._modifier_parts(event.modifiers())
            if parts:
                self.setText("+".join(parts) + "+...")
            return
        if key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            self.clear()
            self.is_binding = False
            return
        if key == Qt.Key.Key_Escape:
            if self.is_binding:
                self.clear()
            self.is_binding = False
            self.clearFocus()
            return

        parts = self._modifier_parts(event.modifiers())

        # Numpad keys (Key_0-Key_9 with KeypadModifier)
        if event.modifiers() & Qt.KeyboardModifier.KeypadModifier:
            if Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
                num_idx = key - Qt.Key.Key_0
                parts.append(f"Num{num_idx}")
                self.setText("+".join(parts))
                self.is_binding = False
                self.clearFocus()
                return

        key_text = QKeySequence(key).toString(QKeySequence.SequenceFormat.NativeText)
        if not key_text:
            key_text = event.text().upper()
        if not key_text:
            return
        parts.append(key_text.upper() if len(key_text) == 1 else key_text)
        self.setText("+".join(parts))
        self.is_binding = False
        self.clearFocus()

    def _modifier_parts(self, modifiers):
        parts = []
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            parts.append("Ctrl")
        if modifiers & Qt.KeyboardModifier.AltModifier:
            parts.append("Alt")
        if modifiers & Qt.KeyboardModifier.ShiftModifier:
            parts.append("Shift")
        if modifiers & Qt.KeyboardModifier.MetaModifier:
            parts.append("Win")
        return parts


class HotkeyBridge(QObject):
    triggered = pyqtSignal(int)


class HotkeyBindDialog(QDialog):
    def __init__(self, current_hotkey="", parent=None):
        super().__init__(parent)
        self.hotkey = ""
        self.setWindowTitle("Бинд клавиши")
        self.setModal(True)
        self.setObjectName("hotkeyDialog")
        self.setFixedSize(360, 220)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        title = QLabel("⌨  Назначить горячую клавишу")
        title.setObjectName("hotkeyDialogTitle")
        subtitle = QLabel("Нажмите нужную кнопку или комбинацию")
        subtitle.setObjectName("hotkeyDialogSubtitle")
        self.preview = QLabel(current_hotkey or "Ожидание нажатия...")
        self.preview.setObjectName("hotkeyPreview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)

        buttons = QHBoxLayout()
        cancel = QPushButton("Отмена")
        cancel.setObjectName("editorCancel")
        cancel.clicked.connect(self.reject)
        clear = QPushButton("Очистить")
        clear.setObjectName("ghost")
        clear.clicked.connect(self._clear)
        buttons.addWidget(clear)
        buttons.addStretch()
        buttons.addWidget(cancel)

        root.addWidget(title)
        root.addWidget(subtitle)
        root.addWidget(self.preview, 1)
        root.addLayout(buttons)

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.reject()
            return
        if key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            self._clear()
            return
        if key in (
            Qt.Key.Key_Control,
            Qt.Key.Key_Shift,
            Qt.Key.Key_Alt,
            Qt.Key.Key_Meta,
            Qt.Key.Key_AltGr,
            Qt.Key.Key_NumLock,
        ):
            parts = self._modifier_parts(event.modifiers())
            if parts:
                self.preview.setText("+".join(parts) + "+...")
            return

        parts = self._modifier_parts(event.modifiers())

        # Numpad keys (Key_0-Key_9 with KeypadModifier)
        if event.modifiers() & Qt.KeyboardModifier.KeypadModifier:
            if Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
                num_idx = key - Qt.Key.Key_0
                parts.append(f"Num{num_idx}")
                self.hotkey = "+".join(parts)
                self.preview.setText(self.hotkey)
                QTimer.singleShot(250, self.accept)
                return

        key_text = QKeySequence(key).toString(QKeySequence.SequenceFormat.NativeText)
        if not key_text:
            key_text = event.text().upper()
        if not key_text:
            return
        parts.append(key_text.upper() if len(key_text) == 1 else key_text)
        self.hotkey = "+".join(parts)
        self.preview.setText(self.hotkey)
        QTimer.singleShot(250, self.accept)

    def _modifier_parts(self, modifiers):
        parts = []
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            parts.append("Ctrl")
        if modifiers & Qt.KeyboardModifier.AltModifier:
            parts.append("Alt")
        if modifiers & Qt.KeyboardModifier.ShiftModifier:
            parts.append("Shift")
        if modifiers & Qt.KeyboardModifier.MetaModifier:
            parts.append("Win")
        return parts

    def _clear(self):
        self.hotkey = ""
        self.preview.setText("Очищено")
        QTimer.singleShot(180, self.accept)


def scroll_page(content):
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
    scroll.viewport().setStyleSheet("background: transparent; border: none;")
    scroll.setWidget(content)
    return scroll


class MiniCalendar(QWidget):
    """Светлый минималистичный календарь как на макете."""

    CELL = 26
    GAP = 2

    def __init__(self, parent=None):
        super().__init__(parent)
        self._today = QDate.currentDate()
        self._shown = QDate(self._today.year(), self._today.month(), 1)
        self._week_rows = 6

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 2, 0, 0)
        root.setSpacing(6)

        nav = QHBoxLayout()
        nav.setSpacing(4)
        self.prev_btn = QPushButton("‹")
        self.prev_btn.setFixedSize(26, 26)
        self.prev_btn.setStyleSheet(_CAL_NAV_BTN)
        self.prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.prev_btn.clicked.connect(self._prev_month)

        self.month_label = QLabel()
        self.month_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.month_label.setStyleSheet("font-size:12px;font-weight:600;color:#111827;")

        self.next_btn = QPushButton("›")
        self.next_btn.setFixedSize(26, 26)
        self.next_btn.setStyleSheet(_CAL_NAV_BTN)
        self.next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_btn.clicked.connect(self._next_month)

        nav.addWidget(self.prev_btn)
        nav.addWidget(self.month_label, 1)
        nav.addWidget(self.next_btn)
        root.addLayout(nav)

        weekdays = QHBoxLayout()
        weekdays.setSpacing(0)
        for name in WEEKDAYS_SHORT:
            lbl = QLabel(name)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setFixedHeight(16)
            lbl.setStyleSheet("font-size:10px;color:#9ca3af;font-weight:500;")
            weekdays.addWidget(lbl, 1)
        root.addLayout(weekdays)

        self.grid = QGridLayout()
        self.grid.setSpacing(self.GAP)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self._cells = []
        for row in range(6):
            row_cells = []
            for col in range(7):
                cell = QLabel("")
                cell.setAlignment(Qt.AlignmentFlag.AlignCenter)
                cell.setFixedSize(self.CELL, self.CELL)
                self.grid.addWidget(cell, row, col)
                row_cells.append(cell)
            self._cells.append(row_cells)
        root.addLayout(self.grid)
        self._refresh()

    @staticmethod
    def _weeks_in_month(year, month):
        first = QDate(year, month, 1)
        return (first.dayOfWeek() - 1 + first.daysInMonth() + 6) // 7

    @classmethod
    def height_for_weeks(cls, weeks):
        grid_h = weeks * cls.CELL + max(0, weeks - 1) * cls.GAP
        return 2 + 26 + 6 + 16 + 6 + grid_h

    def sizeHint(self):
        return QSize(220, self.height_for_weeks(self._week_rows))

    def _prev_month(self):
        self._shown = self._shown.addMonths(-1)
        self._refresh()

    def _next_month(self):
        self._shown = self._shown.addMonths(1)
        self._refresh()

    def _refresh(self):
        y, m = self._shown.year(), self._shown.month()
        self.month_label.setText(f"{MONTHS_NOM_RU[m - 1]} {y}")

        first = QDate(y, m, 1)
        start = first.addDays(-(first.dayOfWeek() - 1))
        weeks = self._weeks_in_month(y, m)
        self._week_rows = weeks

        for row in range(6):
            for col in range(7):
                cell = self._cells[row][col]
                if row >= weeks:
                    cell.hide()
                    continue
                cell.show()
                day = start.addDays(row * 7 + col)
                cell.setText(str(day.day()))
                in_month = day.month() == m
                is_today = day == self._today
                radius = self.CELL // 2

                if is_today:
                    cell.setStyleSheet(
                        f"font-size:11px;font-weight:600;color:#111827;"
                        f"background:#e5e7eb;border-radius:{radius}px;"
                    )
                elif in_month:
                    cell.setStyleSheet(
                        "font-size:11px;color:#374151;background:transparent;"
                    )
                else:
                    cell.setStyleSheet(
                        "font-size:11px;color:#d1d5db;background:transparent;"
                    )
        self.updateGeometry()


def hline_label(left_text, right_text, muted_right=False):
    row = QHBoxLayout()
    l = QLabel(left_text)
    l.setStyleSheet("font-size:12px;color:#374151;")
    r = QLabel(right_text)
    r.setStyleSheet(f"font-size:12px;color:{'#6b7280' if muted_right else '#111827'};font-weight:600;")
    row.addWidget(l)
    row.addStretch()
    row.addWidget(r)
    return row


def _apply_light_surface(
    widget: QWidget,
    text_color: str = "#475569",
    bg_color: str = "#ffffff",
) -> None:
    """Светлый фон и текст — не даём системной тёмной теме перекрасить виджет."""
    pal = widget.palette()
    pal.setColor(QPalette.ColorRole.Window, QColor(bg_color))
    pal.setColor(QPalette.ColorRole.Base, QColor(bg_color))
    pal.setColor(QPalette.ColorRole.Text, QColor(text_color))
    widget.setPalette(pal)
    widget.setAutoFillBackground(True)


def _memo_divider() -> QFrame:
    line = QFrame()
    line.setObjectName("memoDivider")
    line.setFrameShape(QFrame.Shape.HLine)
    line.setFixedHeight(1)
    return line


def _memo_rule_row(name: str, points_text: str, *, alt: bool = False) -> QWidget:
    row = QWidget()
    row.setObjectName("memoRowAlt" if alt else "memoRow")
    row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    _apply_light_surface(row, bg_color="#f8fafc" if alt else "#ffffff")
    lay = QHBoxLayout(row)
    lay.setContentsMargins(6, 2, 6, 2)
    lay.setSpacing(8)
    name_l = QLabel(name)
    name_l.setObjectName("memoName")
    name_l.setWordWrap(True)
    _apply_light_surface(name_l, "#475569")
    pts_l = QLabel(points_text)
    pts_l.setObjectName("memoPoints")
    pts_pal = pts_l.palette()
    pts_pal.setColor(QPalette.ColorRole.Window, QColor("#ecfdf5"))
    pts_pal.setColor(QPalette.ColorRole.Text, QColor("#047857"))
    pts_l.setPalette(pts_pal)
    pts_l.setAutoFillBackground(True)
    pts_l.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lay.addWidget(name_l, 1)
    lay.addWidget(pts_l, 0)
    return row


def _memo_panel_height(data: dict) -> int:
    """Высота карточки: все пункты памятки в одну колонку без прокрутки."""
    n = len(storage.get_point_rules(data))
    return 56 + 28 + n * 26 + max(0, n - 1) + 36


def _build_memo_panel(data: dict, declension) -> QWidget:
    panel = QWidget()
    panel.setObjectName("memoBody")
    panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    _apply_light_surface(panel)
    lay = QVBoxLayout(panel)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    for i, rule in enumerate(storage.get_point_rules(data)):
        if i > 0:
            lay.addWidget(_memo_divider())
        pts = f"+{rule['points']} {declension(rule['points'])}"
        lay.addWidget(_memo_rule_row(rule["name"], pts, alt=(i % 2 == 1)))
    return panel


def _format_action_time(log: dict) -> str:
    return (log.get("time") or "")[:5]


def _action_row_widget(log: dict) -> QWidget:
    row = QWidget()
    row.setObjectName("actionRow")
    lay = QHBoxLayout(row)
    lay.setContentsMargins(0, 4, 0, 4)
    lay.setSpacing(8)
    time_l = QLabel(_format_action_time(log))
    time_l.setObjectName("actionTime")
    time_l.setFixedWidth(70)
    icon_l = QLabel(log.get("icon", "📋"))
    icon_l.setStyleSheet("font-size: 13px;")
    icon_l.setFixedWidth(18)
    name_l = QLabel(log["action"])
    name_l.setObjectName("actionName")
    name_l.setWordWrap(True)
    pts_n = int(log.get("points", 0))
    pts_l = QLabel(f"+{pts_n}")
    pts_l.setObjectName("actionPoints")
    pts_l.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lay.addWidget(time_l)
    lay.addWidget(icon_l)
    lay.addWidget(name_l, 1)
    lay.addWidget(pts_l)
    return row


SIDEBAR_WIDTH = 200
LOGO_WIDTH = 280


class TopBar(QWidget):
    """Верхняя шапка: логотип + статус + 3 карточки в одной строке."""

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ── Угол: кнопки управления окном ──
        controls_row = QHBoxLayout()
        controls_row.setSpacing(6)
        controls_row.setContentsMargins(8, 4, 8, 0)
        controls_row.addStretch()

        min_btn = QPushButton("−")
        min_btn.setFixedSize(22, 22)
        min_btn.setStyleSheet(
            "QPushButton { background: #e5e7eb; color: #6b7280; border: none; "
            "border-radius: 11px; font-size: 14px; font-weight: 700; padding: 0; }"
            "QPushButton:hover { background: #d1d5db; }"
        )
        min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        min_btn.clicked.connect(lambda: self.window().showMinimized())

        close_btn = QPushButton("×")
        close_btn.setFixedSize(22, 22)
        close_btn.setStyleSheet(
            "QPushButton { background: #fee2e2; color: #ef4444; border: none; "
            "border-radius: 11px; font-size: 14px; font-weight: 700; padding: 0; }"
            "QPushButton:hover { background: #fecaca; }"
        )
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(lambda: self.window().close())

        controls_row.addWidget(min_btn)
        controls_row.addWidget(close_btn)
        layout.addLayout(controls_row)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        # Логотип
        title_frame, tl = card(QHBoxLayout, padding=16)
        title_frame.setFixedHeight(78)
        title_frame.setMinimumWidth(220)
        title_frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        logo = QLabel("✚")
        logo.setFixedSize(44, 44)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setStyleSheet(
            "font-size:24px;color:#3b82f6;background:#eff6ff;border-radius:22px;"
        )
        text = QVBoxLayout()
        text.setSpacing(2)
        t1 = QLabel("EMS ASSISTANT")
        t1.setObjectName("title")
        t2 = QLabel("Advanced EMS & RP Assist System")
        t2.setObjectName("subtitle")
        text.addWidget(t1)
        text.addWidget(t2)
        tl.addWidget(logo)
        tl.addLayout(text)
        tl.addStretch()
        top_row.addWidget(title_frame, 1)

        # Три чип-карточки
        self.time_chip = self._chip(
            "00:00:00", "—", icon_path=CLOCK_ICON_PATH, icon_size=48
        )
        self.night_chip = self._chip("День", "", icon_path=LOGO_DAY_PATH, icon_size=50)
        self.until_chip = self._chip(
            "До 22:00", "00:00:00", icon_path=ALARM_ICON_PATH, icon_size=42
        )
        top_row.addWidget(self.time_chip, 1)
        top_row.addWidget(self.night_chip, 1)
        top_row.addWidget(self.until_chip, 1)

        # Статус системы (крайний справа)
        self.status_frame, sl = card(QHBoxLayout, padding=14)
        self.status_frame.setFixedHeight(78)
        self.status_frame.setMinimumWidth(220)
        self.status_frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.status_dot = QLabel("●")
        self.status_dot.setStyleSheet("color:#10b981;font-size:12px;")
        col = QVBoxLayout()
        col.setSpacing(2)
        self.status_title = QLabel("Система активна")
        self.status_title.setObjectName("cardTitle")
        self.status_subtitle = QLabel("Отслеживание включено")
        self.status_subtitle.setObjectName("muted")
        col.addWidget(self.status_title)
        col.addWidget(self.status_subtitle)
        self.status_btn = QPushButton("Остановить")
        self.status_btn.setObjectName("ghost")
        self.status_btn.setFixedHeight(34)
        self.status_btn.clicked.connect(self.toggle_system)
        sl.addWidget(self.status_dot)
        sl.addLayout(col)
        sl.addStretch()
        sl.addWidget(self.status_btn)
        top_row.addWidget(self.status_frame, 1)

        layout.addLayout(top_row)

        self.system_active = True
        self.on_status_changed = None  # будет установлен из MainWindow

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_time)
        self.timer.start(1000)
        self.update_time()

    def toggle_system(self):
        self.system_active = not self.system_active
        if self.system_active:
            self.status_dot.setStyleSheet("color:#10b981;font-size:12px;")
            self.status_title.setText("Система активна")
            self.status_subtitle.setText("Отслеживание включено")
            self.status_btn.setText("Остановить")
            expected = "ghost"
        else:
            self.status_dot.setStyleSheet("color:#ef4444;font-size:12px;")
            self.status_title.setText("Система приостановлена")
            self.status_subtitle.setText("Горячие клавиши отключены")
            self.status_btn.setText("Запустить")
            expected = "primary"
        if self.status_btn.objectName() != expected:
            self.status_btn.setObjectName(expected)
            self.status_btn.style().unpolish(self.status_btn)
            self.status_btn.style().polish(self.status_btn)
        if self.on_status_changed:
            self.on_status_changed(self.system_active)

    def _chip(self, title, subtitle, icon_text=None, icon_path=None, icon_size=22):
        frame, lay = card(QHBoxLayout, padding=14)
        frame.setFixedHeight(78)
        frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        if icon_path is not None:
            ic = _pixmap_label(icon_path, icon_size)
        else:
            ic = QLabel(icon_text or "")
            ic.setStyleSheet("font-size:18px;")
            ic.setFixedWidth(28)
            ic.setAlignment(Qt.AlignmentFlag.AlignCenter)

        col = QVBoxLayout()
        col.setSpacing(2)
        col.setContentsMargins(0, 12, 0, 0)

        a = QLabel(title)
        a.setObjectName("cardTitle")
        a.setAlignment(Qt.AlignmentFlag.AlignLeft)

        b = QLabel(subtitle)
        b.setObjectName("muted")
        b.setAlignment(Qt.AlignmentFlag.AlignLeft)

        col.addWidget(a)
        col.addWidget(b)

        # Иконка слева с вертикальным центрированием
        lay.addWidget(ic, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        # Контейнер текста занимает всё пространство
        text_wrap = QWidget()
        text_wrap.setLayout(col)
        lay.addWidget(text_wrap, 1)

        frame._title_label = a
        frame._subtitle_label = b
        frame._icon_label = ic

        return frame

    def update_time(self):
        now = datetime.now()
        self.time_chip._title_label.setText(now.strftime("%H:%M:%S"))
        self.time_chip._subtitle_label.setText(
            f"{WEEKDAYS_RU[now.weekday()]}, {now.day} {MONTHS_RU[now.month - 1]}"
        )
        if storage.is_night():
            self.night_chip._title_label.setText("Ночь")
            self.night_chip._subtitle_label.setText("")
            if LOGO_NIGHT_PATH.is_file():
                pix = QPixmap(str(LOGO_NIGHT_PATH)).scaled(55, 55, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                self.night_chip._icon_label.setPixmap(pix)
        else:
            self.night_chip._title_label.setText("День")
            self.night_chip._subtitle_label.setText("")
            if LOGO_DAY_PATH.is_file():
                pix = QPixmap(str(LOGO_DAY_PATH)).scaled(40, 40, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                self.night_chip._icon_label.setPixmap(pix)
        if now.hour < 22:
            end = now.replace(hour=22, minute=0, second=0, microsecond=0)
            delta = end - now
            h, rem = divmod(int(delta.total_seconds()), 3600)
            m, s = divmod(rem, 60)
            self.until_chip._title_label.setText("До 22:00")
            self.until_chip._subtitle_label.setText(f"{h:02d}:{m:02d}:{s:02d}")
        else:
            self.until_chip._title_label.setText("Ночь")
            self.until_chip._subtitle_label.setText("До 06:00")


class Sidebar(QWidget):
    NAV = [
        ("home", "Главная", QStyle.StandardPixmap.SP_DirHomeIcon),
        ("screenshots", "Скриншоты", QStyle.StandardPixmap.SP_FileDialogDetailedView),
        ("binders", "Биндеры", QStyle.StandardPixmap.SP_ComputerIcon),
        ("logs", "Логи", QStyle.StandardPixmap.SP_FileDialogContentsView),
        ("stats", "Статистика", QStyle.StandardPixmap.SP_FileDialogInfoView),
        ("bot_settings", "Настройки бота", QStyle.StandardPixmap.SP_MessageBoxQuestion),
        ("toast_settings", "Уведомления", QStyle.StandardPixmap.SP_ComputerIcon),
    ]

    def __init__(self, on_nav):
        super().__init__()
        self.on_nav = on_nav
        self.setFixedWidth(SIDEBAR_WIDTH)

        sidebar_frame = QFrame()
        sidebar_frame.setObjectName("sidebar")
        lay = QVBoxLayout(sidebar_frame)
        lay.setContentsMargins(12, 14, 12, 14)
        lay.setSpacing(4)

        self.buttons = {}
        for key, label, pix in self.NAV:
            b = QPushButton(f"  {label}")
            b.setObjectName("navBtn")
            b.setFixedHeight(44)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setIcon(self.style().standardIcon(pix))
            b.setIconSize(QSize(18, 18))
            b.clicked.connect(lambda _, k=key: self.select(k))
            lay.addWidget(b)
            self.buttons[key] = b

        lay.addStretch()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(sidebar_frame)
        self._highlight("home")

    def select(self, key):
        self._highlight(key)
        self.on_nav(key)

    def _highlight(self, key):
        for k, b in self.buttons.items():
            expected = "navBtnActive" if k == key else "navBtn"
            if b.objectName() != expected:
                b.setObjectName(expected)
                b.style().unpolish(b)
                b.style().polish(b)


class Switch(QCheckBox):
    """Красивый переключатель-тоггл с круглым ползунком."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(40, 22)
        self._bg_off = QColor("#93c5fd")
        self._bg_on = QColor("#3b82f6")
        self._knob = QColor("#ffffff")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        is_checked = self.isChecked()

        # Фон
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#3b82f6"))
        painter.drawRoundedRect(self.rect(), 11, 11)

        # Ползунок
        painter.setBrush(self._knob)
        margin = 2
        knob_size = self.height() - margin * 2
        x = margin if is_checked else self.width() - margin - knob_size
        y = margin
        painter.drawEllipse(x, y, knob_size, knob_size)
        painter.end()

    def mousePressEvent(self, event):
        self.setChecked(not self.isChecked())

    def hitButton(self, pos):
        return self.rect().contains(pos)


class HomePage(QWidget):

    def __init__(self, data, refresh_cb):
        super().__init__()
        self.data = data
        self.refresh_cb = refresh_cb
        self.memo_f5 = None
        self.memo_l5 = None
        self.memo_panel = None
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0); root.setSpacing(12)

        row1 = QHBoxLayout()
        row1.setSpacing(12)
        row1_h = MiniCalendar.height_for_weeks(6) + 52

        f1, l1 = card(padding=20)
        fixed_card_height(f1, row1_h)
        f1.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._fill_points_card(l1, data)
        row1.addWidget(f1, 1)

        f3, l3 = card()
        fixed_card_height(f3, row1_h)
        f3.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        l3.addWidget(self._h("До цели"))
        goal = data["settings"].get("next_goal", 300)
        pts = data.get("total_points", 0)
        remaining = max(goal - pts, 0)
        self.goal_remaining = QLabel(f"До {goal} баллов осталось")
        self.goal_remaining.setObjectName("small")
        l3.addWidget(self.goal_remaining)
        self.goal_big = QLabel(f"{remaining} баллов")
        self.goal_big.setStyleSheet("font-size:36px;font-weight:700;color:#111827;")
        l3.addWidget(self.goal_big)
        self.goal_bar = QProgressBar(); self.goal_bar.setMaximum(goal); self.goal_bar.setValue(min(pts, goal))
        self.goal_bar.setTextVisible(False)
        l3.addWidget(self.goal_bar)
        self.goal_caption = QLabel(f"{pts} / {goal}")
        self.goal_caption.setObjectName("small")
        self.goal_caption.setAlignment(Qt.AlignmentFlag.AlignRight)
        l3.addWidget(self.goal_caption)
        l3.addSpacing(50)
        self.goal_edit_btn = QPushButton("Изменить")
        self.goal_edit_btn.setObjectName("ghost")
        self.goal_edit_btn.setFixedHeight(32)
        self.goal_edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.goal_edit_btn.clicked.connect(self._edit_goal)
        l3.addWidget(self.goal_edit_btn)
        l3.addStretch()
        row1.addWidget(f3, 1)

        f4, l4 = card()
        f4.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        l4.addWidget(self._h("Настройки локаций (Баллы за действия)"))
        self._build_location_toggles(l4)
        fixed_card_height(f4, row1_h)
        row1.addWidget(f4, 1)

        row1_wrap = QWidget()
        row1_wrap.setFixedHeight(row1_h)
        row1_wrap.setLayout(row1)
        row1_wrap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        root.addWidget(row1_wrap)

        # Row 2: bottom info

        row2 = QHBoxLayout(); row2.setSpacing(12)

        memo_panel = _build_memo_panel(data, self._declension)
        memo_panel.adjustSize()
        row2_h = max(_memo_panel_height(data), memo_panel.sizeHint().height() + 48)

        f5, l5 = card()
        fixed_card_height(f5, row2_h)
        f5.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.memo_f5 = f5
        self.memo_l5 = l5
        self.memo_panel = memo_panel
        memo_header = QHBoxLayout()
        memo_header.addWidget(self._h("Памятка баллов"))
        memo_header.addStretch()
        edit_btn = QPushButton("⚙")
        edit_btn.setObjectName("ghost")
        edit_btn.setFixedSize(28, 28)
        edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        edit_btn.setStyleSheet("font-size: 14px; padding: 0;")
        edit_btn.clicked.connect(self._edit_point_rules)
        memo_header.addWidget(edit_btn)
        l5.addLayout(memo_header)
        l5.addWidget(memo_panel)
        row2.addWidget(f5)

        f6, l6 = card()
        fixed_card_height(f6, row2_h)
        f6.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        l6.addWidget(self._h("Последние действия"))
        self.actions_layout = QVBoxLayout()
        self.actions_layout.setSpacing(0)
        self.actions_layout.setContentsMargins(0, 2, 0, 0)
        l6.addLayout(self.actions_layout, 1)
        l6.addStretch()
        view_all = QPushButton("Открыть все логи  →"); view_all.setObjectName("ghost")
        l6.addWidget(view_all)
        row2.addWidget(f6)

        row2_wrap = QWidget()
        row2_wrap.setFixedHeight(row2_h)
        row2_wrap.setLayout(row2)
        row2_wrap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        root.addWidget(row2_wrap)
        root.addStretch(1)

        self.refresh()

    def _h(self, text):
        l = QLabel(text)
        l.setObjectName("cardTitle")
        return l

    def _fill_points_card(self, layout, data):
        layout.addWidget(self._h("Общие баллы"))
        layout.addSpacing(6)

        body = QHBoxLayout()
        body.setSpacing(8)
        left = QVBoxLayout()
        left.setSpacing(2)

        file_stats = storage.calculate_file_stats(data)
        today_pts = storage.get_today_totals(data)["total_points"]
        self.points_label = QLabel(str(file_stats["total_points"]))
        self.points_label.setObjectName("bigNumber")

        unit = QLabel("баллов")
        unit.setObjectName("pointsUnit")

        left.addWidget(self.points_label)
        left.addWidget(unit)
        left.addStretch()

        logo = star_of_life_label(130)
        body.addLayout(left, 1)
        body.addWidget(logo, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        layout.addLayout(body)

        self.today_label = QLabel(
            f"+{today_pts} {self._declension(today_pts)} сегодня"
        )
        self.today_label.setObjectName("pointsDelta")
        layout.addSpacing(30)
        layout.addWidget(self.today_label)

        layout.addStretch()

    def _declension(self, n):
        n = abs(n) % 100
        if 11 <= n <= 14: return "баллов"
        n = n % 10
        if n == 1: return "балл"
        if 2 <= n <= 4: return "балла"
        return "баллов"

    def refresh(self):
        file_stats = storage.calculate_file_stats(self.data)
        total_pts = file_stats["total_points"]

        self.points_label.setText(str(total_pts))
        today_totals = storage.get_today_totals(self.data)
        today_total = today_totals["total_points"]
        self.today_label.setText(f"+{today_total} {self._declension(today_total)} сегодня")

        goal = self.data["settings"].get("next_goal", 300)
        remaining = max(goal - total_pts, 0)
        self.goal_big.setText(f"{remaining} {self._declension(remaining)}")
        self.goal_bar.setMaximum(goal)
        self.goal_bar.setValue(min(total_pts, goal))
        self.goal_caption.setText(f"{total_pts} / {goal}")

        # Последние действия (10 записей)
        while self.actions_layout.count():
            item = self.actions_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())
        recent = self.data.get("logs", [])[:10]
        if not recent:
            empty = QLabel("Пока нет действий")
            empty.setObjectName("actionEmpty")
            self.actions_layout.addWidget(empty)
        else:
            for i, log in enumerate(recent):
                if i > 0:
                    self.actions_layout.addWidget(_memo_divider())
                self.actions_layout.addWidget(_action_row_widget(log))
        self.actions_layout.addStretch()

    def _clear_layout(self, lay):
        while lay.count():
            item = lay.takeAt(0)
            if item.widget(): item.widget().deleteLater()
            elif item.layout(): self._clear_layout(item.layout())

    def _edit_goal(self):
        current = self.data["settings"].get("next_goal", 300)
        value, ok = QInputDialog.getInt(
            self, "Изменить цель", "Введите новое количество баллов для цели:",
            value=current, min=1, max=100000, step=10,
        )
        if ok:
            self.data["settings"]["next_goal"] = value
            storage.save_data(self.data)
            self.refresh()

    def _build_location_toggles(self, layout):
        configs = [
            ("💊", "Таблетки", "Город", "Сендик/Палето", "tablets"),
            ("📝", "Медкарта", "Город/Сендик", "Палето", "medcard"),
            ("💉", "Вакцина", "Город", "Сендик/Палето", "vaccines"),
        ]
        self._location_toggle_rows = []
        for icon, name, left_lbl, right_lbl, area in configs:
            row = QHBoxLayout()
            row.setSpacing(6)

            icon_lbl = QLabel(icon)
            icon_lbl.setStyleSheet("font-size: 14px;")
            row.addWidget(icon_lbl)

            name_lbl = QLabel(name)
            name_lbl.setStyleSheet("font-size: 12px; color: #374151; font-weight: 500;")
            row.addWidget(name_lbl)
            row.addStretch()

            left = QLabel(left_lbl)
            left.setStyleSheet("font-size: 11px; color: #6b7280;")
            row.addWidget(left)

            toggle = Switch()
            toggle.stateChanged.connect(self._on_location_toggle_changed)
            row.addWidget(toggle)

            right = QLabel(right_lbl)
            right.setStyleSheet("font-size: 11px; color: #6b7280;")
            row.addWidget(right)

            layout.addLayout(row)
            self._location_toggle_rows.append((left, toggle, right, area))

        info_row = QHBoxLayout()
        info_row.setSpacing(4)
        info_icon = QLabel("ⓘ")
        info_icon.setStyleSheet("font-size: 11px; color: #9ca3af;")
        info_row.addWidget(info_icon)
        info = QLabel("От выбранной локации зависит количество баллов за действия")
        info.setStyleSheet("font-size: 10px; color: #9ca3af;")
        info.setWordWrap(True)
        info_row.addWidget(info, 1)
        layout.addLayout(info_row)

        self._sync_location_toggles()

    def _on_location_toggle_changed(self, _state):
        sender = self.sender()
        for left, toggle, right, area in self._location_toggle_rows:
            if toggle == sender:
                mode = "city" if toggle.isChecked() else "other"
                storage.set_area_mode(self.data, area, mode)
                storage.save_data(self.data)
                self._sync_location_toggles()
                if self.refresh_cb:
                    self.refresh_cb()
                return

    def _sync_location_toggles(self):
        for left, toggle, right, area in self._location_toggle_rows:
            mode = storage.get_area_mode(self.data, area)
            checked = mode == "city"
            toggle.blockSignals(True)
            toggle.setChecked(checked)
            toggle.blockSignals(False)
            if checked:
                left.setStyleSheet("font-size: 11px; color: #3b82f6; font-weight: 600;")
                right.setStyleSheet("font-size: 11px; color: #9ca3af;")
            else:
                left.setStyleSheet("font-size: 11px; color: #9ca3af;")
                right.setStyleSheet("font-size: 11px; color: #3b82f6; font-weight: 600;")

    def _edit_point_rules(self):
        dialog = PointRulesDialog(self.data, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            storage.save_data(self.data)
            self._refresh_memo_panel()

    def _refresh_memo_panel(self):
        if self.memo_panel is None or self.memo_l5 is None or self.memo_f5 is None:
            return
        self.memo_l5.removeWidget(self.memo_panel)
        self.memo_panel.deleteLater()
        self.memo_panel = _build_memo_panel(self.data, self._declension)
        self.memo_panel.adjustSize()
        new_h = max(_memo_panel_height(self.data), self.memo_panel.sizeHint().height() + 48)
        self.memo_f5.setFixedHeight(new_h)
        self.memo_l5.addWidget(self.memo_panel)


class PointRulesDialog(QDialog):
    def __init__(self, data, parent=None):
        super().__init__(parent)
        self.data = data
        self.setWindowTitle("Настройка баллов")
        self.setObjectName("pointRulesDialog")
        self.setFixedSize(520, 540)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 20, 20, 20)

        info = QLabel("Измените количество баллов за каждое действие:")
        info.setObjectName("sectionSubtitle")
        layout.addWidget(info)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        layout.addWidget(scroll, 1)

        container = QWidget()
        container.setStyleSheet("background: transparent;")
        container_lay = QVBoxLayout(container)
        container_lay.setSpacing(8)
        container_lay.setContentsMargins(0, 0, 0, 0)
        container_lay.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(container)

        rules = storage.get_point_rules(data)
        self.spin_boxes = []
        for i, rule in enumerate(rules):
            row_frame, row_lay = card(QHBoxLayout, padding=10)
            row_frame.setObjectName("pointRuleCard")

            name_lbl = QLabel(rule["name"])
            row_lay.addWidget(name_lbl, 1)

            minus_btn = QPushButton("−")
            minus_btn.setObjectName("pointStepBtn")
            minus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            row_lay.addWidget(minus_btn)

            spin = QSpinBox()
            spin.setObjectName("pointSpin")
            spin.setRange(0, 100)
            spin.setValue(rule["points"])
            spin.setFixedSize(60, 28)
            spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
            spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            row_lay.addWidget(spin)
            self.spin_boxes.append((i, spin))

            plus_btn = QPushButton("+")
            plus_btn.setObjectName("pointStepBtn")
            plus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            row_lay.addWidget(plus_btn)

            minus_btn.clicked.connect(lambda checked, s=spin: s.setValue(max(0, s.value() - 1)))
            plus_btn.clicked.connect(lambda checked, s=spin: s.setValue(min(100, s.value() + 1)))

            container_lay.addWidget(row_frame)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        save_btn = QPushButton("Сохранить")
        save_btn.setObjectName("primary")
        save_btn.setFixedHeight(36)
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self._save)
        btn_row.addWidget(save_btn)
        cancel_btn = QPushButton("Отмена")
        cancel_btn.setObjectName("ghost")
        cancel_btn.setFixedHeight(36)
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)
        layout.addLayout(btn_row)

    def _save(self):
        rules = storage.get_point_rules(self.data)
        for idx, spin in self.spin_boxes:
            rules[idx]["points"] = spin.value()
        self.data["point_rules"] = rules
        self.accept()


class LogsPage(QWidget):
    PAGE_SIZE = 12

    def __init__(self, data):
        super().__init__()
        self.data = data
        self.current_page = 0
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        f, l = card()
        head = QHBoxLayout()
        col = QVBoxLayout()
        t = QLabel("Логи")
        t.setObjectName("sectionTitle")
        s = QLabel("История действий в системе")
        s.setObjectName("sectionSubtitle")
        col.addWidget(t)
        col.addWidget(s)
        head.addLayout(col)
        head.addStretch()
        l.addLayout(head)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["КОГДА", "ДЕЙСТВИЕ", "БАЛЛЫ"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        l.addWidget(self.table)

        footer = QHBoxLayout()
        self.total_label = QLabel("Всего записей: 0")
        self.total_label.setObjectName("muted")
        footer.addWidget(self.total_label)
        footer.addStretch()
        self.page_label = QLabel("1")
        self.page_label.setStyleSheet("font-weight:700;color:#111827;padding:4px 10px;background:#f3f4f6;border-radius:6px;")
        self.prev_btn = QPushButton("‹")
        self.prev_btn.setObjectName("ghost")
        self.prev_btn.setFixedSize(32, 32)
        self.next_btn = QPushButton("›")
        self.next_btn.setObjectName("ghost")
        self.next_btn.setFixedSize(32, 32)
        self.prev_btn.clicked.connect(self.prev_page)
        self.next_btn.clicked.connect(self.next_page)
        footer.addWidget(self.prev_btn)
        footer.addWidget(self.page_label)
        footer.addWidget(self.next_btn)
        l.addLayout(footer)

        root.addWidget(f)
        self.refresh()

    def prev_page(self):
        if self.current_page > 0:
            self.current_page -= 1
            self.refresh()

    def next_page(self):
        total_pages = max(1, (len(self.data["logs"]) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        if self.current_page < total_pages - 1:
            self.current_page += 1
            self.refresh()

    @staticmethod
    def _format_when(log: dict) -> str:
        return (log.get("time") or "")[:8]

    @staticmethod
    def _declension_pts(n: int) -> str:
        n = abs(n) % 100
        if 11 <= n <= 14:
            return "баллов"
        n = n % 10
        if n == 1:
            return "балл"
        if 2 <= n <= 4:
            return "балла"
        return "баллов"

    def refresh(self):
        logs = self.data.get("logs", [])
        total_pages = max(1, (len(logs) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        self.current_page = min(self.current_page, total_pages - 1)
        start = self.current_page * self.PAGE_SIZE
        page_logs = logs[start : start + self.PAGE_SIZE]

        if not logs:
            self.table.setRowCount(1)
            self.table.setRowHeight(0, 52)
            empty = QTableWidgetItem("Пока нет записей — сделайте скриншот с вкладки «Скриншоты»")
            empty.setForeground(QColor("#9ca3af"))
            self.table.setItem(0, 0, QTableWidgetItem("—"))
            self.table.setItem(0, 1, empty)
            self.table.setItem(0, 2, QTableWidgetItem("—"))
            self.prev_btn.setEnabled(False)
            self.next_btn.setEnabled(False)
            self.total_label.setText("Всего записей: 0")
            self.page_label.setText("1")
            return

        self.prev_btn.setEnabled(self.current_page > 0)
        self.next_btn.setEnabled(self.current_page < total_pages - 1)

        with TableUpdateGuard(self.table):
            self.table.setRowCount(len(page_logs))
            for i, log in enumerate(page_logs):
                self.table.setRowHeight(i, 44)
                when_it = QTableWidgetItem(self._format_when(log))
                self.table.setItem(i, 0, when_it)
                action = f"{log.get('icon', '')}  {log['action']}".strip()
                self.table.setItem(i, 1, QTableWidgetItem(action))
                pts_n = int(log.get("points", 0))
                pts = QTableWidgetItem(f"+{pts_n} {self._declension_pts(pts_n)}")
                pts.setForeground(QColor("#10b981"))
                pts.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                f = QFont()
                f.setWeight(QFont.Weight.DemiBold)
                pts.setFont(f)
                self.table.setItem(i, 2, pts)

        self.total_label.setText(f"Всего записей: {len(logs)}")
        self.page_label.setText(str(self.current_page + 1))


class StatsPage(QWidget):
    def __init__(self, data):
        super().__init__()
        self.data = data
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(12)

        f, l = card()
        head = QHBoxLayout()
        col = QVBoxLayout()
        t = QLabel("Статистика"); t.setObjectName("sectionTitle")
        s = QLabel("Подробная статистика по скриншотам из папок"); s.setObjectName("sectionSubtitle")
        col.addWidget(t); col.addWidget(s)
        head.addLayout(col); head.addStretch()
        l.addLayout(head)

        # Two chips
        file_stats = storage.calculate_file_stats(self.data)
        chips = QHBoxLayout(); chips.setSpacing(12)
        
        c1, cl1 = card()
        fixed_card_height(c1, 110)
        cl1.addWidget(self._small_h("Всего баллов"))
        row1 = QHBoxLayout()
        self.stats_total_number = QLabel(str(file_stats["total_points"]))
        self.stats_total_number.setStyleSheet("font-size:38px;font-weight:700;")
        n1u = QLabel("баллов"); n1u.setObjectName("muted")
        c1col = QVBoxLayout(); c1col.addWidget(self.stats_total_number); c1col.addWidget(n1u)
        row1.addLayout(c1col); row1.addStretch()
        ic = QLabel("✚"); ic.setStyleSheet("font-size:36px;color:#d1d5db;")
        row1.addWidget(ic, alignment=Qt.AlignmentFlag.AlignTop)
        cl1.addLayout(row1)
        chips.addWidget(c1)

        c2, cl2 = card()
        fixed_card_height(c2, 110)
        cl2.addWidget(self._small_h("Всего файлов"))
        row2 = QHBoxLayout()
        self.stats_files_number = QLabel(str(file_stats["total_files"]))
        self.stats_files_number.setStyleSheet("font-size:38px;font-weight:700;")
        n2u = QLabel("файлов"); n2u.setObjectName("muted")
        c2col = QVBoxLayout(); c2col.addWidget(self.stats_files_number); c2col.addWidget(n2u)
        row2.addLayout(c2col); row2.addStretch()
        ic2 = QLabel("📸"); ic2.setStyleSheet("font-size:36px;color:#d1d5db;")
        row2.addWidget(ic2, alignment=Qt.AlignmentFlag.AlignTop)
        cl2.addLayout(row2)
        chips.addWidget(c2)

        l.addLayout(chips)

        # One unified table — list of all actions with file-based stats
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Действие", "Выполнено", "Баллы за 1 действие", "Всего баллов"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        l.addWidget(self.table)

        # Grand total
        self.total_frame = QFrame()
        self.total_frame.setStyleSheet("background:#fffbeb;border:1px solid #fde68a;border-radius:8px;")
        total_lay = QHBoxLayout(self.total_frame)
        total_lay.setContentsMargins(14, 10, 14, 10)
        self.grand_total_label = QLabel(f"Итого: {file_stats['total_points']} баллов")
        self.grand_total_label.setStyleSheet("font-size:14px;font-weight:700;color:#92400e;")
        total_lay.addWidget(self.grand_total_label)
        total_lay.addStretch()
        total_lay.addWidget(QLabel("📊"))
        l.addWidget(self.total_frame)

        root.addWidget(f)

        self.refresh()

    def refresh(self):
        self._refresh_table()

    def _refresh_table(self):
        """Заполняет единую таблицу статистики из реальных файлов скриншотов."""
        file_stats = storage.calculate_file_stats(self.data)
        categories = file_stats["categories"]

        with TableUpdateGuard(self.table):
            self.table.setRowCount(len(categories))
            total_files = 0
            total_pts = 0

            for i, cat in enumerate(categories):
                self.table.setRowHeight(i, 42)
                pts_per_action = cat.get("points_per", 0)

                self.table.setItem(i, 0, QTableWidgetItem(cat["name"]))
                it1 = QTableWidgetItem(str(cat["count"]))
                it1.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if cat["count"] == 0:
                    it1.setForeground(QColor("#9ca3af"))
                self.table.setItem(i, 1, it1)
                it2 = QTableWidgetItem(f"{pts_per_action} {self._decl(pts_per_action)}" if pts_per_action else "")
                it2.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(i, 2, it2)
                it3 = QTableWidgetItem(str(cat["points"]))
                it3.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if cat["points"] == 0:
                    it3.setForeground(QColor("#9ca3af"))
                self.table.setItem(i, 3, it3)

                total_files += cat["count"]
                total_pts += cat["points"]

            # Итоговая строка
            total_row = len(categories)
            self.table.setRowCount(total_row + 1)
            self.table.setRowHeight(total_row, 42)
            total_item = QTableWidgetItem("Итого")
            total_item.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            self.table.setItem(total_row, 0, total_item)
            tc = QTableWidgetItem(str(total_files))
            tc.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            tc.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            self.table.setItem(total_row, 1, tc)
            self.table.setItem(total_row, 2, QTableWidgetItem(""))
            tp = QTableWidgetItem(str(total_pts))
            tp.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            tp.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            tp.setForeground(QColor("#d97706"))
            self.table.setItem(total_row, 3, tp)

        # Обновляем чипы и итог (это вне TableUpdateGuard — только setText)
        self.stats_total_number.setText(str(total_pts))
        self.stats_files_number.setText(str(total_files))
        self.grand_total_label.setText(f"Итого: {total_pts} баллов")

    def _ghost(self, text):
        b = QPushButton(text); b.setObjectName("ghost"); return b

    def _small_h(self, text):
        l = QLabel(text); l.setObjectName("cardTitle"); return l

    def _decl(self, n):
        n = abs(n) % 100
        if 11 <= n <= 14: return "баллов"
        n = n % 10
        if n == 1: return "балл"
        if 2 <= n <= 4: return "балла"
        return "баллов"


class ScreenshotsPage(QWidget):
    @staticmethod
    def _form_label(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("formLabel")
        return lbl

    def _compact_field_row(self, label: str, placeholder: str = "") -> tuple[QHBoxLayout, QLineEdit]:
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(self._form_label(label))
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        row.addWidget(edit, 1)
        return row, edit

    def _editor_branch_compact(
        self, badge: str, branch_id: str, name_ph: str, folder_ph: str
    ) -> tuple[QFrame, QLabel, QLineEdit, QLineEdit]:
        branch = QFrame()
        branch.setObjectName(branch_id)
        lay = QVBoxLayout(branch)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(4)
        badge_lbl = QLabel(badge)
        badge_lbl.setObjectName(
            "branchBadgeCity" if branch_id == "editorBranchCity" else "branchBadgeOther"
        )
        lay.addWidget(badge_lbl)
        name_row, tpl_edit = self._compact_field_row("Имя", name_ph)
        lay.addLayout(name_row)
        folder_row = QHBoxLayout()
        folder_row.setSpacing(6)
        folder_row.addWidget(self._form_label("Папка"))
        folder_edit = QLineEdit()
        folder_edit.setPlaceholderText(folder_ph)
        browse = QPushButton("…")
        browse.setObjectName("editorBrowse")
        browse.setFixedWidth(32)
        browse.setCursor(Qt.CursorShape.PointingHandCursor)
        browse.clicked.connect(lambda: self._browse_folder(folder_edit))
        folder_row.addWidget(folder_edit, 1)
        folder_row.addWidget(browse)
        lay.addLayout(folder_row)
        return branch, badge_lbl, tpl_edit, folder_edit

    def _build_type_editor(self, parent_layout: QVBoxLayout) -> None:
        self.edit_card = QFrame()
        self.edit_card.setObjectName("typeEditor")
        root = QVBoxLayout(self.edit_card)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        header = QHBoxLayout()
        title = QLabel("Редактор")
        title.setObjectName("editorTitle")
        header.addWidget(title)
        header.addStretch()
        close_btn = QPushButton("✕")
        close_btn.setObjectName("editorClose")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self._clear_editor)
        header.addWidget(close_btn)
        root.addLayout(header)

        top = QHBoxLayout()
        top.setSpacing(8)
        name_col = QVBoxLayout()
        name_col.setSpacing(2)
        name_col.addWidget(self._form_label("Название"))
        self.edit_name = QLineEdit()
        self.edit_name.setPlaceholderText("Таблетки")
        name_col.addWidget(self.edit_name)
        top.addLayout(name_col, 2)
        hk_col = QVBoxLayout()
        hk_col.setSpacing(2)
        hk_col.addWidget(self._form_label("Клавиша"))
        hk_row = QHBoxLayout()
        hk_row.setSpacing(4)
        self.edit_hotkey = HotkeyEdit()
        self.edit_hotkey.setFixedWidth(88)
        bind_btn = QPushButton("⌨")
        bind_btn.setObjectName("editorBrowse")
        bind_btn.setFixedWidth(32)
        bind_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        bind_btn.clicked.connect(self._bind_hotkey)
        hk_row.addWidget(self.edit_hotkey)
        hk_row.addWidget(bind_btn)
        hk_col.addLayout(hk_row)
        top.addLayout(hk_col, 0)
        root.addLayout(top)

        self.single_fields_widget = QWidget()
        single_lay = QVBoxLayout(self.single_fields_widget)
        single_lay.setContentsMargins(0, 0, 0, 0)
        single_lay.setSpacing(4)
        tpl_row, self.edit_template = self._compact_field_row("Имя файла", "пмп город")
        single_lay.addLayout(tpl_row)
        fold_row = QHBoxLayout()
        fold_row.setSpacing(6)
        self.folder_label = self._form_label("Папка")
        fold_row.addWidget(self.folder_label)
        self.edit_folder = QLineEdit()
        self.edit_folder.setPlaceholderText("Путь...")
        browse_btn = QPushButton("…")
        browse_btn.setObjectName("editorBrowse")
        browse_btn.setFixedWidth(32)
        browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        browse_btn.clicked.connect(lambda: self._browse_folder(self.edit_folder))
        fold_row.addWidget(self.edit_folder, 1)
        fold_row.addWidget(browse_btn)
        single_lay.addLayout(fold_row)
        # Поле постфикса после 22:00 (для ПМП)
        night_suffix_row = QHBoxLayout()
        night_suffix_row.setSpacing(6)
        self.night_suffix_label = self._form_label("Постфикс после 22:00")
        night_suffix_row.addWidget(self.night_suffix_label)
        self.edit_night_suffix = QLineEdit()
        self.edit_night_suffix.setObjectName("editorInput")
        self.edit_night_suffix.setPlaceholderText("После 22")
        self.edit_night_suffix.setFixedWidth(120)
        night_suffix_row.addWidget(self.edit_night_suffix)
        night_suffix_row.addStretch()
        single_lay.addLayout(night_suffix_row)
        self.night_suffix_row = night_suffix_row
        self._update_night_suffix_visibility()
        root.addWidget(self.single_fields_widget)

        self.area_branches_widget = QWidget()
        area_lay = QHBoxLayout(self.area_branches_widget)
        area_lay.setContentsMargins(0, 0, 0, 0)
        area_lay.setSpacing(6)
        for badge, branch_id, mode_key, name_ph, folder_ph in (
            ("Город", "editorBranchCity", "city", "таблетка", "папка"),
            ("Сендик/Палето", "editorBranchOther", "other", "таблетка", "папка"),
        ):
            branch, badge_lbl, tpl_edit, folder_edit = self._editor_branch_compact(
                badge, branch_id, name_ph, folder_ph
            )
            setattr(self, f"edit_template_{mode_key}", tpl_edit)
            setattr(self, f"edit_folder_{mode_key}", folder_edit)
            setattr(self, f"edit_badge_{mode_key}", badge_lbl)
            area_lay.addWidget(branch, 1)
        self.area_branches_widget.hide()
        root.addWidget(self.area_branches_widget)

        footer = QHBoxLayout()
        footer.setSpacing(6)
        footer.addStretch()
        cancel_btn = QPushButton("Отмена")
        cancel_btn.setObjectName("editorCancel")
        cancel_btn.clicked.connect(self._clear_editor)
        save_btn = QPushButton("Сохранить")
        save_btn.setObjectName("editorSave")
        save_btn.clicked.connect(self._save_type)
        footer.addWidget(cancel_btn)
        footer.addWidget(save_btn)
        root.addLayout(footer)

        self.edit_card.hide()
        parent_layout.addWidget(self.edit_card)

    def __init__(self, data, save_cb, bind_hotkey_cb=None):
        super().__init__()
        self.data = data
        self.save_cb = save_cb
        self.bind_hotkey_cb = bind_hotkey_cb
        self.editing_idx = None
        self._last_click_x = 0
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        f, l = card()
        head = QHBoxLayout()
        col = QVBoxLayout()
        t = QLabel("Скриншоты")
        t.setObjectName("sectionTitle")
        s = QLabel("Настройка сохранения скриншотов и горячих клавиш")
        s.setObjectName("sectionSubtitle")
        col.addWidget(t)
        col.addWidget(s)
        head.addLayout(col)
        head.addStretch()
        add_btn = QPushButton("+  Добавить тип")
        add_btn.setObjectName("primary")
        add_btn.clicked.connect(self._add_type)
        btn_row2 = QHBoxLayout()
        btn_row2.setSpacing(6)
        self.open_folder_btn = QPushButton("📁  Открыть папку")
        self.open_folder_btn.setObjectName("ghost")
        self.open_folder_btn.clicked.connect(self._open_selected_folder)
        self.edit_btn = QPushButton("✏️  Редактировать")
        self.edit_btn.setObjectName("ghost")
        self.edit_btn.clicked.connect(self._edit_selected)
        self.delete_btn = QPushButton("🗑️  Удалить")
        self.delete_btn.setObjectName("danger")
        self.delete_btn.clicked.connect(self._delete_selected)
        up_btn = QPushButton("▲")
        up_btn.setObjectName("ghost")
        up_btn.setFixedWidth(32)
        up_btn.setToolTip("Вверх")
        up_btn.clicked.connect(self._move_type_up)
        down_btn = QPushButton("▼")
        down_btn.setObjectName("ghost")
        down_btn.setFixedWidth(32)
        down_btn.setToolTip("Вниз")
        down_btn.clicked.connect(self._move_type_down)
        btn_row2.addWidget(add_btn)
        btn_row2.addWidget(self.open_folder_btn)
        btn_row2.addWidget(self.edit_btn)
        btn_row2.addWidget(self.delete_btn)
        btn_row2.addWidget(up_btn)
        btn_row2.addWidget(down_btn)
        btn_row2.addStretch()
        head.addLayout(btn_row2)
        l.addLayout(head)

        self.table = QTableWidget(0, 3)
        self.table.setObjectName("screenshotsTable")
        self.table.setHorizontalHeaderLabels([
            "ТИП СКРИНШОТА", "ПАПКИ СОХРАНЕНИЯ", "КЛАВИША",
        ])
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.cellClicked.connect(self._on_cell_click)
        self.table.cellDoubleClicked.connect(self._on_cell_double_click)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        l.addWidget(self.table)
        self._fill_table()

        self._build_type_editor(l)

        info = QLabel(
            "Город/Сендик / Палето — переключатет папку сохранения "
            "«Открыть папку скриншота можно двойным кликом по нужной строчке.»"
        )
        info.setObjectName("muted")
        l.addWidget(info)

        root.addWidget(f)

    def _title(self, text):
        l = QLabel(text)
        l.setObjectName("cardTitle")
        return l

    def _muted(self, text):
        l = QLabel(text)
        l.setObjectName("muted")
        return l

    def _fill_table(self):
        types = self.data["screenshot_types"]
        self.table.setRowCount(len(types))
        for i, st in enumerate(types):
            self.table.setRowHeight(i, 34)
            self.table.setItem(i, 0, QTableWidgetItem(st["name"]))
            mode = storage.get_screenshot_location_mode(self.data, st)
            folder_txt, folder_tip = self._format_folders(st, mode)
            folder_item = QTableWidgetItem(folder_txt)
            folder_item.setToolTip(folder_tip)
            self.table.setItem(i, 1, folder_item)
            hk = QTableWidgetItem(st.get("hotkey", ""))
            hk.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 2, hk)

    def _template_for_mode(self, st, mode_key):
        area_templates = st.get("area_filename_templates") or {}
        if area_templates.get(mode_key):
            return area_templates[mode_key]
        if st.get("area_keys"):
            return st.get("filename_template", "")
        return st.get("filename_template", "")

    def _format_templates(self, st, location_mode="city"):
        if st.get("area_keys"):
            lines = []
            tips = []
            for label, key_mode in (("Город", "city"), ("Сендик/Палето", "other")):
                tpl = self._template_for_mode(st, key_mode)
                if not tpl:
                    continue
                marker = " → " if key_mode == location_mode else ": "
                lines.append(f"{label}{marker}{tpl}")
                tips.append(f"{label}: {tpl}")
            if lines:
                return " · ".join(lines), "\n".join(tips)
        tpl = st.get("filename_template", "")
        return tpl, tpl

    def _folder_path_for_mode(self, st, mode_key):
        area_folders = st.get("area_folders") or {}
        if area_folders.get(mode_key):
            return Path(area_folders[mode_key])
        area_keys = st.get("area_keys") or {}
        sk = area_keys.get(mode_key)
        if sk:
            default = storage.default_folder_path(sk)
            if default:
                return default
        return None

    def _format_folders(self, st, location_mode="city"):
        area_keys = st.get("area_keys") or {}
        if area_keys:
            lines = []
            tips = []
            for label, key_mode in (("Город", "city"), ("Сендик/Палето", "other")):
                path = self._folder_path_for_mode(st, key_mode)
                if not path:
                    continue
                short = f"{path.parent.name} / {path.name}" if path.parent.name else path.name
                marker = " → " if key_mode == location_mode else ": "
                lines.append(f"{label}{marker}{short}")
                tips.append(f"{label}: {path}")
            if lines:
                return " · ".join(lines), "\n".join(tips)
        storage_key = st.get("storage_key")
        if storage_key:
            folders = st.get("folders") or []
            if folders:
                path = Path(folders[0])
            else:
                default = storage.default_folder_path(storage_key)
                path = default if default else None
            if path:
                short = path.name
                return short, str(path)
        folders = st.get("folders", [])
        if not folders:
            return "Папки не настроены", ""
        names = []
        for folder in folders:
            path = Path(folder)
            parent = path.parent.name
            name = path.name
            names.append(f"{parent} / {name}" if parent else name)
        joined = ", ".join(names)
        return joined, "\n".join(folders)

    def _on_cell_click(self, row, col):
        """Клик по строке — выбираем её для кнопок ✏️ и 🗑️."""
        self.editing_idx = row

    def _on_selection_changed(self):
        rows = self.table.selectionModel().selectedRows()
        if rows:
            self.editing_idx = rows[0].row()

    def _on_cell_double_click(self, row, col):
        self.editing_idx = row
        if col == 1:
            self._open_selected_folder()

    def _resolve_folder_for_type(self, st: dict) -> Path | None:
        mode = storage.get_screenshot_location_mode(self.data, st)
        folder, _, _ = storage.resolve_screenshot_folder(st, mode)
        if folder is not None:
            return Path(folder)
        if st.get("area_keys"):
            path = self._folder_path_for_mode(st, mode)
            if path:
                return path
        folders = st.get("folders") or []
        if folders:
            return Path(folders[0])
        return None

    def _toast(self, title: str, subtitle: str, folder: str = "", *, warn: bool = False):
        win = self.window()
        if hasattr(win, "show_toast"):
            win.show_toast(title, subtitle, folder, warn=warn)
        else:
            QMessageBox.information(self, title, subtitle)

    def _open_selected_folder(self):
        if self.editing_idx is None:
            self._toast(
                "Выберите тип скриншота",
                "Сначала выберите строку в таблице",
                warn=True,
            )
            return
        types = self.data.get("screenshot_types", [])
        if self.editing_idx >= len(types):
            return
        st = types[self.editing_idx]
        folder = self._resolve_folder_for_type(st)
        if folder is None:
            QMessageBox.warning(
                self, "Папка",
                f"Для «{st['name']}» не настроена папка сохранения.\n"
                "Укажите путь в редакторе (✏️ Редактировать).",
            )
            return
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, "Папка", f"Не удалось создать папку:\n{folder}\n\n{e}")
            return
        opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder.resolve())))
        if not opened:
            QMessageBox.warning(self, "Папка", f"Не удалось открыть папку:\n{folder}")

    def _edit_selected(self):
        """Кнопка ✏️ Редактировать — открыть редактор для выбранной строки."""
        if self.editing_idx is None:
            self._toast(
                "Выберите тип скриншота",
                "Сначала выберите строку в таблице",
                warn=True,
            )
            return
        types = self.data["screenshot_types"]
        if self.editing_idx >= len(types):
            return
        st = types[self.editing_idx]
        name_lower = (st.get("name") or "").lower()
        if "мед" in name_lower and "справк" in name_lower:
            self.edit_badge_city.setText("Город/Сендик")
            self.edit_badge_other.setText("Палето")
        else:
            self.edit_badge_city.setText("Город")
            self.edit_badge_other.setText("Сендик/Палето")
        self.edit_name.setText(st["name"])
        area_folders = st.get("area_folders") or {}
        area_templates = st.get("area_filename_templates") or {}
        if st.get("area_keys"):
            self.single_fields_widget.hide()
            self.area_branches_widget.show()
            for mode_key in ("city", "other"):
                getattr(self, f"edit_template_{mode_key}").setText(
                    area_templates.get(mode_key)
                    or self._template_for_mode(st, mode_key)
                    or st.get("filename_template", "")
                )
                path = self._folder_path_for_mode(st, mode_key)
                getattr(self, f"edit_folder_{mode_key}").setText(
                    str(path) if path else area_folders.get(mode_key, "")
                )
        else:
            self.area_branches_widget.hide()
            self.single_fields_widget.show()
            self.edit_template.setText(st.get("filename_template", ""))
            mode = storage.get_screenshot_location_mode(self.data, st)
            folder, _, _ = storage.resolve_screenshot_folder(st, mode)
            folders = st.get("folders", [])
            if folders:
                self.edit_folder.setText(folders[0])
            elif folder:
                self.edit_folder.setText(str(folder))
            else:
                self.edit_folder.clear()
            # Загружаем night_suffix для ПМП
            name_lower = (st.get("name") or "").lower()
            if "пмп" in name_lower:
                self.edit_night_suffix.setText(st.get("night_suffix", ""))
            else:
                self.edit_night_suffix.clear()
        self.edit_hotkey.setText(st.get("hotkey", ""))
        self.edit_card.show()
        self.edit_card.raise_()

    def _delete_selected(self):
        """Кнопка 🗑️ Удалить — удалить выбранную строку с подтверждением."""
        if self.editing_idx is None:
            self._toast(
                "Выберите тип скриншота",
                "Сначала выберите строку в таблице",
                warn=True,
            )
            return
        types = self.data["screenshot_types"]
        if self.editing_idx >= len(types):
            return
        reply = QMessageBox.question(self, "Подтверждение",
            f"Удалить тип '{types[self.editing_idx]['name']}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            del types[self.editing_idx]
            self.editing_idx = None
            self.save_cb()
            self._fill_table()

    def mousePressEvent(self, event):
        """Запоминаем X при клике (в координатах viewport таблицы), 
           а если клик вне edit_card — закрываем редактор."""
        # Конвертируем координаты страницы в координаты viewport таблицы
        viewport_pt = self.table.viewport().mapFrom(self, event.position().toPoint())
        self._last_click_x = viewport_pt.x()
        super().mousePressEvent(event)
        if hasattr(self, 'edit_card') and self.edit_card.isVisible():
            if not self.edit_card.geometry().contains(event.position().toPoint()):
                self._clear_editor()

    def _add_type(self):
        """Добавляет новый пустой тип и открывает его в редакторе."""
        new_type = {
            "id": f"custom_{len(self.data['screenshot_types'])}",
            "name": "Новый тип",
            "folders": [],
            "filename_template": "{{name}} {{number}}",
            "hotkey": "F12",
            "counter": 0,
        }
        self.data["screenshot_types"].append(new_type)
        self._fill_table()
        # Открываем последнюю строку в редакторе
        self.editing_idx = len(self.data["screenshot_types"]) - 1
        self.edit_name.setText("Новый тип")
        self.edit_template.setText("{{name}}")
        self.edit_template_city.clear()
        self.edit_template_other.clear()
        self.edit_folder.clear()
        self.edit_folder_city.clear()
        self.edit_folder_other.clear()
        self.single_fields_widget.show()
        self.area_branches_widget.hide()
        self.edit_hotkey.setText("F12")
        self.edit_card.show()

    def _update_night_suffix_visibility(self):
        """Показывает поле постфикса для ПМП, скрывает для остальных."""
        if self.editing_idx is None:
            return
        types = self.data.get("screenshot_types", [])
        if self.editing_idx >= len(types):
            return
        st = types[self.editing_idx]
        name = (st.get("name") or "").lower()
        is_pmp = "пмп" in name
        self.night_suffix_row.setVisible(is_pmp)

    def _save_type(self):
        """Сохраняет изменения текущего типа."""
        if self.editing_idx is None:
            QMessageBox.information(self, "Инфо", "Выберите или добавьте тип для редактирования")
            return
        idx = self.editing_idx
        types = self.data["screenshot_types"]
        if idx >= len(types):
            return
        name = self.edit_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Ошибка", "Введите название типа")
            return
        types[idx]["name"] = name
        if types[idx].get("area_keys"):
            area_templates = {}
            for mode_key in ("city", "other"):
                edit = getattr(self, f"edit_template_{mode_key}")
                tpl = edit.text().strip()
                if tpl:
                    area_templates[mode_key] = tpl
            types[idx]["area_filename_templates"] = area_templates
            if area_templates.get("city"):
                types[idx]["filename_template"] = area_templates["city"]
            area_folders = {}
            for mode_key in ("city", "other"):
                edit = getattr(self, f"edit_folder_{mode_key}")
                path = edit.text().strip()
                if path:
                    area_folders[mode_key] = path
            types[idx]["area_folders"] = area_folders
        else:
            types[idx]["filename_template"] = self.edit_template.text().strip() or "{{name}}"
            folder_text = self.edit_folder.text().strip()
            types[idx]["folders"] = [folder_text] if folder_text else []
            types[idx]["night_suffix"] = self.edit_night_suffix.text().strip()
        types[idx]["hotkey"] = self.edit_hotkey.text().strip() or "F12"
        self.save_cb()
        self._fill_table()
        self._clear_editor()

    def _delete_type(self):
        """Удаляет выбранный тип."""
        if self.editing_idx is None:
            QMessageBox.information(self, "Инфо", "Выберите тип для удаления")
            return
        idx = self.editing_idx
        types = self.data["screenshot_types"]
        if idx >= len(types):
            return
        reply = QMessageBox.question(
            self, "Подтверждение",
            f"Удалить тип '{types[idx]['name']}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            del types[idx]
            self.save_cb()
            self._fill_table()
            self._clear_editor()

    def _move_type_up(self):
        """Переместить выбранный тип вверх."""
        if self.editing_idx is None or self.editing_idx <= 0:
            return
        types = self.data["screenshot_types"]
        idx = self.editing_idx
        types[idx], types[idx - 1] = types[idx - 1], types[idx]
        self.editing_idx = idx - 1
        self.save_cb()
        self._fill_table()
        self.table.selectRow(self.editing_idx)

    def _move_type_down(self):
        """Переместить выбранный тип вниз."""
        types = self.data["screenshot_types"]
        if self.editing_idx is None or self.editing_idx >= len(types) - 1:
            return
        idx = self.editing_idx
        types[idx], types[idx + 1] = types[idx + 1], types[idx]
        self.editing_idx = idx + 1
        self.save_cb()
        self._fill_table()
        self.table.selectRow(self.editing_idx)

    def _browse_folder(self, target_edit: QLineEdit):
        """Выбор папки через диалог."""
        from PyQt6.QtWidgets import QFileDialog
        folder = QFileDialog.getExistingDirectory(self, "Выберите папку для скриншотов")
        if folder:
            target_edit.setText(folder)

    def _bind_hotkey(self):
        if self.bind_hotkey_cb is None:
            self.edit_hotkey.start_binding()
            return
        hotkey = self.bind_hotkey_cb(self.edit_hotkey.text().strip())
        if hotkey is not None:
            self.edit_hotkey.setText(hotkey)

    def _clear_editor(self):
        """Очищает форму редактора."""
        self.editing_idx = None
        self.edit_name.clear()
        self.edit_template.clear()
        self.edit_template_city.clear()
        self.edit_template_other.clear()
        self.edit_folder.clear()
        self.edit_folder_city.clear()
        self.edit_folder_other.clear()
        self.single_fields_widget.show()
        self.area_branches_widget.hide()
        self.edit_hotkey.clear()
        self.edit_card.hide()


# ─── MainWindow ──────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("EMS Assistant")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setFixedSize(1500, 860)
        self._drag_pos = None
        self.data = storage.load_data()
        self.hotkeys_paused = False
        self._last_hotkey_time = {}
        self.hotkey_bridge = HotkeyBridge(self)
        self.hotkey_bridge.triggered.connect(self.take_screenshot_for_type)
        self.toast = None

        # ── Глобальный менеджер toast-уведомлений ──
        self.toast_manager = ToastManager.instance()
        self.toast_manager.load_config(self.data)

        self.hotkey_registry = HotkeyRegistry()
        self.hotkey_registry.start()

        # Store callback IDs instead of callback references for proper unregistration
        self._binder_callback_ids: list[tuple[str, int]] = []  # (hotkey, callback_id)
        self._screenshot_callback_ids: list[tuple[str, int]] = []  # (hotkey, callback_id)

        # Reset key state when window focus changes (prevents stuck keys after alt-tab)
        self._focus_timer = QTimer(self)
        self._focus_timer.setSingleShot(True)
        self._focus_timer.timeout.connect(self.hotkey_registry.reset_key_state)
        self._focus_timer.setInterval(500)

        # Periodic hook health check (re-register if hook was killed by UAC/sleep/etc.)
        self._hook_health_timer = QTimer(self)
        self._hook_health_timer.timeout.connect(self._check_hook_health)
        self._hook_health_timer.setInterval(30000)
        self._hook_health_timer.start()

        # ── UI Setup ──
        self.stack = QStackedWidget()
        self.stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.home_page = HomePage(self.data, self.refresh_all)
        self.shots_page = ScreenshotsPage(self.data, self.save, self.open_hotkey_bind_dialog)
        self.binders_page = BinderPage(self.data, self.save, self.open_hotkey_bind_dialog)
        self.logs_page = LogsPage(self.data)
        self.stats_page = StatsPage(self.data)
        self.overlay_window = OverlayWindow()
        overlay_enabled = self.data["settings"].get("overlay_enabled", False)
        self.overlay_window.set_enabled(overlay_enabled)
        self.bot_settings_page = BotSettingsPage(
            self.data, self.save,
            overlay_window=self.overlay_window,
            binder_page=self.binders_page,
        )
        self.toast_settings_page = ToastSettingsPage(
            self.toast_manager,
            save_cb=self.save,
        )
        self.binders_page.hotkeys_changed.connect(self._sync_binder_overlay)
        for w in [
            self.home_page,
            self.shots_page,
            self.binders_page,
            self.logs_page,
            self.stats_page,
            self.bot_settings_page,
            self.toast_settings_page,
        ]:
            self.stack.addWidget(w)

        self.binders_page.hotkeys_changed.connect(self.register_binder_shortcuts)

        central = QWidget()
        central.setObjectName("root")
        self.setCentralWidget(central)
        main = QVBoxLayout(central)
        main.setContentsMargins(24, 24, 24, 24)
        main.setSpacing(12)

        self.topbar = TopBar()
        self.topbar.on_status_changed = self.on_system_status_changed
        saved_active = self.data.get("system_active", True)
        if not saved_active:
            self.topbar.system_active = True
            self.topbar.toggle_system()
        main.addWidget(self.topbar)

        body = QHBoxLayout()
        body.setSpacing(12)
        self.sidebar = Sidebar(self.on_nav)
        body.addWidget(self.sidebar)
        body.addWidget(self.stack, 1)
        main.addLayout(body, 1)

        self.sidebar.select("home")
        self.register_screenshot_shortcuts()
        self.register_binder_shortcuts()

    # ─── Window event filter ────────────────────────────────────────

    def eventFilter(self, obj, event):
        """Detect focus changes and reset key state after alt-tab."""
        if event.type() == QEvent.Type.WindowDeactivate:
            self._focus_timer.start()
        return super().eventFilter(obj, event)

    # ─── System status ──────────────────────────────────────────────

    def on_system_status_changed(self, active):
        self.data["system_active"] = active
        storage.save_data(self.data)

    def on_location_mode_changed(self, _mode=None):
        self.refresh_all(_mode)

    def on_nav(self, key):
        idx = {"home": 0, "screenshots": 1, "binders": 2, "logs": 3, "stats": 4, "bot_settings": 5, "toast_settings": 6}[key]
        self.stack.setCurrentIndex(idx)
        if key == "home":
            self.home_page.refresh()
        if key == "logs":
            self.logs_page.refresh()
        if key == "stats":
            self.stats_page.refresh()

    def save(self):
        self.toast_manager.save_config(self.data)
        storage.save_data(self.data)
        self.register_screenshot_shortcuts()

    def _sync_binder_overlay(self):
        if hasattr(self, 'bot_settings_page') and self.bot_settings_page:
            self.bot_settings_page._sync_binds_from_binder()

    def refresh_all(self, _mode=None):
        self.save()
        self.home_page.refresh()
        self.stats_page.refresh()
        self.shots_page._fill_table()
        self.logs_page.refresh()

    def _check_hook_health(self):
        """Periodic check that keyboard hook is still alive."""
        if not self.hotkey_registry.rehook_if_needed():
            _log.warning("Keyboard hook re-registration failed!")

    # ─── Hotkey registration ────────────────────────────────────────

    def _all_screenshot_hotkeys(self) -> set[str]:
        """Returns normalized set of screenshot hotkeys."""
        seen = set()
        for st in self.data.get("screenshot_types", []):
            hk = st.get("hotkey", "").strip()
            if hk and not hk.endswith("..."):
                seen.add(HotkeyRegistry.normalize_hotkey_str(hk))
        return seen

    def _validate_binder_data(self, binder: dict) -> list[str]:
        issues = []
        if not binder.get("name"):
            issues.append("Binder has no name")
        hk = binder.get("hotkey", "").strip()
        if hk:
            if HotkeyRegistry.normalize_hotkey_str(hk) == "":
                issues.append(f"Binder '{binder.get('name')}' has invalid hotkey: {hk}")
            delay = binder.get("delay", 300)
            if not isinstance(delay, (int, float)) or delay < 0:
                issues.append(f"Binder '{binder.get('name')}' has invalid delay: {delay}")
        return issues

    def register_binder_shortcuts(self):
        self.unregister_binder_shortcuts()
        screenshot_set = self._all_screenshot_hotkeys()
        seen = set()
        for hotkey, idx in self.binders_page.get_all_binders_with_hotkeys():
            if not hotkey:
                continue
            normalized = HotkeyRegistry.normalize_hotkey_str(hotkey)
            if normalized in screenshot_set:
                _log.warning("Binder hotkey conflicts with screenshot, skipped: %s", hotkey)
                continue
            if normalized in seen:
                _log.warning("Duplicate binder hotkey skipped: %s", hotkey)
                continue
            seen.add(normalized)
            cb = lambda i=idx: self._binder_hotkey_triggered(i)
            callback_id = self.hotkey_registry.register(hotkey, cb)
            if callback_id is not None:
                self._binder_callback_ids.append((hotkey, callback_id))
                _log.info("Registered binder hotkey: %s (id=%d, idx=%d)", hotkey, callback_id, idx)
            else:
                _log.warning("Failed to register binder hotkey %s", hotkey)

    def unregister_binder_shortcuts(self):
        for hotkey, callback_id in list(getattr(self, '_binder_callback_ids', [])):
            self.hotkey_registry.unregister(hotkey, callback_id)
        self._binder_callback_ids.clear()

    def _binder_hotkey_triggered(self, idx: int):
        if self.hotkeys_paused:
            _log.debug("Binder hotkey ignored (paused), idx=%s", idx)
            return
        now = time.time()
        hotkey_tag = f"binder_{idx}"
        if hotkey_tag in self._last_hotkey_time:
            if now - self._last_hotkey_time[hotkey_tag] < 0.5:
                _log.debug("Binder hotkey cooldown for idx=%s", idx)
                return
        # Cap _last_hotkey_time to prevent memory leak
        if len(self._last_hotkey_time) > 100:
            cutoff = now - 60.0
            self._last_hotkey_time = {k: v for k, v in self._last_hotkey_time.items() if v > cutoff}
        self._last_hotkey_time[hotkey_tag] = now
        self.binders_page._run_binder_by_index(idx)

    def register_screenshot_shortcuts(self):
        self.unregister_screenshot_shortcuts()
        seen = set()
        for index, screenshot_type in enumerate(self.data.get("screenshot_types", [])):
            hotkey = screenshot_type.get("hotkey", "").strip()
            if not hotkey or hotkey.endswith("..."):
                continue
            normalized = HotkeyRegistry.normalize_hotkey_str(hotkey)
            if normalized in seen:
                _log.warning("Duplicate screenshot hotkey skipped: %s", hotkey)
                continue
            seen.add(normalized)
            cb = lambda idx=index: self._global_hotkey_triggered(idx)
            callback_id = self.hotkey_registry.register(hotkey, cb)
            if callback_id is not None:
                self._screenshot_callback_ids.append((hotkey, callback_id))
                _log.info("Registered screenshot hotkey: %s (id=%d, idx=%d)", hotkey, callback_id, index)
            else:
                _log.warning("Failed to register screenshot hotkey %s", hotkey)

    def unregister_screenshot_shortcuts(self):
        for hotkey, callback_id in list(getattr(self, '_screenshot_callback_ids', [])):
            self.hotkey_registry.unregister(hotkey, callback_id)
        self._screenshot_callback_ids.clear()

    def _global_hotkey_triggered(self, index):
        if self.hotkeys_paused:
            return
        if not hotkey_debouncer.can_fire(f"screenshot_{index}"):
            _log.debug("Screenshot hotkey debounced for index=%s", index)
            return
        self.hotkey_bridge.triggered.emit(index)

    def open_hotkey_bind_dialog(self, current_hotkey):
        self.hotkeys_paused = True
        dialog = HotkeyBindDialog(current_hotkey, self)
        result = dialog.exec()
        self.hotkeys_paused = False
        if result == QDialog.DialogCode.Accepted:
            return dialog.hotkey
        return None

    # ─── Screenshot ─────────────────────────────────────────────────

    def take_screenshot_for_type(self, index):
        if not self.data.get("system_active", True):
            return
        types = self.data.get("screenshot_types", [])
        if index >= len(types):
            return
        screenshot_type = types[index]
        location_mode = storage.get_screenshot_location_mode(self.data, screenshot_type)
        if storage.is_night() and screenshot_type.get("night_folder"):
            folder = Path(screenshot_type["night_folder"])
            storage_key = None
            cfg = None
        else:
            folder, storage_key, cfg = storage.resolve_screenshot_folder(
                screenshot_type, location_mode
            )
            if folder is None:
                QMessageBox.warning(
                    self, "Скриншот",
                    f"Для типа '{screenshot_type['name']}' не настроена папка",
                )
                return

        folder.mkdir(parents=True, exist_ok=True)
        template = storage.resolve_filename_template(screenshot_type, location_mode)
        base_name = storage.base_name_from_template(template, screenshot_type["name"])

        # Добавляем постфикс если ночь и он указан
        if storage.is_night():
            suffix = (screenshot_type.get("night_suffix") or "").strip()
            if suffix:
                base_name = f"{base_name} {suffix}".strip()

        def render_filename(n: int) -> str:
            return f"{base_name} ({n}).png"

        import re
        pattern = re.compile(
            rf"^{re.escape(base_name)}\s*\((\d+)\)\.png$",
            re.IGNORECASE,
        )
        existing_numbers = set()
        for f in folder.glob("*.png"):
            m = pattern.match(f.name)
            if m:
                try:
                    existing_numbers.add(int(m.group(1)))
                except Exception:
                    pass

        n = 1
        while n in existing_numbers:
            n += 1

        number = max(n, 1)
        screenshot_type["counter"] = number
        path = folder / render_filename(number)
        screen = QApplication.primaryScreen()
        if screen is None:
            QMessageBox.warning(self, "Скриншот", "Не удалось получить экран для скриншота")
            return
        pixmap = screen.grabWindow(0)
        if not pixmap.save(str(path), "PNG"):
            QMessageBox.warning(self, "Скриншот", "Не удалось сохранить скриншот")
            return
        QTimer.singleShot(
            0,
            lambda idx=index, p=path, sk=storage_key, st=screenshot_type, lm=location_mode:
                self._on_screenshot_saved(idx, p, sk, st, lm),
        )

    def _on_screenshot_saved(self, index, path, storage_key, screenshot_type, location_mode):
        rule = storage.rule_for_storage_key(self.data, storage_key) if storage_key else None
        if rule:
            storage.add_log(
                self.data,
                rule["name"],
                rule["points"],
                icon=screenshot_type.get("icon", "📷"),
                rule_id=rule["id"],
            )
        else:
            storage.save_data(self.data)
        self.shots_page._fill_table()
        self.home_page.refresh()
        self.stats_page.refresh()
        self.logs_page.refresh()
        area_label = "Город" if location_mode == "city" else "Сендик/Палето"
        subtitle = screenshot_type["name"]
        if screenshot_type.get("area_keys"):
            subtitle = f"{subtitle} · {area_label}"
        self.show_toast("Скриншот сохранён", f"{subtitle} · {path.name}", str(path.parent))

    def show_toast(self, title, subtitle, folder="", *, warn=False):
        toast_type = "warning" if warn else "success"
        message = subtitle
        if folder:
            from pathlib import Path as _P
            message = f"{subtitle} · 📁 {_P(folder).name}"
        self.toast_manager.show_toast(
            title=title,
            message=message,
            toast_type=toast_type,
        )

    # ─── Window drag ────────────────────────────────────────────────

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.pos().y() < 90:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)


# ─── Startup ─────────────────────────────────────────────────────────────

def _validate_on_startup() -> None:
    errors = []
    errors.extend(validate_paths())
    errors.extend(validate_assets())
    if errors:
        _log.warning("Startup validation issues: %s", errors)
        for err in errors:
            _log.warning("  - %s", err)


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)

    _validate_on_startup()

    def _quit_app(*_args):
        app.quit()

    signal.signal(signal.SIGINT, _quit_app)
    sig_timer = QTimer()
    sig_timer.timeout.connect(lambda: None)
    sig_timer.start(400)

    def _run_startup_diagnostics(registry):
        issues = registry.self_check()
        if issues:
            _log.warning("=== Hotkey Registry Self-Check Issues ===")
            for issue in issues:
                _log.warning("  • %s", issue)
            _log.warning("==========================================")
        else:
            _log.info("Hotkey Registry self-check: OK")

    win = MainWindow()
    _run_startup_diagnostics(win.hotkey_registry)
    win.show()
    code = app.exec()
    win.hotkey_registry.stop()
    storage.flush_delayed_save()
    sys.exit(code)


if __name__ == "__main__":
    main()
"""Modern BinderPage — управление биндерами с премиум UI."""
import json
import time
import random
import threading
import re
from pathlib import Path

import keyboard as _keyboard
from PyQt6.QtCore import (
    Qt, QTimer, QPropertyAnimation, QEasingCurve,
    QRect, pyqtSignal, QPoint, QSize,
)
from PyQt6.QtGui import (
    QFont, QColor, QPainter, QBrush, QPen,
    QDrag, QPixmap, QPalette, QKeySequence,
)
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QScrollArea, QLineEdit,
    QTextEdit, QCheckBox, QSplitter, QSizePolicy,
    QGraphicsDropShadowEffect, QInputDialog, QMessageBox,
    QFileDialog, QComboBox, QSlider, QListWidget,
    QListWidgetItem, QAbstractItemView, QDialog, QApplication,
)

# Modern dialogs from optimizer
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from optimizer import modern_msg, modern_confirm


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
            Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt,
            Qt.Key.Key_Meta, Qt.Key.Key_AltGr, Qt.Key.Key_NumLock,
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


# ─── Utility widgets ─────────────────────────────────────────────────

class DragHandle(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(24, 32)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#cbd5e1"), 2))
        cx, cy = self.width() // 2, self.height() // 2
        for offset in (-4, 0, 4):
            painter.drawEllipse(QPoint(cx - 4, cy + offset), 2, 2)
            painter.drawEllipse(QPoint(cx + 4, cy + offset), 2, 2)
        painter.end()


class BinderCard(QFrame):
    clicked = pyqtSignal(int)
    edit_clicked = pyqtSignal(int)
    delete_clicked = pyqtSignal(int)

    def __init__(self, index: int, binder_data: dict):
        super().__init__()
        self.index = index
        self.binder_data = binder_data
        self.setObjectName("binderCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(46)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 10, 4)
        layout.setSpacing(8)

        drag = DragHandle()
        layout.addWidget(drag)

        name = QLabel(binder_data.get("name", "Без названия"))
        name.setStyleSheet("font-size: 12px; font-weight: 600; color: #111827;")
        layout.addWidget(name, 1)

        hk = binder_data.get("hotkey", "")
        if hk:
            badge = QLabel(hk)
            badge.setStyleSheet(
                "background: #f3f4f6; border: 1px solid #e5e7eb; "
                "border-radius: 6px; padding: 2px 10px; "
                "font-size: 10px; font-weight: 700; color: #374151;"
            )
            layout.addWidget(badge)

        edit_btn = QPushButton("✏")
        edit_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; "
            "font-size: 14px; color: #3b82f6; padding: 2px; }"
            "QPushButton:hover { color: #2563eb; }"
        )
        edit_btn.setFixedSize(26, 26)
        edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        edit_btn.setToolTip("Редактировать")
        edit_btn.clicked.connect(lambda: self.edit_clicked.emit(self.index))
        layout.addWidget(edit_btn)

        del_btn = QPushButton("✕")
        del_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; font-size: 13px; color: #9ca3af; padding: 2px; }"
            "QPushButton:hover { color: #ef4444; }"
        )
        del_btn.setFixedSize(24, 24)
        del_btn.clicked.connect(lambda: self.delete_clicked.emit(self.index))
        layout.addWidget(del_btn)

    def mousePressEvent(self, event):
        self.clicked.emit(self.index)
        super().mousePressEvent(event)

    def set_selected(self, selected: bool):
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)


# ─── Message Card ─────────────────────────────────────────────────────

_MSG_STYLE_BASE = """
QFrame#_msgCard {
    background: #ffffff;
    border: 1px solid #eef2f7;
    border-radius: 8px;
}
QFrame#_msgCard:hover {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
}
"""
_BTN_ICON = """
QPushButton {
    background: transparent; border: none;
    font-size: 12px; color: #94a3b8;
    min-width: 22px; max-width: 22px;
    min-height: 22px; max-height: 22px;
    border-radius: 4px;
    padding: 0;
}
QPushButton:hover { background: #f1f5f9; }
"""
_BTN_DANGER = """
QPushButton {
    background: transparent; border: none;
    font-size: 12px; color: #94a3b8;
    min-width: 22px; max-width: 22px;
    min-height: 22px; max-height: 22px;
    border-radius: 4px;
    padding: 0;
}
QPushButton:hover { background: #fef2f2; color: #ef4444; }
"""

class MessageCard(QFrame):
    delete_requested = pyqtSignal(int)
    duplicate_requested = pyqtSignal(int)
    moved_up = pyqtSignal(int)
    moved_down = pyqtSignal(int)
    text_changed = pyqtSignal(int, str)

    def __init__(self, index: int, text: str, parent=None):
        super().__init__(parent)
        self._index = index
        self._editing = False
        self.setObjectName("_msgCard")
        self.setStyleSheet(_MSG_STYLE_BASE)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setFixedHeight(44)

        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(8, 4, 8, 4)
        self._lay.setSpacing(4)

        drag = QLabel("⠿")
        drag.setStyleSheet("font-size: 14px; color: #cbd5e1; min-width: 16px; background: transparent;")
        drag.setCursor(Qt.CursorShape.OpenHandCursor)
        self._lay.addWidget(drag)

        self._num = QLabel(f"#{index + 1}")
        self._num.setStyleSheet("font-size: 9px; font-weight: 700; color: #94a3b8; min-width: 20px; background: transparent;")
        self._lay.addWidget(self._num)

        self._label = _ClickLabel(text)
        self._label.setStyleSheet("font-size: 11px; color: #334155; padding: 2px 6px; background: #f8fafc; border-radius: 4px;")
        self._label.setWordWrap(True)
        self._label.clicked.connect(self._start_edit)
        self._lay.addWidget(self._label, 1)

        self._edit = QLineEdit(text)
        self._edit.setStyleSheet(
            "font-size: 11px; color: #334155; padding: 2px 6px; "
            "background: #ffffff; border: 1px solid #6366f1; border-radius: 4px;"
        )
        self._edit.hide()
        self._edit.returnPressed.connect(self._finish_edit)
        self._lay.addWidget(self._edit, 1)

        dup_btn = QPushButton("⧉")
        dup_btn.setStyleSheet(_BTN_ICON)
        dup_btn.setToolTip("Дублировать")
        dup_btn.clicked.connect(lambda: self.duplicate_requested.emit(self._index))
        self._lay.addWidget(dup_btn)

        up_btn = QPushButton("▲")
        up_btn.setStyleSheet(_BTN_ICON)
        up_btn.setToolTip("Вверх")
        up_btn.clicked.connect(lambda: self.moved_up.emit(self._index))
        self._lay.addWidget(up_btn)

        down_btn = QPushButton("▼")
        down_btn.setStyleSheet(_BTN_ICON)
        down_btn.setToolTip("Вниз")
        down_btn.clicked.connect(lambda: self.moved_down.emit(self._index))
        self._lay.addWidget(down_btn)

        del_btn = QPushButton("✕")
        del_btn.setStyleSheet(_BTN_DANGER)
        del_btn.setToolTip("Удалить")
        del_btn.clicked.connect(lambda: self.delete_requested.emit(self._index))
        self._lay.addWidget(del_btn)

    @property
    def index(self):
        return self._index

    def set_index(self, idx: int):
        self._index = idx
        self._num.setText(f"#{idx + 1}")

    def text(self) -> str:
        return self._label.text()

    def _start_edit(self):
        if self._editing:
            return
        self._editing = True
        self._edit.setText(self._label.text())
        self._label.hide()
        self._edit.show()
        self._edit.setFocus()
        self._edit.selectAll()

    def _finish_edit(self):
        new_text = self._edit.text().strip()
        if not new_text:
            new_text = self._label.text()
        self._label.setText(new_text)
        self._edit.hide()
        self._label.show()
        self._editing = False
        self.text_changed.emit(self._index, new_text)

    def keyPressEvent(self, event):
        if self._editing and event.key() == Qt.Key.Key_Escape:
            self._edit.hide()
            self._label.show()
            self._editing = False
        super().keyPressEvent(event)


class _ClickLabel(QLabel):
    """QLabel that emits clicked signal."""
    clicked = pyqtSignal()

    def __init__(self, text=""):
        super().__init__(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event):
        self.clicked.emit()
        super().mousePressEvent(event)


def card(layout_cls=QVBoxLayout, padding=14):
    from PyQt6.QtWidgets import QFrame, QVBoxLayout
    f = QFrame()
    f.setObjectName("card")
    lay = layout_cls(f)
    lay.setContentsMargins(padding, padding, padding, padding)
    lay.setSpacing(10)
    return f, lay


# ─── Keyboard helpers ─────────────────────────────────────────────────

def _has_cyrillic(text: str) -> bool:
    """Проверяет, есть ли в тексте кириллица."""
    return bool(re.search(r'[а-яА-ЯёЁ]', text))


def _safe_press(key: str):
    """Нажимает клавишу с гарантией, что сначала отпущена."""
    try:
        _keyboard.release(key)
    except Exception:
        pass
    time.sleep(0.001)
    _keyboard.press(key)


def _safe_release(key: str):
    """Безопасно отпускает клавишу."""
    try:
        _keyboard.release(key)
    except Exception:
        pass


def _safe_press_release(key: str):
    """Быстрое нажатие-отпускание клавиши."""
    try:
        _keyboard.press(key)
        _keyboard.release(key)
    except Exception:
        pass


def _release_modifier_keys():
    """Гарантированно отпускает клавиши-модификаторы."""
    for k in ['ctrl', 'alt', 'shift', 'win', 'alt gr', 't', 'enter', 'return',
              'v', 'c', 'x', 'z', 'a', 'y', 'esc', 'tab',
              'space', 'backspace', 'delete', 'up', 'down', 'left', 'right',
              'home', 'end', 'page up', 'page down']:
        try:
            _keyboard.release(k)
        except Exception:
            pass


def _release_hotkey_keys(hotkey: str):
    try:
        parts = hotkey.lower().split('+')
        for key in reversed(parts):
            key = key.strip()
            if key.startswith('num'):
                key = key.replace('num', 'num ')
            try:
                _keyboard.release(key)
            except Exception:
                pass
    except Exception:
        pass


def _type_text(text: str):
    """Максимально быстрая вставка текста через Ctrl+V (для кириллицы)
    или keyboard.write (для латиницы)."""
    if not text:
        return
    if _has_cyrillic(text):
        import pyperclip
        pyperclip.copy(text)
        try:
            _keyboard.press('ctrl')
            _keyboard.press('v')
            _keyboard.release('v')
            _keyboard.release('ctrl')
        except Exception:
            try:
                _keyboard.release('ctrl')
            except Exception:
                pass
            try:
                _keyboard.release('v')
            except Exception:
                pass
    else:
        _keyboard.write(text, delay=0)


# ─── BinderPage ──────────────────────────────────────────────────────

class BinderPage(QWidget):
    _toast_signal = pyqtSignal(str, str, bool)
    hotkeys_changed = pyqtSignal()

    def __init__(self, data: dict, save_cb, open_hotkey_dialog_cb=None):
        super().__init__()
        self.data = data
        self.save_cb = save_cb
        self.open_hotkey_dialog_cb = open_hotkey_dialog_cb

        self._selected_binder_index = None
        self._binder_data = self._ensure_binder_data()
        self._active_profile = self._binder_data.get("active_profile", "default")
        if self._active_profile not in self._binder_data.get("profiles", {}):
            self._active_profile = "default"

        self._toast_signal.connect(self._show_toast)
        self._setup_ui()
        self._load_profile()

    def _ensure_binder_data(self) -> dict:
        if "binder_data" not in self.data:
            self.data["binder_data"] = {
                "profiles": {"default": {"binders": [], "settings": {}}},
                "active_profile": "default",
            }
            self.save_cb()
        return self.data["binder_data"]

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(8)
        col = QVBoxLayout()
        col.setSpacing(2)
        title = QLabel("Биндеры")
        title.setObjectName("sectionTitle")
        sub = QLabel("Управление макросами и горячими клавишами")
        sub.setObjectName("sectionSubtitle")
        col.addWidget(title)
        col.addWidget(sub)
        header.addLayout(col)
        header.addStretch()

        self.profile_combo = QComboBox()
        self.profile_combo.setObjectName("binderCombo")
        self.profile_combo.setMinimumWidth(150)
        self._refresh_profile_combo()
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)
        header.addWidget(QLabel("Профиль:"))
        header.addWidget(self.profile_combo)

        new_prof = QPushButton("+ Новый")
        new_prof.setObjectName("primary")
        new_prof.setFixedHeight(28)
        new_prof.setCursor(Qt.CursorShape.PointingHandCursor)
        new_prof.clicked.connect(self._new_profile)
        header.addWidget(new_prof)

        del_prof = QPushButton("Удалить")
        del_prof.setObjectName("danger")
        del_prof.setFixedHeight(28)
        del_prof.setCursor(Qt.CursorShape.PointingHandCursor)
        del_prof.clicked.connect(self._delete_profile)
        header.addWidget(del_prof)

        imp_btn = QPushButton("📥 Импорт")
        imp_btn.setObjectName("ghost")
        imp_btn.setFixedHeight(28)
        imp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        imp_btn.clicked.connect(self._import_profile)
        header.addWidget(imp_btn)

        exp_btn = QPushButton("📤 Экспорт")
        exp_btn.setObjectName("ghost")
        exp_btn.setFixedHeight(28)
        exp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        exp_btn.clicked.connect(self._export_profile)
        header.addWidget(exp_btn)

        root.addLayout(header)

        f, l = card()
        head = QHBoxLayout()
        head_col = QVBoxLayout()
        ht = QLabel("Биндеры")
        ht.setObjectName("cardTitle")
        hs = QLabel("Список макросов и горячих клавиш")
        hs.setObjectName("muted")
        head_col.addWidget(ht)
        head_col.addWidget(hs)
        head.addLayout(head_col)
        head.addStretch()
        add_btn = QPushButton("+  Добавить")
        add_btn.setObjectName("primary")
        add_btn.clicked.connect(self._add_binder)
        head.addWidget(add_btn)
        l.addLayout(head)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("muted")
        self.search_input.setPlaceholderText("🔍  Поиск биндеров...")
        self.search_input.textChanged.connect(self._on_search)
        l.addWidget(self.search_input)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.scroll.viewport().setStyleSheet("background: transparent; border: none;")

        self.cards_container = QWidget()
        self.cards_container.setStyleSheet("background: transparent;")
        self.cards_layout = QVBoxLayout(self.cards_container)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_layout.setSpacing(2)
        self.cards_layout.addStretch()
        self.scroll.setWidget(self.cards_container)
        l.addWidget(self.scroll)

        root.addWidget(f)

        self._build_editor()
        root.addWidget(self.editor_card)

    def _build_editor(self):
        self.editor_card = QFrame()
        self.editor_card.setObjectName("typeEditor")
        self.editor_card.hide()
        root = QVBoxLayout(self.editor_card)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setSpacing(4)
        ed_title = QLabel("Редактор биндера")
        ed_title.setObjectName("editorTitle")
        hdr.addWidget(ed_title)
        hdr.addStretch()
        close_btn = QPushButton("✕")
        close_btn.setObjectName("editorClose")
        close_btn.clicked.connect(self._hide_editor)
        hdr.addWidget(close_btn)
        root.addLayout(hdr)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        top_row.addWidget(self._form_label("Название"))
        self.ed_name = QLineEdit()
        self.ed_name.setPlaceholderText("Название биндера")
        top_row.addWidget(self.ed_name, 1)
        top_row.addWidget(self._form_label("Клавиша"))
        self.ed_hotkey = HotkeyEdit()
        self.ed_hotkey.setFixedWidth(90)
        bind_btn = QPushButton("⌨")
        bind_btn.setObjectName("editorBrowse")
        bind_btn.setFixedWidth(26)
        bind_btn.setFixedHeight(26)
        bind_btn.clicked.connect(self._bind_hotkey)
        top_row.addWidget(self.ed_hotkey)
        top_row.addWidget(bind_btn)
        root.addLayout(top_row)

        mid_row = QHBoxLayout()
        mid_row.setSpacing(8)
        mid_row.addWidget(self._form_label("Задержка (сек)"))
        self.ed_delay = QLineEdit("0.15")
        self.ed_delay.setObjectName("editorInput")
        self.ed_delay.setFixedWidth(60)
        mid_row.addWidget(self.ed_delay)
        mid_row.addSpacing(16)
        self.ed_notify = QCheckBox("Уведомления")
        self.ed_notify.setChecked(True)
        self.ed_notify.setStyleSheet("font-size: 11px; color: #374151; spacing: 4px;")
        mid_row.addWidget(self.ed_notify)
        mid_row.addStretch()
        root.addLayout(mid_row)

        chat_row = QHBoxLayout()
        chat_row.setSpacing(6)
        chat_row.addWidget(self._form_label("Чат"))
        self.ed_chat_key = QLineEdit("t")
        self.ed_chat_key.setObjectName("editorInput")
        self.ed_chat_key.setFixedWidth(36)
        self.ed_chat_key.setMaxLength(1)
        chat_row.addWidget(self.ed_chat_key)
        chat_row.addWidget(self._form_label("Отправка"))
        self.ed_send_key = QLineEdit("enter")
        self.ed_send_key.setObjectName("editorInput")
        self.ed_send_key.setFixedWidth(70)
        chat_row.addWidget(self.ed_send_key)
        chat_row.addStretch()
        root.addLayout(chat_row)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("background: #eef2f7; max-height: 1px; margin: 2px 0;")
        root.addWidget(sep)

        msg_header = QHBoxLayout()
        msg_header.setSpacing(6)
        msg_label = QLabel("Сообщения")
        msg_label.setObjectName("editorTitle")
        msg_header.addWidget(msg_label)
        msg_header.addStretch()

        self.quick_msg_input = QLineEdit()
        self.quick_msg_input.setObjectName("editorInput")
        self.quick_msg_input.setPlaceholderText("/me действие... (Enter = добавить)")
        self.quick_msg_input.returnPressed.connect(self._quick_add_msg)
        msg_header.addWidget(self.quick_msg_input, 1)

        quick_add = QPushButton("➕")
        quick_add.setStyleSheet("""
            QPushButton {
                background: #f3f4f6; border: 1px solid #e5e7eb;
                border-radius: 6px; font-size: 14px; color: #374151;
                min-width: 28px; max-width: 28px;
                min-height: 28px; max-height: 28px;
            }
            QPushButton:hover { background: #e5e7eb; }
        """)
        quick_add.setCursor(Qt.CursorShape.PointingHandCursor)
        quick_add.clicked.connect(self._quick_add_msg)
        msg_header.addWidget(quick_add)

        root.addLayout(msg_header)

        msg_scroll = QScrollArea()
        msg_scroll.setWidgetResizable(True)
        msg_scroll.setFrameShape(QFrame.Shape.NoFrame)
        msg_scroll.setMaximumHeight(420)
        msg_scroll.setMinimumHeight(140)
        msg_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        msg_scroll.viewport().setStyleSheet("background: transparent; border: none;")

        msg_container = QWidget()
        msg_container.setStyleSheet("background: transparent;")
        self.queue_layout = QVBoxLayout(msg_container)
        self.queue_layout.setContentsMargins(0, 0, 0, 0)
        self.queue_layout.setSpacing(4)
        self.queue_empty_label = QLabel("Пока нет сообщений. Нажмите «＋ Добавить сообщение»")
        self.queue_empty_label.setStyleSheet(
            "font-size: 11px; color: #94a3b8; padding: 16px; "
            "background: #f8fafc; border: 1px dashed #d1d5db; "
            "border-radius: 8px;"
        )
        self.queue_empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.queue_layout.addWidget(self.queue_empty_label)
        self.queue_layout.addStretch()

        msg_scroll.setWidget(msg_container)
        root.addWidget(msg_scroll, 1)

        footer = QHBoxLayout()
        footer.setSpacing(6)
        footer.addStretch()
        cancel_btn = QPushButton("Отмена")
        cancel_btn.setObjectName("editorCancel")
        cancel_btn.clicked.connect(self._hide_editor)
        footer.addWidget(cancel_btn)
        save_btn = QPushButton("Сохранить")
        save_btn.setObjectName("editorSave")
        save_btn.clicked.connect(self._save_current_binder)
        footer.addWidget(save_btn)
        root.addLayout(footer)

    def _form_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("binderFieldLabel")
        lbl.setStyleSheet("font-size: 10px; font-weight: 600; color: #9ca3af;")
        return lbl

    def _show_editor(self):
        self.editor_card.show()
        self.editor_card.raise_()

    def _hide_editor(self):
        self.editor_card.hide()
        self._clear_editor_data()

    def _profile_binders_count(self) -> str:
        return str(len(self._get_binders()))

    def _get_profile(self) -> dict:
        return self._binder_data.get("profiles", {}).get(self._active_profile, {})

    def _get_binders(self) -> list:
        return self._get_profile().get("binders", [])

    def _refresh_profile_combo(self):
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        for name in self._binder_data.get("profiles", {}).keys():
            self.profile_combo.addItem(name)
        self.profile_combo.setCurrentText(self._active_profile)
        self.profile_combo.blockSignals(False)

    def _on_profile_changed(self, idx):
        name = self.profile_combo.currentText()
        if name and name != self._active_profile:
            self._active_profile = name
            self._binder_data["active_profile"] = name
            self.save_cb()
            self._load_profile()

    def _load_profile(self):
        self._selected_binder_index = None
        self._hide_editor()
        self._refresh_cards()

    def _refresh_cards(self):
        while self.cards_layout.count() > 1:
            item = self.cards_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        binders = self._get_binders()
        query = self.search_input.text().strip().lower()
        for i, b in enumerate(binders):
            if query and query not in b.get("name", "").lower():
                continue
            card_w = BinderCard(i, b)
            card_w.clicked.connect(self._on_card_clicked)
            card_w.edit_clicked.connect(self._on_card_edit)
            card_w.delete_clicked.connect(self._on_card_delete)
            if i == self._selected_binder_index:
                card_w.set_selected(True)
            self.cards_layout.insertWidget(self.cards_layout.count() - 1, card_w)

    def _on_search(self, text):
        self._refresh_cards()

    def _on_card_clicked(self, idx: int):
        self._selected_binder_index = idx
        self._refresh_cards()
        self._load_binder_to_editor(idx)
        self._show_editor()

    def _on_card_edit(self, idx: int):
        self._selected_binder_index = idx
        self._refresh_cards()
        self._load_binder_to_editor(idx)
        self._show_editor()

    def _on_card_delete(self, idx: int):
        binders = self._get_binders()
        if idx >= len(binders):
            return
        name = binders[idx].get("name", "")
        if not modern_confirm(self, "Удаление биндера",
                              f'Удалить биндер "{name}"?',
                              dangerous=True, confirm_text="Удалить", icon="delete"):
            return
        del binders[idx]
        if self._selected_binder_index == idx:
            self._selected_binder_index = None
            self._hide_editor()
        elif self._selected_binder_index is not None and self._selected_binder_index > idx:
            self._selected_binder_index -= 1
        self.save_cb()
        self._refresh_cards()

    def _add_binder(self):
        binders = self._get_binders()
        binders.append({
            "name": "Новый биндер", "description": "", "hotkey": "",
            "chat_open_key": "t", "send_key": "enter", "delay": 150,
            "notifications": True, "messages": ["/me ввел команду"],
        })
        self._selected_binder_index = len(binders) - 1
        self.save_cb()
        self._refresh_cards()
        self._load_binder_to_editor(self._selected_binder_index)
        self._show_editor()

    def _load_binder_to_editor(self, idx: int):
        binders = self._get_binders()
        if idx < 0 or idx >= len(binders):
            return
        b = binders[idx]
        self.ed_name.setText(b.get("name", ""))
        self.ed_hotkey.setText(b.get("hotkey", ""))
        self.ed_chat_key.setText(b.get("chat_open_key", "t"))
        self.ed_send_key.setText(b.get("send_key", "enter"))
        delay_ms = b.get("delay", 150)
        self.ed_delay.setText(f"{delay_ms / 1000:.2f}")
        self.ed_notify.setChecked(b.get("notifications", True))
        self._load_messages(b.get("messages", []))

    def _load_messages(self, messages: list):
        while self.queue_layout.count() > 1:
            item = self.queue_layout.takeAt(0)
            if item.widget():
                w = item.widget()
                if w is self.queue_empty_label:
                    continue
                w.deleteLater()

        self.queue_empty_label.setVisible(len(messages) == 0)
        for i, msg in enumerate(messages):
            card = MessageCard(i, msg)
            card.delete_requested.connect(self._on_msg_delete)
            card.duplicate_requested.connect(self._on_msg_duplicate)
            card.moved_up.connect(self._on_msg_move_up)
            card.moved_down.connect(self._on_msg_move_down)
            card.text_changed.connect(self._on_msg_text_changed)
            self.queue_layout.insertWidget(self.queue_layout.count() - 1, card)

    def _on_msg_edit(self, idx: int):
        b = self._get_current_binder()
        if b is None:
            return
        msgs = b.get("messages", [])
        if idx >= len(msgs):
            return
        new_text, ok = QInputDialog.getText(
            self, "Редактировать сообщение",
            "Введите новый текст:",
            text=msgs[idx],
        )
        if ok and new_text.strip():
            msgs[idx] = new_text.strip()
            b["messages"] = msgs
            self.save_cb()
            self._load_messages(msgs)

    def _on_msg_text_changed(self, idx: int, new_text: str):
        b = self._get_current_binder()
        if b is None:
            return
        msgs = b.get("messages", [])
        if idx < len(msgs) and new_text:
            msgs[idx] = new_text
            b["messages"] = msgs
            self.save_cb()

    def _on_msg_duplicate(self, idx: int):
        b = self._get_current_binder()
        if b is None:
            return
        msgs = b.get("messages", [])
        if idx < len(msgs):
            msgs.insert(idx + 1, msgs[idx])
            b["messages"] = msgs
            self.save_cb()
            self._load_messages(msgs)

    def _on_msg_delete(self, idx: int):
        b = self._get_current_binder()
        if b is None:
            return
        msgs = b.get("messages", [])
        if idx < len(msgs):
            del msgs[idx]
            b["messages"] = msgs
            self.save_cb()
            self._load_messages(msgs)

    def _on_msg_move_up(self, idx: int):
        if idx <= 0:
            return
        b = self._get_current_binder()
        if b is None:
            return
        msgs = b.get("messages", [])
        if idx < len(msgs):
            msgs[idx], msgs[idx - 1] = msgs[idx - 1], msgs[idx]
            self.save_cb()
            self._load_messages(msgs)

    def _on_msg_move_down(self, idx: int):
        b = self._get_current_binder()
        if b is None:
            return
        msgs = b.get("messages", [])
        if idx < len(msgs) - 1:
            msgs[idx], msgs[idx + 1] = msgs[idx + 1], msgs[idx]
            self.save_cb()
            self._load_messages(msgs)

    def _get_current_binder(self):
        binders = self._get_binders()
        if self._selected_binder_index is None or self._selected_binder_index >= len(binders):
            return None
        return binders[self._selected_binder_index]

    def _add_message(self):
        b = self._get_current_binder()
        if b is None:
            modern_msg(self, "Инфо", "Сначала выберите биндер", icon="info")
            return
        msgs = b.get("messages", [])
        msgs.append("/me новое действие")
        b["messages"] = msgs
        self.save_cb()
        self._load_messages(msgs)

    def _quick_add_msg(self):
        text = self.quick_msg_input.text().strip()
        if not text:
            return
        b = self._get_current_binder()
        if b is None:
            modern_msg(self, "Инфо", "Сначала выберите биндер", icon="info")
            return
        msgs = b.get("messages", [])
        msgs.append(text)
        b["messages"] = msgs
        self.quick_msg_input.clear()
        self.save_cb()
        self._load_messages(msgs)

    def _save_current_binder(self):
        b = self._get_current_binder()
        if b is None:
            return
        b["name"] = self.ed_name.text().strip() or "Новый биндер"
        b["description"] = ""
        b["hotkey"] = self.ed_hotkey.text().strip()
        b["chat_open_key"] = self.ed_chat_key.text().strip() or "t"
        b["send_key"] = self.ed_send_key.text().strip() or "enter"
        try:
            delay_sec = float(self.ed_delay.text().strip() or "0.15")
            b["delay"] = int(delay_sec * 1000)
        except ValueError:
            b["delay"] = 150
        b["notifications"] = self.ed_notify.isChecked()
        self.save_cb()
        self._refresh_cards()
        self.hotkeys_changed.emit()
        self._show_toast("Сохранено", f'Биндер "{b["name"]}" обновлен')

    def _clear_editor_data(self):
        self._selected_binder_index = None
        self.ed_name.clear()
        self.ed_hotkey.clear()
        self.ed_chat_key.setText("t")
        self.ed_send_key.setText("enter")
        self.ed_delay.setText("0.15")
        self.ed_notify.setChecked(True)
        self._load_messages([])

    def _bind_hotkey(self):
        if self.open_hotkey_dialog_cb:
            hk = self.open_hotkey_dialog_cb(self.ed_hotkey.text().strip())
            if hk is not None:
                self.ed_hotkey.setText(hk)
        else:
            self.ed_hotkey.start_binding()

    def _new_profile(self):
        dialog = NewProfileDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        name = dialog.name.strip()
        if not name:
            return
        if name in self._binder_data.get("profiles", {}):
            self._show_toast("Ошибка", f'Профиль "{name}" уже существует', warn=True)
            return
        self._binder_data["profiles"][name] = {"binders": [], "settings": {}}
        self._active_profile = name
        self._binder_data["active_profile"] = name
        self._refresh_profile_combo()
        self.save_cb()
        self._load_profile()
        self._show_toast("Новый профиль", f'Профиль "{name}" создан')

    def _delete_profile(self):
        profiles = self._binder_data.get("profiles", {})
        if len(profiles) <= 1:
            modern_msg(self, "Ошибка", "Нельзя удалить последний профиль", icon="warning")
            return
        if not modern_confirm(self, "Удаление профиля",
                              f'Удалить профиль "{self._active_profile}"? Все биндеры будут потеряны.',
                              dangerous=True, confirm_text="Удалить", icon="delete"):
            return
        del profiles[self._active_profile]
        self._active_profile = next(iter(profiles))
        self._binder_data["active_profile"] = self._active_profile
        self._refresh_profile_combo()
        self.save_cb()
        self._load_profile()

    def _import_profile(self):
        path, _ = QFileDialog.getOpenFileName(self, "Импорт", "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            name = data.get("name", "imported")
            profiles = self._binder_data.get("profiles", {})
            if name in profiles:
                name += "_imported"
            profiles[name] = {"binders": data.get("binders", []), "settings": data.get("settings", {})}
            self._refresh_profile_combo()
            self.profile_combo.setCurrentText(name)
            self.save_cb()
            self._show_toast("Импорт", f'Профиль "{name}" импортирован')
        except Exception as e:
            modern_msg(self, "Ошибка импорта", str(e), icon="error")

    def _export_profile(self):
        profiles = self._binder_data.get("profiles", {})
        profile = profiles.get(self._active_profile)
        if not profile:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Экспорт", f"binder_{self._active_profile}.json", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"name": self._active_profile, "binders": profile.get("binders", []), "settings": profile.get("settings", {})}, f, indent=2, ensure_ascii=False)
            self._show_toast("Экспорт", f'Профиль экспортирован')
        except Exception as e:
            modern_msg(self, "Ошибка экспорта", str(e), icon="error")

    def _run_binder_by_index(self, idx: int):
        """Запускает биндер по индексу. Оптимизированная быстрая отправка."""
        binders = self._get_binders()
        if idx < 0 or idx >= len(binders):
            return
        b = binders[idx]
        messages = b.get("messages", [])
        if not messages:
            return
        chat_key = b.get("chat_open_key", "t")
        send_key = b.get("send_key", "enter")
        delay = b.get("delay", 150)
        name = b.get("name", "")

        def _run():
            try:
                # Отпускаем модификаторы перед началом
                _release_modifier_keys()

                for i, msg in enumerate(messages):
                    if not msg:
                        continue

                    # Открываем чат
                    if chat_key:
                        _safe_press_release(chat_key)
                        time.sleep(0.035)

                    # Вставляем текст
                    _type_text(msg)
                    # Adaptive fallback для длинных сообщений
                    if len(msg) > 80:
                        time.sleep(0.03)
                    time.sleep(0.025)

                    # Отправляем
                    if send_key.lower() in ("enter", "return"):
                        _safe_press_release('enter')
                    else:
                        _safe_press_release(send_key)
                    time.sleep(0.045)

                    # Задержка между сообщениями
                    if delay > 0:
                        time.sleep(delay / 1000)

                # Финальное отпускание модификаторов
                _release_modifier_keys()

                if b.get("notifications", True):
                    self._toast_signal.emit("Выполнено", f'Биндер "{name}" выполнен', False)
            except Exception as e:
                _release_modifier_keys()
                self._toast_signal.emit("Ошибка", str(e), True)
            finally:
                _release_hotkey_keys(b.get("hotkey", ""))
                _release_modifier_keys()

        threading.Thread(target=_run, daemon=True).start()

    def _test_binder(self):
        b = self._get_current_binder()
        if b is None:
            modern_msg(self, "Инфо", "Сначала выберите биндер", icon="info")
            return
        if not b.get("messages"):
            modern_msg(self, "Инфо", "Биндер не содержит сообщений", icon="info")
            return
        self._save_current_binder()
        self._run_binder_by_index(self._selected_binder_index)

    def _show_toast(self, title: str, subtitle: str, warn: bool = False):
        win = self.window()
        if hasattr(win, "show_toast"):
            win.show_toast(title, subtitle, warn=warn)
        else:
            modern_msg(self, title, subtitle, icon="warning" if warn else "info")

    def refresh(self):
        self._binder_data = self._ensure_binder_data()
        self._refresh_profile_combo()
        self._refresh_cards()

    def _is_modifier_only(self, hotkey: str) -> bool:
        """Проверяет, состоит ли хоткей только из клавиш-модификаторов.
        Такие хоткеи не должны регистрироваться, чтобы не срабатывать на одиночное нажатие Alt/Ctrl."""
        modifiers = {'ctrl', 'alt', 'shift', 'win', 'meta', 'alt gr', 'numlock'}
        parts = [p.strip().lower() for p in hotkey.split('+') if p.strip()]
        if not parts:
            return True
        return all(p in modifiers for p in parts)

    def get_all_binders_with_hotkeys(self):
        result = []
        for i, b in enumerate(self._get_binders()):
            hk = b.get("hotkey", "").strip()
            if not hk:
                continue
            # Пропускаем хоткеи состоящие только из модификаторов
            if self._is_modifier_only(hk):
                continue
            result.append((hk, i))
        return result


class NewProfileDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Новый профиль")
        self.setObjectName("pointRulesDialog")
        self.setFixedSize(380, 200)
        self.name = ""

        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(24, 24, 24, 24)

        title = QLabel("Создать профиль")
        title.setObjectName("sectionTitle")
        layout.addWidget(title)

        info = QLabel("Введите название нового профиля биндеров:")
        info.setObjectName("sectionSubtitle")
        layout.addWidget(info)

        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Например: Основной")
        self.edit.setFixedHeight(40)
        self.edit.setStyleSheet(
            "font-size: 14px; color: #111827; "
            "border: 1px solid #e5e7eb; border-radius: 10px; padding: 8px 12px;"
        )
        layout.addWidget(self.edit)
        layout.addStretch()

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        create_btn = QPushButton("Создать")
        create_btn.setObjectName("primary")
        create_btn.setFixedHeight(36)
        create_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        create_btn.clicked.connect(self._accept)
        btn_row.addWidget(create_btn)
        cancel_btn = QPushButton("Отмена")
        cancel_btn.setObjectName("ghost")
        cancel_btn.setFixedHeight(36)
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)
        layout.addLayout(btn_row)

    def _accept(self):
        self.name = self.edit.text()
        self.accept()
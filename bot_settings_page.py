"""Страница настроек бота — стиль из ems_assistant + real overlay."""
from PyQt6.QtCore import Qt, QSize, QTimer, QRectF, QPointF
from PyQt6.QtGui import (
    QColor, QPainter, QPainterPath, QPen, QFont, QLinearGradient,
    QRadialGradient, QBrush,
)
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QSlider, QLineEdit, QComboBox, QListWidget, QListWidgetItem,
    QFrame, QAbstractItemView, QCheckBox, QSizePolicy,
    QGraphicsDropShadowEffect, QInputDialog, QApplication,
)

from overlay import OverlayWindow


# ---------- ПАЛИТРА ----------
BG          = "#f7f8fa"
CARD        = "#ffffff"
BORDER      = "#eaecf0"
TEXT        = "#1a1d24"
MUTED       = "#8a92a3"
SUBTEXT     = "#5b6478"
PRIMARY     = "#3b82f6"
TOGGLE_OFF  = "#d4d8e0"
FONT_FAMILY = "Segoe UI"


# ---------- УТИЛИТЫ ----------
def card_style(radius=16):
    return (f"background:{CARD};border:1px solid {BORDER};"
            f"border-radius:{radius}px;")


def shadow(widget, blur=20, y=4, alpha=18):
    eff = QGraphicsDropShadowEffect(widget)
    eff.setBlurRadius(blur)
    eff.setOffset(0, y)
    eff.setColor(QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(eff)


def make_label(text, size=13, weight=QFont.Weight.Normal, color=TEXT):
    l = QLabel(text)
    f = QFont(FONT_FAMILY, size, weight)
    l.setFont(f)
    l.setStyleSheet(f"color:{color};background:transparent;border:none;")
    return l


def number_pill(value, unit):
    w = QFrame()
    w.setStyleSheet(card_style(8) + "padding:0;")
    w.setFixedHeight(28)
    h = QHBoxLayout(w)
    h.setContentsMargins(8, 0, 8, 0)
    h.setSpacing(3)
    v = make_label(str(value), 11, QFont.Weight.DemiBold)
    u = make_label(unit, 9, color=MUTED)
    h.addWidget(v)
    h.addWidget(u)
    w.value_label = v
    return w


def panel(title, subtitle=None):
    box = QFrame()
    box.setStyleSheet(card_style(16))
    shadow(box, 18, 2, 14)
    v = QVBoxLayout(box)
    v.setContentsMargins(20, 18, 20, 20)
    v.setSpacing(14)
    v.addWidget(make_label(title, 13, QFont.Weight.DemiBold))
    if subtitle:
        v.addWidget(make_label(subtitle, 9, color=MUTED))
    return box, v


def row_widget(label_text, control):
    h = QHBoxLayout()
    h.setSpacing(10)
    l = make_label(label_text, 11, color=SUBTEXT)
    h.addWidget(l)
    h.addStretch()
    h.addWidget(control)
    w = QWidget()
    w.setLayout(h)
    w.setStyleSheet("background:transparent;")
    return w


# ---------- ПЕРЕКЛЮЧАТЕЛЬ ----------
class Toggle(QCheckBox):
    def __init__(self, checked=True, parent=None):
        super().__init__(parent)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(44, 24)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QColor(PRIMARY if self.isChecked() else TOGGLE_OFF)
        p.setBrush(bg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(self.rect(), 12, 12)
        x = 22 if self.isChecked() else 2
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QRectF(x, 2, 20, 20))
        p.end()

    def mousePressEvent(self, event):
        self.setChecked(not self.isChecked())

    def hitButton(self, pos):
        return self.rect().contains(pos)


# ---------- СЛАЙДЕР ----------
class _SliderRow(QWidget):
    def __init__(self, text, min_val, max_val, value, suffix, on_change=None):
        super().__init__()
        self.suffix = suffix
        self.on_change = on_change
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        lbl = make_label(text, 11, color=SUBTEXT)
        layout.addWidget(lbl)
        layout.addStretch()

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(min_val, max_val)
        self.slider.setValue(value)
        self.slider.setFixedWidth(130)
        self.slider.setStyleSheet(f"""
            QSlider::groove:horizontal {{
                height:4px; background:{BORDER}; border-radius:2px;
            }}
            QSlider::sub-page:horizontal {{
                background:{PRIMARY}; border-radius:2px;
            }}
            QSlider::handle:horizontal {{
                background:{PRIMARY}; width:14px; height:14px;
                margin:-5px 0; border-radius:7px; border:2px solid white;
            }}
        """)
        self.slider.valueChanged.connect(self._on_value_changed)

        self.val_pill = number_pill(value, suffix)

        layout.addWidget(self.slider)
        layout.addWidget(self.val_pill)

    def _on_value_changed(self, v):
        self.val_pill.value_label.setText(str(v))
        if self.on_change:
            self.on_change(v)


# ---------- СТРОКА ЦВЕТА ----------
class _ColorRow(QWidget):
    def __init__(self, text, color="#FFFFFF", on_change=None):
        super().__init__()
        self.on_change = on_change
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        lbl = make_label(text, 11, color=SUBTEXT)
        layout.addWidget(lbl)
        layout.addStretch()

        w = QFrame()
        w.setStyleSheet(card_style(8))
        w.setFixedHeight(32)
        h = QHBoxLayout(w)
        h.setContentsMargins(8, 4, 10, 4)
        h.setSpacing(6)

        self.swatch = QFrame()
        self.swatch.setFixedSize(18, 18)
        self.swatch.setStyleSheet(f"background:{color};border:1px solid {BORDER};border-radius:3px;")
        h.addWidget(self.swatch)

        self.edit = QLineEdit(color)
        self.edit.setStyleSheet("border:none;background:transparent;font-size:11px;color:#1a1d24;")
        self.edit.setFixedWidth(100)
        if on_change:
            self.edit.textChanged.connect(self._on_text_changed)
        h.addWidget(self.edit)

        layout.addWidget(w)

    def _on_text_changed(self, text):
        self.swatch.setStyleSheet(f"background:{text};border:1px solid {BORDER};border-radius:3px;")
        if self.on_change:
            self.on_change(text)


# ---------- ВЫПАДАЮЩИЙ СПИСОК ----------
class _ComboRow(QWidget):
    def __init__(self, text, items, current_text="", on_change=None):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        lbl = make_label(text, 11, color=SUBTEXT)
        layout.addWidget(lbl)
        layout.addStretch()

        self.combo = QComboBox()
        self.combo.addItems(items)
        if current_text:
            self.combo.setCurrentText(current_text)
        if on_change:
            self.combo.currentTextChanged.connect(on_change)
        self.combo.setFixedHeight(36)
        self.combo.setMinimumWidth(180)
        self.combo.setStyleSheet(f"""
            QComboBox {{
                background:{CARD}; border:1px solid {BORDER}; border-radius:8px;
                padding:0 12px; color:{TEXT}; font-size:12px;
            }}
            QComboBox:hover {{ background:{BG}; }}
            QComboBox::drop-down {{
                border:none; width:24px;
            }}
            QComboBox::down-arrow {{
                image:none;
                border-left:4px solid transparent;
                border-right:4px solid transparent;
                border-top:5px solid {MUTED};
                margin-right:6px;
            }}
        """)

        layout.addWidget(self.combo)


# ---------- ВИДЖЕТ БИНДА ----------
class BindRowWidget(QWidget):
    def __init__(self, hotkey, name, on_delete=None, parent=None):
        super().__init__(parent)
        self._hotkey = hotkey
        self._name = name
        self.on_delete = on_delete
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        grip = QLabel("⋮⋮")
        grip.setStyleSheet(f"color:#c0c5d0; font-size:14px; letter-spacing:2px; background:transparent;")
        grip.setCursor(Qt.CursorShape.OpenHandCursor)
        layout.addWidget(grip)

        k = QFrame()
        k.setStyleSheet(card_style(8))
        k.setFixedSize(48, 38)
        kl = QHBoxLayout(k)
        kl.setContentsMargins(0, 0, 0, 0)
        kl.addWidget(make_label(hotkey, 11, QFont.Weight.DemiBold), 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(k)

        lab = QFrame()
        lab.setStyleSheet(card_style(8))
        lab.setFixedHeight(38)
        ll = QHBoxLayout(lab)
        ll.setContentsMargins(12, 0, 12, 0)
        ll.addWidget(make_label(name, 11))
        ll.addStretch()
        layout.addWidget(lab, 1)

        del_btn = QPushButton()
        del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        del_btn.setFixedSize(34, 34)
        del_btn.setStyleSheet(
            f"QPushButton{{background:transparent;border:none;border-radius:8px;}}"
            f"QPushButton:hover{{background:{BG};}}"
        )
        dl = QHBoxLayout(del_btn)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.addWidget(QLabel("🗑"), 0, Qt.AlignmentFlag.AlignCenter)
        del_btn.clicked.connect(self._on_delete)
        layout.addWidget(del_btn)

    def hotkey(self):
        return self._hotkey

    def name(self):
        return self._name

    def _on_delete(self):
        if self.on_delete:
            self.on_delete()


# ---------- СПИСОК БИНДОВ ----------
class BindListWidget(QListWidget):
    def __init__(self, on_order_changed=None, parent=None):
        super().__init__(parent)
        self.on_order_changed = on_order_changed
        self.setObjectName("bindList")
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setSpacing(6)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def add_bind(self, hotkey, name):
        item = QListWidgetItem()
        item.setSizeHint(QSize(0, 48))
        widget = BindRowWidget(hotkey, name, on_delete=lambda: self._delete_item(item))
        self.addItem(item)
        self.setItemWidget(item, widget)
        return item

    def _delete_item(self, item):
        row = self.row(item)
        self.takeItem(row)
        if self.on_order_changed:
            self.on_order_changed()

    def dropEvent(self, event):
        super().dropEvent(event)
        if self.on_order_changed:
            QTimer.singleShot(0, self.on_order_changed)


# ---------- ПРЕДПРОСМОТР ОВЕРЛЕЯ ----------
class GamePreview(QFrame):
    """Preview overlay card — realtime отображает настройки."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(260, 160)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        self._binds = []
        self._text_size = 14
        self._text_color = "#FFFFFF"
        self._alignment = Qt.AlignmentFlag.AlignLeft
        self._bg_opacity = 30

    def set_data(self, binds, text_size, text_color, alignment, bg_opacity):
        self._binds = binds
        self._text_size = text_size
        self._text_color = text_color
        self._alignment = alignment
        self._bg_opacity = bg_opacity
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 10, 10)
        p.setClipPath(path)

        # Градиентный фон как в ems_assistant
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, QColor("#3a2a4a"))
        g.setColorAt(0.5, QColor("#2a3a5a"))
        g.setColorAt(1, QColor("#1a2a3a"))
        p.fillRect(self.rect(), g)

        rg = QRadialGradient(self.width() / 2, self.height(), self.width())
        rg.setColorAt(0, QColor(255, 180, 100, 90))
        rg.setColorAt(0.6, QColor(255, 180, 100, 0))
        p.fillRect(self.rect(), rg)

        # Полупрозрачный фон биндов
        if self._binds:
            alpha = int(self._bg_opacity * 2.55)
            bg_color = QColor(0, 0, 0, alpha)
            p.setBrush(bg_color)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(10, 10, 150, 30 * len(self._binds) + 20), 6, 6)

            # Текст биндов
            p.setPen(QColor(self._text_color))
            f = QFont(FONT_FAMILY, self._text_size)
            p.setFont(f)

            for i, b in enumerate(self._binds):
                text = f"{b.get('key', '')} — {b.get('name', '')}"
                y = 32 + i * 28
                x = 20

                if self._alignment == Qt.AlignmentFlag.AlignCenter:
                    text_w = p.fontMetrics().horizontalAdvance(text)
                    x = (self.width() - text_w) // 2
                elif self._alignment == Qt.AlignmentFlag.AlignRight:
                    text_w = p.fontMetrics().horizontalAdvance(text)
                    x = self.width() - text_w - 20

                p.drawText(x, y, text)

        p.end()


# ---------- СТРАНИЦА НАСТРОЕК БОТА ----------
class BotSettingsPage(QWidget):
    def __init__(self, data, save_cb, overlay_window=None, binder_page=None):
        super().__init__()
        self.data = data
        self.save_cb = save_cb
        self.overlay = overlay_window  # OverlayWindow instance
        self.binder_page = binder_page  # BinderPage instance
        self.settings = data.setdefault("settings", {})
        self.overlay_cfg = self.settings.setdefault("overlay", {
            "enabled": True,
            "text_size": 14,
            "text_color": "#FFFFFF",
            "alignment": "left",
            "bg_opacity": 30,
            "overlay_x": 800,
            "overlay_y": 100,
            "overlay_screen": "",
            "binds": [
                {"key": "F1", "name": "Лечение"},
                {"key": "F2", "name": "Анимка"},
                {"key": "F3", "name": "Маска"},
            ],
        })

        self._build_ui()

        # После построения UI применяем настройки overlay и синхронизируем бинды
        if self.overlay:
            self.overlay.set_overlay_position(
                self.overlay_cfg.get("overlay_x", 800),
                self.overlay_cfg.get("overlay_y", 100),
                self.overlay_cfg.get("overlay_screen", ""),
            )
            self.overlay.position_changed.connect(self._on_overlay_moved)
            self._apply_overlay_settings()
            self._sync_binds_from_binder()

    def set_binder_page(self, binder_page):
        """Устанавливает ссылку на BinderPage для получения биндов."""
        self.binder_page = binder_page
        self._sync_binds_from_binder()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(18)

        root.addWidget(make_label("Настройки бота", 20, QFont.Weight.Black))
        root.addWidget(make_label(
            "Настройте функционал и интерфейс бота под себя.", 11, color=MUTED
        ))

        columns = QHBoxLayout()
        columns.setSpacing(18)

        # ---- КОЛОНКА 1: отображение биндов ----
        p1, p1v = panel("Отображение горячих клавиш (биндов)")
        p1v.addSpacing(4)
        self.toggle = Toggle(checked=self.overlay_cfg.get("enabled", True))
        self.toggle.stateChanged.connect(self._on_toggle_changed)
        p1v.addWidget(row_widget("Включить отображение", self.toggle))

        self.size_row = _SliderRow(
            "Размер текста", 8, 32, self.overlay_cfg.get("text_size", 14), "px",
            on_change=self._on_text_size_changed,
        )
        p1v.addWidget(self.size_row)

        self.color_row = _ColorRow(
            "Цвет текста", self.overlay_cfg.get("text_color", "#FFFFFF"),
            on_change=self._on_color_changed,
        )
        p1v.addWidget(self.color_row)

        self.align_row = _ComboRow(
            "Выравнивание",
            ["От левого края", "По центру", "От правого края"],
            current_text=self._align_to_text(self.overlay_cfg.get("alignment", "left")),
            on_change=self._on_alignment_changed,
        )
        p1v.addWidget(self.align_row)

        self.opacity_row = _SliderRow(
            "Прозрачность фона", 0, 100, self.overlay_cfg.get("bg_opacity", 30), "%",
            on_change=self._on_opacity_changed,
        )
        p1v.addWidget(self.opacity_row)
        p1v.addStretch()

        columns.addWidget(p1, 3)

        # ---- КОЛОНКА 2: список биндов ----
        p2, p2v = panel("Список биндов", "Перетащите для изменения порядка")
        self.bind_list = BindListWidget(on_order_changed=self._save_overlay)
        self.bind_list.setMinimumHeight(380)  # достаточно места для ~8 биндов
        self.bind_list.setMaximumHeight(420)
        for b in self.overlay_cfg.get("binds", []):
            self.bind_list.add_bind(b["key"], b["name"])
        p2v.addWidget(self.bind_list)

        add_btn = QPushButton("  + Добавить биндер")
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.setFixedHeight(42)
        add_btn.setStyleSheet(
            f"QPushButton{{background:{CARD};border:1px dashed #cdd3dd;"
            f"border-radius:10px;color:{SUBTEXT};font-size:12px;font-weight:500;}}"
            f"QPushButton:hover{{background:{BG};}}"
        )
        add_btn.clicked.connect(self._add_bind)
        p2v.addSpacing(4)
        p2v.addWidget(add_btn)
        p2v.addStretch()
        columns.addWidget(p2, 3)

        # ---- КОЛОНКА 3: оверлей ----
        p3, p3v = panel("Местоположение оверлея")
        move_btn = QPushButton("  ⊕  Изменить местоположение")
        move_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        move_btn.setFixedHeight(42)
        move_btn.setStyleSheet(
            f"QPushButton{{background:{CARD};border:1px solid {BORDER};"
            f"border-radius:10px;color:{TEXT};font-size:12px;font-weight:500;}}"
            f"QPushButton:hover{{background:{BG};}}"
        )
        move_btn.clicked.connect(self._change_position)
        p3v.addWidget(move_btn)

        hint = make_label(
            "Нажмите кнопку, чтобы перетащить окно оверлея в нужное место на экране.\n"
            "Нажмите ESC или ЛКМ для сохранения.", 9, color=MUTED)
        hint.setWordWrap(True)
        p3v.addWidget(hint)

        p3v.addSpacing(8)
        p3v.addWidget(make_label("Предпросмотр в игре", 11, QFont.Weight.DemiBold))

        self.preview = GamePreview()
        self._update_preview()
        p3v.addWidget(self.preview)

        p3v.addStretch()
        columns.addWidget(p3, 2)

        root.addLayout(columns)
        root.addStretch()

    # ─── Callbacks for UI changes ───────────────────

    def _on_toggle_changed(self, state):
        enabled = state == 2  # Qt.Checked
        self.overlay_cfg["enabled"] = enabled
        if self.overlay:
            self.overlay.set_enabled(enabled)
        self._update_preview()
        self._save_data()

    def _on_text_size_changed(self, value):
        self.overlay_cfg["text_size"] = value
        if self.overlay:
            self.overlay.set_text_size(value)
        self._update_preview()
        self._save_data()

    def _on_color_changed(self, text):
        # Валидация hex-цвета
        color = text.strip()
        if color and not color.startswith("#"):
            color = "#" + color
        if len(color) in (4, 7) and color.startswith("#"):
            self.overlay_cfg["text_color"] = color
            if self.overlay:
                self.overlay.set_text_color(color)
        self._update_preview()
        self._save_data()

    def _on_alignment_changed(self, text):
        align = self._text_to_align(text)
        self.overlay_cfg["alignment"] = align
        if self.overlay:
            self.overlay.set_alignment(align)
        self._update_preview()
        self._save_data()

    def _on_opacity_changed(self, value):
        self.overlay_cfg["bg_opacity"] = value
        if self.overlay:
            self.overlay.set_bg_opacity(value)
        self._update_preview()
        self._save_data()

    def _on_overlay_moved(self, x, y, screen_name=""):
        """Сохранение позиции при перетаскивании overlay."""
        self.overlay_cfg["overlay_x"] = x
        self.overlay_cfg["overlay_y"] = y
        self.overlay_cfg["overlay_screen"] = screen_name
        self._save_data()

    # ─── Bind list management ──────────────────────

    def _save_overlay(self, _=None):
        """Сохраняет текущее состояние биндов из списка в конфиг и overlay."""
        self.overlay_cfg["enabled"] = self.toggle.isChecked()
        self.overlay_cfg["text_size"] = self.size_row.slider.value()
        self.overlay_cfg["text_color"] = self.color_row.edit.text()
        self.overlay_cfg["alignment"] = self._text_to_align(self.align_row.combo.currentText())
        self.overlay_cfg["bg_opacity"] = self.opacity_row.slider.value()

        binds = []
        for i in range(self.bind_list.count()):
            item = self.bind_list.item(i)
            w = self.bind_list.itemWidget(item)
            if w:
                binds.append({"key": w.hotkey(), "name": w.name()})
        self.overlay_cfg["binds"] = binds

        # Обновляем overlay
        if self.overlay:
            self.overlay.set_binds(binds)
            self.overlay.set_enabled(self.toggle.isChecked())
            self.overlay.set_text_color(self.color_row.edit.text())
            self.overlay.set_bg_opacity(self.opacity_row.slider.value())
            self.overlay.set_alignment(self.overlay_cfg["alignment"])

        self._update_preview()
        self._save_data()

    def _add_bind(self):
        name, ok = QInputDialog.getText(self, "Новый биндер", "Название биндера:")
        if ok and name.strip():
            key = f"F{self.bind_list.count() + 1}"
            self.bind_list.add_bind(key, name.strip())
            self._save_overlay()

    # ─── Position ──────────────────────────────────

    def _change_position(self):
        """Активирует режим перемещения overlay на экране."""
        if not self.overlay:
            return
        self.overlay.start_positioning()

    # ─── Sync binds from BinderPage ────────────────

    def _sync_binds_from_binder(self):
        """Загружает текущие бинды из BinderPage и обновляет overlay."""
        if not self.binder_page:
            return

        binders = self.binder_page._get_binders()
        display_binds = []
        for b in binders:
            hk = b.get("hotkey", "").strip()
            name = b.get("name", "").strip()
            if hk and name:
                display_binds.append({"key": hk, "name": name})

        self.overlay_cfg["binds"] = display_binds
        # Обновляем список в UI
        self._refresh_bind_list(display_binds)
        # Обновляем overlay — даже если пустой (чтобы скрыть старые)
        if self.overlay:
            self.overlay.set_binds(display_binds)
        self._update_preview()
        self._save_data()

    def _refresh_bind_list(self, binds):
        """Перезаполняет QListWidget новыми биндами."""
        self.bind_list.clear()
        for b in binds:
            self.bind_list.add_bind(b["key"], b["name"])

    # ─── Apply overlay settings ────────────────────

    def _apply_overlay_settings(self):
        """Применяет все сохранённые настройки к overlay."""
        if not self.overlay:
            return
        self.overlay.set_enabled(self.overlay_cfg.get("enabled", True))
        self.overlay.set_text_size(self.overlay_cfg.get("text_size", 14))
        self.overlay.set_text_color(self.overlay_cfg.get("text_color", "#FFFFFF"))
        self.overlay.set_bg_opacity(self.overlay_cfg.get("bg_opacity", 30))
        self.overlay.set_alignment(self.overlay_cfg.get("alignment", "left"))
        self.overlay.set_binds(self.overlay_cfg.get("binds", []))
        self.overlay.set_overlay_position(
            self.overlay_cfg.get("overlay_x", 800),
            self.overlay_cfg.get("overlay_y", 100),
            self.overlay_cfg.get("overlay_screen", ""),
        )

    # ─── Preview update ────────────────────────────

    def _update_preview(self):
        """Обновляет preview card с текущими настройками."""
        binds = self.overlay_cfg.get("binds", [])
        text_size = self.overlay_cfg.get("text_size", 14)
        text_color = self.overlay_cfg.get("text_color", "#FFFFFF")
        alignment = self._text_to_align(self.align_row.combo.currentText()) if hasattr(self, 'align_row') else "left"
        bg_opacity = self.overlay_cfg.get("bg_opacity", 30)

        align_map = {
            "left": Qt.AlignmentFlag.AlignLeft,
            "center": Qt.AlignmentFlag.AlignCenter,
            "right": Qt.AlignmentFlag.AlignRight,
        }
        self.preview.set_data(binds, text_size, text_color, align_map.get(alignment, Qt.AlignmentFlag.AlignLeft), bg_opacity)

    # ─── Save ──────────────────────────────────────

    def _save_data(self):
        """Сохраняет data.json."""
        self.save_cb()

    # ─── Helpers ───────────────────────────────────

    def _align_to_text(self, align):
        return {"left": "От левого края", "center": "По центру", "right": "От правого края"}.get(
            align, "От левого края"
        )

    def _text_to_align(self, text):
        return {"От левого края": "left", "По центру": "center", "От правого края": "right"}.get(
            text, "left"
        )
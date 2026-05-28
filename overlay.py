"""Минималистичный overlay — только бинды, прозрачный фон, без взаимодействия."""
from PyQt6.QtCore import Qt, QRectF, pyqtSignal, QPoint, QTimer, QRect
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QFont, QFontMetrics, QPen, QCursor, QGuiApplication
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QApplication,
    QScrollArea, QFrame, QSizePolicy,
)


FONT_FAMILY = "Segoe UI"
ITEM_GAP = 10
PADDING = 4
MIN_WIDTH = 250
MAX_WIDTH = 600
EDIT_MODE_RESIZE = 8


class OverlayWindow(QWidget):
    """Минималистичный overlay — только хоткеи, прозрачный фон,
    неактивен для мыши в обычном режиме.

    Ширина рассчитывается ТОЛЬКО по содержимому биндеров.
    Resize-черта в edit mode рисуется поверх, не влияя на layout.
    """

    position_changed = pyqtSignal(int, int, str)
    positioning_cancelled = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self._enabled = False
        self._binds = []
        self._text_size = 10
        self._alignment = "center"

        self._positioning_mode = False
        self._dragging = False
        self._drag_offset = None
        self._positioning_timer = QTimer(self)
        self._positioning_timer.timeout.connect(self._follow_cursor)
        self._positioning_timer.setInterval(16)

        self._suppress_geometry_events = True

        screen = QApplication.primaryScreen()
        if screen:
            self._overlay_x = screen.availableGeometry().width() - 200
            self._overlay_y = 80
            self._overlay_screen_name = screen.name()
        else:
            self._overlay_x = 800
            self._overlay_y = 80
            self._overlay_screen_name = ""

        self._overlay_width = 420
        self._user_width = 0
        self.setMinimumSize(MIN_WIDTH, 40)
        self.setMaximumWidth(MAX_WIDTH)
        self.resize(self._overlay_width, 40)
        self.move(self._overlay_x, self._overlay_y)

        # Scroll
        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(False)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollArea > QWidget > QWidget { background: transparent; }
            QScrollBar:vertical { background: transparent; width: 3px; }
            QScrollBar::handle:vertical {
                background: rgba(255,255,255,0.3);
                border-radius: 1px; min-height: 20px;
            }
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical { height: 0; background: none; }
        """)
        self._scroll.viewport().setStyleSheet("background: transparent; border: none;")

        # Content
        self._content = QWidget()
        self._content.setStyleSheet("background: transparent;")
        self._layout = QVBoxLayout(self._content)
        self._layout.setContentsMargins(PADDING, PADDING, PADDING, PADDING)
        self._layout.setSpacing(ITEM_GAP)
        self._layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self._scroll.setWidget(self._content)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._scroll, 1)

        self._suppress_geometry_events = False

    def _refresh_geometry(self):
        self._content.adjustSize()
        self._content.updateGeometry()

        self._scroll.widget().adjustSize()
        self._scroll.widget().updateGeometry()

        self._scroll.viewport().update()
        self._scroll.viewport().repaint()

        self._scroll.updateGeometry()

        self.layout().invalidate()
        self.layout().activate()

        self.updateGeometry()
        self.repaint()

        QApplication.processEvents()

    def resize(self, *args):
        super().resize(*args)
        if not self._suppress_geometry_events:
            self._refresh_geometry()

    def move(self, *args):
        super().move(*args)
        if not self._suppress_geometry_events:
            self._refresh_geometry()

    def _calculate_overlay_width(self):
        """Вычисляет ширину overlay строго по контенту биндеров,
        без учёта resize-черты."""
        if not self._binds:
            return max(MIN_WIDTH, self._user_width)
        font_key = QFont(FONT_FAMILY, self._text_size, QFont.Weight.DemiBold)
        font_name = QFont(FONT_FAMILY, self._text_size)
        fm_key = QFontMetrics(font_key)
        fm_name = QFontMetrics(font_name)
        max_text_w = 0
        for b in self._binds:
            key = b.get("key", "")
            name = b.get("name", "")
            if key:
                max_text_w = max(max_text_w, fm_key.horizontalAdvance(key))
            if name:
                max_text_w = max(max_text_w, fm_name.horizontalAdvance(name))
        desired = max_text_w + PADDING * 2
        if self._user_width:
            desired = max(desired, self._user_width)
        return max(MIN_WIDTH, min(desired, MAX_WIDTH))

    def _calculate_overlay_height(self):
        """Возвращает реальную высоту контента через layout sizeHint."""
        if not self._binds:
            return 40
        self._content.layout().activate()
        return self._content.layout().sizeHint().height()

    def _update_display(self):
        """Перестраивает содержимое overlay с адаптивной высотой и шириной."""
        try:
            self._suppress_geometry_events = True

            # Запоминаем точную логическую позицию ДО любых resize
            logical_x, logical_y = self._overlay_x, self._overlay_y

            while self._layout.count():
                item = self._layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            if not self._enabled or not self._binds:
                self.hide()
                return

            self._overlay_width = self._calculate_overlay_width()
            screen = QApplication.primaryScreen()
            max_h = int(screen.availableGeometry().height() * 0.75) if screen else 600

            for b in self._binds:
                item = self._create_item(b)
                self._layout.addWidget(item)

            self._content.show()
            self._scroll.show()

            self.setMinimumWidth(MIN_WIDTH)
            self.setMaximumWidth(MAX_WIDTH)
            self.setMinimumHeight(40)
            self.setMaximumHeight(max_h)

            # Сначала показываем окно — все resize ТОЛЬКО после show
            self.show()
            self.raise_()

            # Только теперь делаем resize — окно уже видимо
            self._content.setMinimumHeight(0)
            self._content.setMaximumHeight(16777215)
            self.resize(self._overlay_width, max_h)
            self.layout().activate()

            content_h = self._calculate_overlay_height()
            new_h = max(min(content_h, max_h), 40)

            self.resize(self._overlay_width, new_h)
            self._scroll.ensureVisible(0, 0)

            # Если scrollbar появился, viewport сузился — пересчитаем высоту ещё раз
            if self._scroll.verticalScrollBar().isVisible():
                self.layout().activate()
                content_h = self._calculate_overlay_height()
                new_h = max(min(content_h, max_h), 40)
                self.resize(self._overlay_width, new_h)
                self._scroll.ensureVisible(0, 0)

            content_h = self._calculate_overlay_height()
            self._content.resize(self._overlay_width, content_h)

            # Ставим окно на точную позицию
            super(OverlayWindow, self).move(logical_x, logical_y)
            self.update()

        finally:
            self._suppress_geometry_events = False

    def _get_align_flag(self):
        if self._alignment == "left":
            return Qt.AlignmentFlag.AlignLeft
        elif self._alignment == "right":
            return Qt.AlignmentFlag.AlignRight
        else:
            return Qt.AlignmentFlag.AlignCenter

    def _create_item(self, b: dict) -> QWidget:
        """Создаёт [HOTKEY] + название с динамическим выравниванием."""
        container = QWidget()
        container.setStyleSheet("background: transparent;")
        container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        lay = QVBoxLayout(container)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(1)

        hotkey = b.get("key", "")
        name = b.get("name", "")
        fs = self._text_size
        af = self._get_align_flag()

        if hotkey:
            key_lbl = QLabel(hotkey)
            key_lbl.setAlignment(af)
            key_lbl.setWordWrap(False)
            key_lbl.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
            key_lbl.setStyleSheet(f"""
                color: rgba(255,255,255,0.9);
                font-size: {fs}px;
                font-weight: 700;
                background: transparent;
                border: none;
                padding: 0;
            """)
            key_lbl.setFont(QFont(FONT_FAMILY, fs, QFont.Weight.DemiBold))
            key_lbl.adjustSize()
            lay.addWidget(key_lbl)

        if name:
            name_lbl = QLabel(name)
            name_lbl.setAlignment(af)
            name_lbl.setWordWrap(False)
            name_lbl.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
            name_lbl.setStyleSheet(f"""
                color: rgba(255,255,255,0.75);
                font-size: {fs}px;
                font-weight: 400;
                background: transparent;
                border: none;
                padding: 0;
            """)
            name_lbl.setFont(QFont(FONT_FAMILY, fs))
            name_lbl.adjustSize()
            lay.addWidget(name_lbl)

        return container

    def paintEvent(self, event):
        # Небольшая заливка для Windows hit-test, иначе frameless окно
        # с полностью прозрачным фоном не получает mouse events.
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 1))

        # Resize-черта в edit mode — рисуется поверх, не влияет на layout
        if self._positioning_mode:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor(255, 255, 255, 80), 2)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)

            w = self.width()
            h = self.height()
            # Вертикальная черта справа
            x = w - 3
            painter.drawLine(x, 10, x, h - 10)

            # Маленькая ручка посередине
            handle_y = h // 2
            painter.drawRect(w - 7, handle_y - 6, 4, 12)

    # ─── Public API ──────────────────────────────────

    def set_text_size(self, size: int):
        self._text_size = max(6, min(24, size))
        self._update_display()

    def set_overlay_width(self, width: int):
        self._user_width = max(MIN_WIDTH, min(MAX_WIDTH, width))
        self._update_display()

    def set_alignment(self, align: str):
        """Меняет выравнивание: left, center, right. Обновляет overlay instantly."""
        if align in ("left", "center", "right"):
            self._alignment = align
            self._update_display()

    def set_binds(self, binds: list):
        self._binds = binds
        self._update_display()

    def set_enabled(self, enabled: bool):
        self._enabled = enabled
        if not enabled:
            self.hide()
        else:
            self._update_display()

    def set_text_color(self, color: str):
        pass

    def set_bg_opacity(self, opacity: int):
        pass

    def set_overlay_position(self, x: int, y: int, screen_name: str = ""):
        # Legacy: старые сохранённые координаты — физические пиксели (с DPI).
        # Приводим к логическим, если координаты явно выходят за пределы экрана.
        primary = QApplication.primaryScreen()
        if primary:
            dpr = primary.devicePixelRatio()
            max_logical_w = primary.availableGeometry().width()
            if dpr > 1.0 and x > max_logical_w:
                x = int(x / dpr)
                y = int(y / dpr)
        self._overlay_x = x
        self._overlay_y = y
        self._overlay_screen_name = screen_name
        self._restore_position(x, y, screen_name)

    def _restore_position(self, x: int, y: int, screen_name: str = ""):
        """Перемещает окно в указанные логические координаты (x, y),
        с учётом границ экрана. Использует super().move() чтобы
        не вызывать _refresh_geometry с processEvents."""
        target_screen = None
        if screen_name:
            for s in QGuiApplication.screens():
                if s.name() == screen_name:
                    target_screen = s
                    break
        if not target_screen:
            target_screen = QGuiApplication.screenAt(QPoint(x, y))
        if not target_screen:
            target_screen = QApplication.primaryScreen()
        if not target_screen:
            super(OverlayWindow, self).move(x, y)
            return

        geo = target_screen.availableGeometry()
        w = self.width()
        h = self.height()

        new_x = max(geo.left(), min(x, geo.right() - w))
        new_y = max(geo.top(), min(y, geo.bottom() - h))

        if w > geo.width():
            new_x = geo.left()
        if h > geo.height():
            new_y = geo.top()

        super(OverlayWindow, self).move(new_x, new_y)

        self._overlay_x = new_x
        self._overlay_y = new_y
        self._overlay_screen_name = target_screen.name()

    def get_overlay_position(self):
        geo = self.geometry()
        screen = QGuiApplication.screenAt(geo.center())
        if not screen:
            screen = self.screen() or QApplication.primaryScreen()
        return geo.x(), geo.y(), screen.name() if screen else ""

    def show_overlay(self):
        if self._enabled and self._binds:
            self.show()
            self.raise_()

    def hide_overlay(self):
        self.hide()

    # ─── Positioning Mode ──────────────────────────

    def is_positioning(self) -> bool:
        return self._positioning_mode

    def _follow_cursor(self):
        if not self._positioning_mode:
            return
        cursor_pos = QCursor.pos()
        new_x = cursor_pos.x() - self.width() // 2
        new_y = cursor_pos.y() - 10
        self.move(new_x, new_y)

    def start_positioning(self):
        self._update_display()
        self._positioning_mode = True
        self._dragging = True
        self._drag_offset = QPoint(self.width() // 2, 0)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.show()
        self.raise_()
        self._follow_cursor()
        self._positioning_timer.start()
        self.update()

    def stop_positioning(self, save=True):
        self._positioning_timer.stop()
        self._content.adjustSize()
        self._scroll.widget().adjustSize()

        self.layout().invalidate()
        self.layout().activate()

        self.updateGeometry()
        self.repaint()

        QApplication.processEvents()
        self._positioning_mode = False
        self._dragging = False
        self._drag_offset = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        if save:
            self._overlay_x, self._overlay_y, self._overlay_screen_name = self.get_overlay_position()
            self.position_changed.emit(self._overlay_x, self._overlay_y, self._overlay_screen_name)
        self.show()
        self.update()

    def cancel_positioning(self):
        if self._positioning_mode:
            self._positioning_timer.stop()
            self._restore_position(self._overlay_x, self._overlay_y, self._overlay_screen_name)
            self.stop_positioning(save=False)
            self.positioning_cancelled.emit()

    def mousePressEvent(self, event):
        if self._positioning_mode and event.button() == Qt.MouseButton.LeftButton:
            self._positioning_timer.stop()
            self._overlay_x, self._overlay_y, self._overlay_screen_name = self.get_overlay_position()
            self.position_changed.emit(self._overlay_x, self._overlay_y, self._overlay_screen_name)
            self.stop_positioning(save=True)
            event.accept()

    def mouseMoveEvent(self, event):
        pass

    def mouseReleaseEvent(self, event):
        pass

    def keyPressEvent(self, event):
        if self._positioning_mode:
            if event.key() == Qt.Key.Key_Escape:
                self.cancel_positioning()
                event.accept()
                return
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._positioning_timer.stop()
                self._overlay_x, self._overlay_y, self._overlay_screen_name = self.get_overlay_position()
                self.position_changed.emit(self._overlay_x, self._overlay_y, self._overlay_screen_name)
                self.stop_positioning(save=True)
                event.accept()
                return
        super().keyPressEvent(event)
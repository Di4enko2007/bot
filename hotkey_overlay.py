"""Advanced Hotkey Overlay with full customization.

Features:
  - Dark overlay background covering full screen
  - Draggable hotkey panel
  - Size adjustment (0.5x, 0.75x, 1x, 1.25x, 1.5x)
  - Alignment control (left, center, right)
  - ESC to save position
  - Persistent position & settings storage
"""
from PyQt6.QtCore import Qt, QTimer, QPoint, QRect, QSize, pyqtSignal
from PyQt6.QtGui import (
    QColor, QPainter, QPainterPath, QFont, QFontMetrics,
    QGuiApplication, QCursor,
)
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QApplication, QGraphicsOpacityEffect,
)

FONT_FAMILY = "Segoe UI"

# Scale presets matching toast_widget.py
SCALE_PRESETS = {
    0.50: {"width": 220, "title_size": 11, "msg_size": 10, "radius": 8},
    0.75: {"width": 270, "title_size": 12, "msg_size": 11, "radius": 9},
    1.00: {"width": 320, "title_size": 13, "msg_size": 12, "radius": 10},
    1.25: {"width": 380, "title_size": 15, "msg_size": 13, "radius": 11},
    1.50: {"width": 450, "title_size": 17, "msg_size": 14, "radius": 12},
}


class HotkeysPanel(QFrame):
    """Панель с отображением горячих клавиш."""
    
    def __init__(self, binds: list, scale: float = 1.0, alignment: str = "left"):
        super().__init__()
        
        self._binds = binds
        self._scale = self._normalize_scale(scale)
        self._alignment = alignment
        
        preset = SCALE_PRESETS[self._scale]
        self._width = preset["width"]
        self._title_size = preset["title_size"]
        self._radius = preset["radius"]
        
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        
        # Основной контейнер
        self.setStyleSheet("background: transparent; border: none;")
        self.setFixedWidth(self._width)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        
        # Добавляем биндеры
        for bind in self._binds:
            key = bind.get("key", "")
            name = bind.get("name", "")
            if key and name:
                self._add_bind_row(layout, key, name)
        
        layout.addStretch()
        self.adjustSize()
    
    def _normalize_scale(self, scale: float) -> float:
        """Приводит масштаб к ближайшему preset."""
        scale = max(0.5, min(1.5, scale))
        keys = sorted(SCALE_PRESETS.keys())
        return min(keys, key=lambda k: abs(k - scale))
    
    def _add_bind_row(self, layout, key: str, name: str):
        """Добавляет одну строку биндера."""
        row = QWidget()
        row.setStyleSheet("background: transparent;")
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(8)
        
        # Горячая клавиша (кнопочка)
        key_btn = QFrame()
        key_btn.setStyleSheet(f"""
            QFrame {{
                background: rgba(59, 130, 246, 0.2);
                border: 1px solid rgba(59, 130, 246, 0.4);
                border-radius: 6px;
                padding: 4px 8px;
            }}
        """)
        key_layout = QHBoxLayout(key_btn)
        key_layout.setContentsMargins(0, 0, 0, 0)
        
        key_label = QLabel(key)
        key_label.setStyleSheet(f"""
            color: rgba(255, 255, 255, 0.95);
            font-size: {self._title_size}px;
            font-weight: 700;
            background: transparent;
            border: none;
        """)
        key_label.setFont(QFont(FONT_FAMILY, self._title_size, QFont.Weight.Bold))
        key_layout.addWidget(key_label)
        key_btn.setFixedWidth(48)
        
        row_layout.addWidget(key_btn)
        
        # Название биндера
        name_label = QLabel(name)
        name_label.setStyleSheet(f"""
            color: rgba(255, 255, 255, 0.75);
            font-size: {self._title_size - 1}px;
            font-weight: 400;
            background: transparent;
            border: none;
        """)
        name_label.setFont(QFont(FONT_FAMILY, self._title_size - 1))
        name_label.setWordWrap(False)
        
        row_layout.addWidget(name_label, 1)
        row_layout.addStretch()
        
        layout.addWidget(row)
    
    def paintEvent(self, event):
        """Рисует фон панели."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Полупрозрачный тёмный фон с закруглениями
        path = QPainterPath()
        path.addRoundedRect(self.rect(), self._radius, self._radius)
        
        painter.setBrush(QColor(15, 15, 25, 220))
        painter.setPen(QColor(255, 255, 255, 15))
        painter.drawPath(path)
        
        # Акцентная полоска сверху
        painter.setBrush(QColor(59, 130, 246))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(
            QRect(0, 0, self.width(), 3),
            0, 0
        )
        
        painter.end()
    
    def get_alignment_flag(self):
        """Возвращает флаг выравнивания Qt."""
        if self._alignment == "left":
            return Qt.AlignmentFlag.AlignLeft
        elif self._alignment == "right":
            return Qt.AlignmentFlag.AlignRight
        return Qt.AlignmentFlag.AlignHCenter


class HotkeyOverlay(QWidget):
    """Главное overlay окно с настройками и управлением."""
    
    position_saved = pyqtSignal(int, int, str)  # x, y, screen_name
    
    def __init__(self):
        super().__init__()
        
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        
        # Состояние
        self._enabled = True
        self._binds = []
        self._scale = 1.0
        self._alignment = "left"
        self._panel = None
        self._editing_mode = False
        self._drag_offset = None
        self._last_pos = QPoint(100, 100)
        self._last_screen = ""
        
        # Полноэкранный тёмный фон в режиме редактирования
        self._bg_overlay = QWidget(self)
        self._bg_overlay.setStyleSheet("background: rgba(0, 0, 0, 120);")
        self._bg_overlay.hide()
        
        # Обработчик клавиш
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    
    def setup(self, binds: list, scale: float = 1.0, alignment: str = "left",
              position: tuple = None):
        """Настраивает overlay с начальными параметрами."""
        self._binds = binds
        self._scale = scale
        self._alignment = alignment
        
        # Позиция по умолчанию
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            if position:
                self._last_pos = QPoint(position[0], position[1])
                self._last_screen = position[2] if len(position) > 2 else ""
            else:
                self._last_pos = QPoint(geo.right() - 350, geo.top() + 80)
                self._last_screen = screen.name()
        
        self._create_panel()
        self._position_panel()
    
    def _create_panel(self):
        """Создаёт панель с биндерами."""
        if self._panel:
            self._panel.deleteLater()
        
        self._panel = HotkeysPanel(self._binds, self._scale, self._alignment)
        self._panel.move(self._last_pos)
        
        if self._enabled:
            self._panel.show()
            self._panel.raise_()
    
    def _position_panel(self):
        """Позиционирует панель с учётом выравнивания."""
        if not self._panel:
            return
        
        screen = self._get_target_screen()
        if not screen:
            return
        
        geo = screen.availableGeometry()
        panel_w = self._panel.width()
        panel_h = self._panel.height()
        
        # Вычисляем X в зависимости от выравнивания
        offset = 20
        if self._alignment == "left":
            x = geo.left() + offset
        elif self._alignment == "right":
            x = geo.right() - panel_w - offset
        else:  # center
            x = geo.left() + (geo.width() - panel_w) // 2
        
        # Y от текущей позиции или по умолчанию сверху
        y = self._last_pos.y()
        
        # Ограничиваем границами экрана
        x = max(geo.left(), min(x, geo.right() - panel_w))
        y = max(geo.top(), min(y, geo.bottom() - panel_h))
        
        self._panel.move(x, y)
        self._last_pos = QPoint(x, y)
    
    def _get_target_screen(self):
        """Получает целевой экран."""
        if self._last_screen:
            for s in QGuiApplication.screens():
                if s.name() == self._last_screen:
                    return s
        
        # Fallback на экран под курсором
        screen = QGuiApplication.screenAt(QCursor.pos())
        if screen:
            self._last_screen = screen.name()
            return screen
        
        return QApplication.primaryScreen()
    
    def start_editing(self):
        """Запускает режим редактирования позиции."""
        if self._editing_mode:
            return
        
        self._editing_mode = True
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        
        if self._panel:
            self._panel.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            self._panel.setCursor(Qt.CursorShape.ClosedHandCursor)
        
        # Показываем полноэкранный оверлей
        self._bg_overlay.setGeometry(QApplication.instance().desktop().geometry())
        self._bg_overlay.show()
        self._bg_overlay.raise_()
        
        if self._panel:
            self._panel.show()
            self._panel.raise_()
        
        self.setFocus()
    
    def stop_editing(self, save: bool = True):
        """Завершает режим редактирования."""
        if not self._editing_mode:
            return
        
        self._editing_mode = False
        
        # Скрываем фон
        self._bg_overlay.hide()
        
        if self._panel:
            self._panel.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            self._panel.setCursor(Qt.CursorShape.ArrowCursor)
        
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        
        # Сохраняем позицию
        if save and self._panel:
            pos = self._panel.pos()
            screen = self._get_target_screen()
            self._last_pos = pos
            self._last_screen = screen.name() if screen else ""
            self.position_saved.emit(pos.x(), pos.y(), self._last_screen)
        
        if self._panel:
            self._panel.show()
            self._panel.raise_()
    
    def update_binds(self, binds: list):
        """Обновляет список биндеров."""
        self._binds = binds
        self._create_panel()
        self._position_panel()
    
    def set_scale(self, scale: float):
        """Устанавливает масштаб."""
        self._scale = scale
        self._create_panel()
        self._position_panel()
    
    def set_alignment(self, alignment: str):
        """Устанавливает выравнивание (left, center, right)."""
        if alignment in ("left", "center", "right"):
            self._alignment = alignment
            self._position_panel()
    
    def set_enabled(self, enabled: bool):
        """Включает/отключает overlay."""
        self._enabled = enabled
        if self._panel:
            if enabled:
                self._panel.show()
            else:
                self._panel.hide()
    
    def get_position(self) -> tuple:
        """Возвращает (x, y, screen_name)."""
        if self._panel:
            pos = self._panel.pos()
            return (pos.x(), pos.y(), self._last_screen)
        return (self._last_pos.x(), self._last_pos.y(), self._last_screen)
    
    def show_editing(self):
        """Показывает panel для редактирования с поддержкой drag."""
        self.start_editing()
    
    def keyPressEvent(self, event):
        """Обработчик клавиш."""
        if self._editing_mode:
            if event.key() == Qt.Key.Key_Escape:
                self.stop_editing(save=True)
                event.accept()
                return
            elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.stop_editing(save=True)
                event.accept()
                return
        
        super().keyPressEvent(event)
    
    def mousePressEvent(self, event):
        """Начало перетаскивания."""
        if self._editing_mode and event.button() == Qt.MouseButton.LeftButton:
            if self._panel:
                self._drag_offset = event.pos() - self._panel.pos()
                event.accept()
    
    def mouseMoveEvent(self, event):
        """Перетаскивание панели."""
        if self._editing_mode and self._drag_offset is not None and self._panel:
            new_pos = event.globalPosition().toPoint() - self._drag_offset
            self._panel.move(new_pos)
            event.accept()
    
    def mouseReleaseEvent(self, event):
        """Конец перетаскивания."""
        self._drag_offset = None
    
    def paintEvent(self, event):
        """Рисует прозрачный фон."""
        if self._editing_mode:
            painter = QPainter(self)
            painter.fillRect(self.rect(), QColor(0, 0, 0, 1))
            painter.end()

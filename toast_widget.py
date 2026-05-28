"""ToastWidget — отдельное окно уведомления поверх всех окон Windows.

Gaming-overlay стиль:
  - полупрозрачный тёмный фон
  - безрамное окно поверх всех окон
  - не перехватывает фокус и клики
  - плавная fade-in / fade-out анимация
  - поддержка DPI scaling и multi-monitor
"""
from PyQt6.QtCore import (
    Qt, QPropertyAnimation, QEasingCurve, QPoint, QTimer,
    QRect, pyqtSignal,
)
from PyQt6.QtGui import QColor, QPainter, QFont, QFontMetrics, QGuiApplication
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QApplication,
    QFrame, QGraphicsOpacityEffect,
)

FONT_FAMILY = "Segoe UI"

# Типы уведомлений с иконками и цветами
TOAST_TYPES = {
    "success": {"icon": "✓", "accent": "#10b981"},
    "info":    {"icon": "ℹ", "accent": "#3b82f6"},
    "warning": {"icon": "⚠", "accent": "#f59e0b"},
    "error":   {"icon": "✗", "accent": "#ef4444"},
    "screenshot": {"icon": "📸", "accent": "#8b5cf6"},
}


class ToastWidget(QFrame):
    """Одно всплывающее уведомление в виде отдельного overlay-окна."""

    closed = pyqtSignal(object)  # self

    # Preset размеров по scale (ширина, шрифты, иконка)
    SCALE_PRESETS = {
        0.50: {"width": 260, "title_size": 11, "msg_size": 10, "icon_size": 26, "icon_font": 13, "radius": 8},
        0.75: {"width": 310, "title_size": 12, "msg_size": 11, "icon_size": 30, "icon_font": 14, "radius": 9},
        1.00: {"width": 360, "title_size": 13, "msg_size": 11, "icon_size": 34, "icon_font": 16, "radius": 10},
        1.25: {"width": 430, "title_size": 15, "msg_size": 13, "icon_size": 40, "icon_font": 18, "radius": 11},
        1.50: {"width": 500, "title_size": 17, "msg_size": 14, "icon_size": 46, "icon_font": 20, "radius": 12},
    }

    def __init__(
        self,
        title: str = "",
        message: str = "",
        toast_type: str = "info",
        duration_ms: int = 3500,
        scale: float = 1.0,
        parent=None,
    ):
        super().__init__(parent)

        # ── Параметры ──
        self._title = title
        self._message = message
        self._toast_type = toast_type if toast_type in TOAST_TYPES else "info"
        self._duration_ms = max(1000, duration_ms)

        # Нормализуем scale до ближайшего preset
        scale = max(0.5, min(1.5, scale))
        keys = sorted(self.SCALE_PRESETS.keys())
        self._scale = min(keys, key=lambda k: abs(k - scale))
        preset = self.SCALE_PRESETS[self._scale]
        self._toast_width = preset["width"]
        self._title_size = preset["title_size"]
        self._msg_size = preset["msg_size"]
        self._icon_size = preset["icon_size"]
        self._icon_font = preset["icon_font"]

        self._closing = False

        # ── Флаги окна ──
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self.setFixedWidth(self._toast_width)

        # ── Эффект прозрачности для анимации ──
        self._opacity_effect = QGraphicsOpacityEffect(self)
        self._opacity_effect.setOpacity(0.0)
        self.setGraphicsEffect(self._opacity_effect)

        # ── Сборка UI ──
        self._build_ui()

        # ── Анимация появления ──
        self._fade_in = QPropertyAnimation(self._opacity_effect, b"opacity", self)
        self._fade_in.setDuration(250)
        self._fade_in.setStartValue(0.0)
        self._fade_in.setEndValue(1.0)
        self._fade_in.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_in.finished.connect(self._on_fade_in_finished)

        # ── Анимация исчезновения ──
        self._fade_out = QPropertyAnimation(self._opacity_effect, b"opacity", self)
        self._fade_out.setDuration(300)
        self._fade_out.setStartValue(1.0)
        self._fade_out.setEndValue(0.0)
        self._fade_out.setEasingCurve(QEasingCurve.Type.InCubic)
        self._fade_out.finished.connect(self._on_fade_out_finished)

        # ── Таймер автоматического скрытия ──
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.start_fade_out)

    def _build_ui(self):
        """Собирает визуальный контент уведомления."""
        type_cfg = TOAST_TYPES[self._toast_type]
        accent = type_cfg["accent"]
        icon_char = type_cfg["icon"]
        radius = self.SCALE_PRESETS[self._scale]["radius"]

        # Main container
        self.setStyleSheet(f"""
            ToastWidget {{
                background: rgba(15, 15, 25, 220);
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: {radius}px;
            }}
        """)

        # Root layout
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Акцентная полоска сверху ──
        accent_bar = QFrame()
        accent_bar.setFixedHeight(3)
        accent_bar.setStyleSheet(f"background: {accent}; border: none; border-radius: 0px;")
        root.addWidget(accent_bar)

        # ── Content area ──
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        content_layout = QHBoxLayout(content)
        content_layout.setContentsMargins(14, 10, 14, 10)
        content_layout.setSpacing(10)

        # Иконка (круглая)
        icon_label = QLabel(icon_char)
        ics = self._icon_size
        icon_label.setFixedSize(ics, ics)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setStyleSheet(f"""
            font-size: {self._icon_font}px;
            background: {accent}22;
            color: {accent};
            border-radius: {ics // 2}px;
            font-weight: 700;
        """)
        content_layout.addWidget(icon_label, 0, Qt.AlignmentFlag.AlignTop)

        # Текстовая колонка
        text_col = QVBoxLayout()
        text_col.setSpacing(2)

        # Заголовок
        title_label = QLabel(self._title)
        title_label.setWordWrap(True)
        title_label.setStyleSheet(f"""
            font-size: {self._title_size}px;
            font-weight: 700;
            color: rgba(255, 255, 255, 0.95);
            background: transparent;
            border: none;
            padding: 0;
        """)
        title_label.setFont(QFont(FONT_FAMILY, self._title_size, QFont.Weight.Bold))
        text_col.addWidget(title_label)

        # Сообщение
        if self._message:
            msg_label = QLabel(self._message)
            msg_label.setWordWrap(True)
            msg_label.setStyleSheet(f"""
                font-size: {self._msg_size}px;
                color: rgba(255, 255, 255, 0.65);
                background: transparent;
                border: none;
                padding: 0;
            """)
            msg_label.setFont(QFont(FONT_FAMILY, self._msg_size))
            text_col.addWidget(msg_label)

        content_layout.addLayout(text_col, 1)
        root.addWidget(content)

        # ── Вычисляем высоту по контенту ──
        self.adjustSize()
        self.setFixedHeight(content.sizeHint().height() + 3)

    # ─── Публичное API ──────────────────────────────────

    def show_with_animation(self):
        """Показывает уведомление с fade-in анимацией и запускает таймер."""
        self.show()
        self.raise_()
        self._fade_in.start()

    def start_fade_out(self):
        """Запускает fade-out анимацию."""
        if self._closing:
            return
        self._closing = True
        self._hide_timer.stop()
        self._fade_out.start()

    def dismiss_immediately(self):
        """Мгновенно закрывает уведомление без анимации."""
        self._closing = True
        self._hide_timer.stop()
        self._fade_in.stop()
        self._fade_out.stop()
        self.closed.emit(self)
        self.deleteLater()

    def is_closing(self) -> bool:
        return self._closing

    # ─── Внутренние обработчики ─────────────────────────

    def _on_fade_in_finished(self):
        """После появления запускаем таймер автозакрытия."""
        self._hide_timer.start(self._duration_ms)

    def _on_fade_out_finished(self):
        """После исчезновения удаляем виджет."""
        self.closed.emit(self)
        self.deleteLater()

    # ─── Paint ────────────────────────────

    def paintEvent(self, event):
        """Рисуем фон с закруглениями."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        r, g, b = 15, 15, 25
        painter.setBrush(QColor(r, g, b, 220))
        painter.setPen(QColor(255, 255, 255, 20))
        radius = self.SCALE_PRESETS[self._scale]["radius"]
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), radius, radius)

        painter.end()
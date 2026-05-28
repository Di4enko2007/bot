"""Стилизация QSS под скриншоты — светлая тема, мягкие тени, скруглённые карточки."""

STYLE = """
* { font-family: 'Segoe UI', 'Inter', sans-serif; color: #0f172a; }

QMainWindow, QWidget#root { background: #f3f4f6; }

QFrame#card {
    background: #ffffff;
    border-radius: 24px;
    border: 1px solid #e7ebf3;
    min-height: 0px;
    max-height: 9999px;
}

QFrame#sidebar {
    background: #ffffff;
    border-radius: 24px;
    border: 1px solid #e7ebf3;
}

QLabel#title { font-size: 22px; font-weight: 800; color: #020617; }
QLabel#subtitle { font-size: 11px; color: #64748b; }
QLabel#sectionTitle { font-size: 18px; font-weight: 800; color: #020617; }
QLabel#sectionSubtitle { font-size: 12px; color: #64748b; }
QLabel#cardTitle { font-size: 13px; font-weight: 700; color: #020617; }
QLabel#bigNumber { font-size: 56px; font-weight: 800; color: #111827; letter-spacing: -1px; }
QLabel#pointsUnit { font-size: 14px; color: #6b7280; font-weight: 500; }
QLabel#pointsDelta { font-size: 13px; color: #10b981; font-weight: 600; padding-top: 8px; border-top: 1px solid #f3f4f6; }
QWidget#memoBody {
    background: #ffffff;
}
QWidget#memoRow {
    background: #ffffff;
}
QWidget#memoRowAlt {
    background: #f8fafc;
    border-radius: 8px;
}
QLabel#memoName {
    font-size: 10px;
    color: #475569;
    font-weight: 500;
    background: transparent;
}
QLabel#memoPoints {
    font-size: 10px;
    font-weight: 700;
    color: #047857;
    background-color: #ecfdf5;
    border: 1px solid #d1fae5;
    border-radius: 6px;
    padding: 2px 7px;
}
QFrame#memoDivider {
    background: #eef2f7;
    color: #eef2f7;
    border: none;
    min-height: 1px;
    max-height: 1px;
}
QWidget#actionRow {
    background: transparent;
}
QLabel#actionTime {
    color: #64748b;
    font-size: 11px;
    font-weight: 600;
}
QLabel#actionName {
    font-size: 11px;
    color: #1e293b;
    font-weight: 500;
}
QLabel#actionPoints {
    font-size: 11px;
    color: #059669;
    font-weight: 700;
    background: #f0fdf4;
    border-radius: 8px;
    padding: 3px 8px;
}
QLabel#actionEmpty {
    color: #94a3b8;
    font-size: 11px;
    font-weight: 500;
}
QLabel#muted { color: #64748b; font-size: 11px; }
QLabel#small { color: #64748b; font-size: 10px; }
QLabel#statusOn { color: #10b981; font-size: 12px; font-weight: 600; }
QFrame#toast {
    background: #ffffff;
    border: 1px solid #dbe4f0;
    border-radius: 16px;
}
QLabel#toastIcon {
    background: #dcfce7;
    color: #15803d;
    border-radius: 15px;
    font-size: 16px;
    font-weight: 800;
}
QLabel#toastIconWarn {
    background: #fef3c7;
    color: #b45309;
    border-radius: 15px;
    font-size: 16px;
    font-weight: 800;
}
QLabel#toastTitle {
    color: #020617;
    font-size: 13px;
    font-weight: 800;
}
QLabel#toastSubtitle {
    color: #334155;
    font-size: 11px;
    font-weight: 600;
}
QLabel#toastFolder {
    color: #64748b;
    font-size: 10px;
}

QPushButton#navBtn {
    text-align: left;
    padding: 10px 12px;
    border: none;
    border-radius: 12px;
    background: transparent;
    color: #64748b;
    font-size: 12px;
}
QPushButton#navBtn:hover { background: #f1f5f9; }
QPushButton#navBtnActive {
    text-align: left;
    padding: 10px 12px;
    border: none;
    border-radius: 12px;
    background: #f1f5f9;
    color: #020617;
    font-weight: 700;
    font-size: 12px;
}

QPushButton#primary {
    background: #111827;
    color: white;
    border-radius: 10px;
    padding: 8px 14px;
    font-weight: 700;
    font-size: 11px;
    border: none;
}
QPushButton#primary:hover { background: #1f2937; }

QPushButton#ghost {
    background: #ffffff;
    color: #020617;
    border-radius: 10px;
    padding: 7px 13px;
    border: 1px solid #e5e7eb;
    font-size: 11px;
}
QPushButton#ghost:hover { background: #f9fafb; }

/* Карточки переключения режима (Город/Сендик / Палето) */
QFrame#modeCard {
    border-radius: 16px;
}
QFrame#modeCardActive {
    background: #111827;
    border: 2px solid #111827;
    border-radius: 16px;
}
QFrame#modeCardInactive {
    background: #ffffff;
    border: 2px solid #e5e7eb;
    border-radius: 16px;
}
QFrame#modeCardInactive:hover {
    background: #f9fafb;
    border-color: #d1d5db;
}
QLabel#modeCardTitle {
    font-size: 13px;
    font-weight: 700;
    background: transparent;
}
QLabel#modeCardSubtitle {
    font-size: 10px;
    background: transparent;
}
QPushButton#editorSave {
    background: #111827;
    color: #ffffff;
    border: none;
    border-radius: 10px;
    padding: 8px 16px;
    font-size: 11px;
    font-weight: 800;
}
QPushButton#editorSave:hover { background: #020617; }
QPushButton#editorCancel {
    background: #f8fafc;
    color: #475569;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    padding: 8px 16px;
    font-size: 11px;
    font-weight: 700;
}
QPushButton#editorCancel:hover {
    background: #f1f5f9;
    color: #0f172a;
}
QDialog#hotkeyDialog {
    background: #ffffff;
    border-radius: 18px;
}
QLabel#hotkeyDialogTitle {
    color: #020617;
    font-size: 16px;
    font-weight: 800;
}

QDialog#pointRulesDialog {
    background: #f3f4f6;
    border-radius: 20px;
}
QFrame#pointRuleCard {
    background: #ffffff;
    border: 1px solid #e5e7eb;
    border-radius: 14px;
    min-height: 48px;
    max-height: 48px;
}
QFrame#pointRuleCard QLabel {
    font-size: 12px;
    color: #374151;
    font-weight: 500;
    background: transparent;
}
QSpinBox#pointSpin {
    background: #ffffff;
    border: 1px solid #e5e7eb;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 600;
    color: #111827;
    padding: 2px;
}
QSpinBox#pointSpin::up-button, QSpinBox#pointSpin::down-button {
    width: 0px;
    border: none;
}
QPushButton#pointStepBtn {
    background: #eff6ff;
    color: #3b82f6;
    border: none;
    border-radius: 8px;
    font-size: 16px;
    font-weight: 700;
    min-width: 28px;
    max-width: 28px;
    min-height: 28px;
    max-height: 28px;
}
QPushButton#pointStepBtn:hover {
    background: #dbeafe;
}

QLabel#hotkeyDialogSubtitle {
    color: #64748b;
    font-size: 12px;
}
QLabel#hotkeyPreview {
    background: #f8fafc;
    color: #0f172a;
    border: 1px solid #dbe4f0;
    border-radius: 16px;
    font-size: 24px;
    font-weight: 800;
    padding: 22px;
}

QPushButton#danger {
    background: transparent;
    color: #ef4444;
    border: 1px solid #fecaca;
    border-radius: 10px;
    padding: 8px 14px;
    font-size: 11px;
}
QPushButton#danger:hover { background: #fef2f2; }

QPushButton#quickAction {
    background: #ffffff;
    border: 1px solid #e5e7eb;
    border-radius: 14px;
    padding: 12px;
    text-align: left;
}
QPushButton#quickAction:hover { background: #f9fafb; }

QFrame#statChip {
    background: #ffffff;
    border-radius: 12px;
    border: 1px solid #e5e7eb;
}

QFrame#todayCard {
    background: #ffffff;
    border-radius: 18px;
    border: 1px solid #e7ebf3;
}

QFrame#todayCard QFrame {
    background: transparent;
}


QLabel#todayTitle {
    font-size: 15px;
    font-weight: 900;
    color: #020617;
    padding: 0px 0px 2px 0px;
}

QWidget#todayCard QLabel {
    color: #0f172a;
}



QProgressBar {
    background: #f3f4f6;
    border-radius: 6px;
    border: none;
    height: 8px;
}
QProgressBar::chunk {
    background: #111827;
    border-radius: 6px;
}

QLineEdit, QTextEdit, QComboBox {
    background: #ffffff;
    border: 1px solid #e5e7eb;
    border-radius: 8px;
    padding: 8px 10px;
    color: #111827;
}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus { border-color: #9ca3af; }

QTableWidget {
    background: #ffffff;
    border: 1px solid #e7ebf3;
    border-radius: 12px;
    padding: 4px;
    gridline-color: #f3f4f6;
    color: #111827;
    selection-background-color: #f3f4f6;
    selection-color: #020617;
}
QHeaderView::section {
    background: #ffffff;
    border: none;
    border-bottom: 1px solid #e5e7eb;
    padding: 9px 8px;
    color: #64748b;
    font-weight: 700;
    font-size: 10px;
}
QTableWidget::item { padding: 8px 8px; border-bottom: 1px solid #eef2f7; font-size: 11px; height: 38px; }
QTableWidget#screenshotsTable {
    selection-background-color: #f8fafc;
    selection-color: #0f172a;
}
QTableWidget#screenshotsTable::item:selected {
    background: #f8fafc;
    color: #0f172a;
    border-top: 1px solid #e2e8f0;
    border-bottom: 1px solid #cbd5e1;
    font-weight: 700;
    outline: none;
}
QTableWidget#screenshotsTable::item:focus {
    outline: none;
    border: none;
    border-bottom: 1px solid #cbd5e1;
}

QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 4px 0;
}
QScrollBar::handle:vertical {
    background: #d1d5db;
    border-radius: 3px;
    min-height: 40px;
    margin: 0 1px;
}
QScrollBar::handle:vertical:hover {
    background: #9ca3af;
}
QScrollBar::handle:vertical:pressed {
    background: #6b7280;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
    width: 0;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
}
/* Горизонтальный скролл (на всякий случай) */
QScrollBar:horizontal {
    background: transparent;
    height: 6px;
    margin: 0 4px;
}
QScrollBar::handle:horizontal {
    background: #d1d5db;
    border-radius: 3px;
    min-width: 40px;
    margin: 1px 0;
}
QScrollBar::handle:horizontal:hover {
    background: #9ca3af;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    height: 0;
    width: 0;
}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: none;
}

/* Редактор типа — компактный */
QFrame#typeEditor {
    background: #ffffff;
    border-radius: 10px;
    border: 1px solid #e5e7eb;
}
QLabel#editorTitle {
    font-size: 12px;
    font-weight: 700;
    color: #111827;
}
QLabel#formLabel {
    font-size: 10px;
    font-weight: 600;
    color: #9ca3af;
}
QFrame#editorBranchCity, QFrame#editorBranchOther {
    background: #fafafa;
    border-radius: 8px;
    border: 1px solid #e5e7eb;
}
QFrame#editorBranchCity { border-left: 2px solid #3b82f6; }
QFrame#editorBranchOther { border-left: 2px solid #d97706; }
QLabel#branchBadgeCity, QLabel#branchBadgeOther {
    font-size: 10px;
    font-weight: 700;
    color: #6b7280;
    padding: 0;
    background: transparent;
}
QFrame#typeEditor QLineEdit {
    min-height: 26px;
    max-height: 26px;
    padding: 4px 8px;
    font-size: 11px;
    border-radius: 6px;
    border: 1px solid #e5e7eb;
    background: #ffffff;
}
QFrame#typeEditor QLineEdit:focus { border-color: #9ca3af; }
QPushButton#editorClose {
    background: transparent;
    color: #9ca3af;
    border: none;
    font-size: 14px;
    padding: 2px 6px;
    min-width: 24px;
    max-width: 24px;
}
QPushButton#editorClose:hover { color: #374151; }
QPushButton#editorBrowse {
    background: #ffffff;
    color: #374151;
    border: 1px solid #e5e7eb;
    border-radius: 6px;
    padding: 4px 10px;
    font-size: 10px;
    font-weight: 600;
    min-height: 26px;
    max-height: 26px;
}
QPushButton#editorBrowse:hover { background: #f9fafb; }
QPushButton#editorSave, QPushButton#editorCancel {
    min-height: 28px;
    max-height: 28px;
    padding: 4px 12px;
    font-size: 10px;
    border-radius: 6px;
}

/* ─── BinderPage Modern Styles ─────────────────────────────────── */
QFrame#binderLeftPanel {
    background: #ffffff;
    border: 1px solid #ececf1;
    border-radius: 20px;
}

QFrame#binderRightPanel {
    background: #ffffff;
    border: 1px solid #ececf1;
    border-radius: 20px;
}

QLineEdit#binderSearch {
    background: #f5f5f8;
    border: 1px solid #ececf1;
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 13px;
    color: #1e293b;
}
QLineEdit#binderSearch:focus {
    border: 1px solid #6366f1;
    background: #ffffff;
}

QFrame#binderCard {
    background: #ffffff;
    border: 1px solid #f0f0f5;
    border-radius: 16px;
}
QFrame#binderCard:hover {
    border: 1px solid #6366f1;
    background: #fafaff;
}
QFrame#binderCardSelected {
    background: #f0f0ff;
    border: 1.5px solid #6366f1;
    border-radius: 16px;
}

QFrame#binderEditor {
    background: #ffffff;
    border: 1px solid #ececf1;
    border-radius: 20px;
}

QLabel#binderSectionTitle {
    font-size: 14px;
    font-weight: 700;
    color: #0f172a;
}
QLabel#binderSectionSub {
    font-size: 12px;
    color: #94a3b8;
}
QLabel#binderFieldLabel {
    font-size: 12px;
    font-weight: 600;
    color: #475569;
    padding-left: 2px;
}

QLineEdit#binderInput {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 13px;
    color: #1e293b;
}
QLineEdit#binderInput:focus {
    border: 1px solid #6366f1;
    background: #ffffff;
}

QTextEdit#binderTextEdit {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 13px;
    color: #1e293b;
}
QTextEdit#binderTextEdit:focus {
    border: 1px solid #6366f1;
    background: #ffffff;
}

QFrame#binderMsgCard {
    background: #ffffff;
    border: 1px solid #f0f0f5;
    border-radius: 12px;
}
QFrame#binderMsgCard:hover {
    border: 1px solid #6366f1;
}
QFrame#binderMsgCardSelected {
    background: #f0f0ff;
    border: 1.5px solid #6366f1;
    border-radius: 12px;
}

QCheckBox#binderToggle {
    spacing: 8px;
    font-size: 13px;
    color: #334155;
}
QCheckBox#binderToggle::indicator {
    width: 38px;
    height: 22px;
    border-radius: 11px;
    border: none;
    background: #cbd5e1;
}
QCheckBox#binderToggle::indicator:checked {
    background: #6366f1;
}

QPushButton#binderHotkeyBtn {
    background: #f1f5f9;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 600;
    color: #334155;
}
QPushButton#binderHotkeyBtn:hover {
    background: #e2e8f0;
    border: 1px solid #6366f1;
    color: #6366f1;
}

QPushButton#binderPrimary {
    background: #6366f1;
    color: white;
    border: none;
    border-radius: 10px;
    padding: 10px 20px;
    font-size: 13px;
    font-weight: 600;
}
QPushButton#binderPrimary:hover {
    background: #4f46e5;
}

QPushButton#binderSecondary {
    background: #f1f5f9;
    color: #475569;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    padding: 10px 20px;
    font-size: 13px;
    font-weight: 600;
}
QPushButton#binderSecondary:hover {
    background: #e2e8f0;
    border-color: #cbd5e1;
}

QPushButton#binderDanger {
    background: #fef2f2;
    color: #ef4444;
    border: 1px solid #fecaca;
    border-radius: 10px;
    padding: 10px 20px;
    font-size: 13px;
    font-weight: 600;
}
QPushButton#binderDanger:hover {
    background: #fee2e2;
    border-color: #fca5a5;
}

QPushButton#binderGhost {
    background: transparent;
    color: #64748b;
    border: none;
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 12px;
}
QPushButton#binderGhost:hover {
    background: #f1f5f9;
    color: #334155;
}

QScrollArea#binderScroll {
    background: transparent;
    border: none;
}
QScrollArea#binderScroll QScrollBar:vertical {
    width: 4px;
    background: transparent;
}
QScrollArea#binderScroll QScrollBar::handle:vertical {
    background: #cbd5e1;
    border-radius: 2px;
    min-height: 30px;
}
QScrollArea#binderScroll QScrollBar::add-line:vertical,
QScrollArea#binderScroll QScrollBar::sub-line:vertical {
    height: 0;
}

QSlider#binderSlider::groove:horizontal {
    height: 4px;
    background: #e2e8f0;
    border-radius: 2px;
}
QSlider#binderSlider::handle:horizontal {
    background: #6366f1;
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 8px;
}
QSlider#binderSlider::sub-page:horizontal {
    background: #6366f1;
    border-radius: 2px;
}

QComboBox#binderCombo {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 13px;
    color: #1e293b;
    min-height: 16px;
}
QComboBox#binderCombo:focus {
    border: 1px solid #6366f1;
}
QComboBox#binderCombo::drop-down {
    border: none;
    padding-right: 8px;
}
QComboBox#binderCombo QAbstractItemView {
    background: white;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    padding: 4px;
    selection-background-color: #eef2ff;
    selection-color: #4f46e5;
}

/* ─── Bot Settings Page Styles ─────────────────────────────────── */
QLabel#valueBox {
    background: #ffffff;
    border: 1px solid #e5e7eb;
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 12px;
    font-weight: 600;
    color: #111827;
    min-width: 36px;
}

QSlider#settingsSlider::groove:horizontal {
    height: 4px;
    background: #e5e7eb;
    border-radius: 2px;
}
QSlider#settingsSlider::handle:horizontal {
    background: #3b82f6;
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 8px;
}
QSlider#settingsSlider::sub-page:horizontal {
    background: #3b82f6;
    border-radius: 2px;
}

QListWidget#bindList {
    background: transparent;
    border: none;
    outline: none;
}
QListWidget#bindList::item {
    background: #ffffff;
    border: 1px solid #f3f4f6;
    border-radius: 10px;
    padding: 0px;
    margin-bottom: 6px;
}
QListWidget#bindList::item:selected {
    background: #f9fafb;
    border: 1px solid #e5e7eb;
}
"""

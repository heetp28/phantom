"""Vesper-inspired cyberpunk dark theme stylesheet for Phantom Desktop UI."""

APP_STYLE = """
/* Base Window & Global Reset */
QMainWindow, QWidget#content, QDialog {
    background-color: #0d0f14;
    color: #e2e8f0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
}

/* Sidebar Navigation */
QWidget#sidebar {
    background-color: #12151c;
    border-right: 1px solid #1f2330;
    min-width: 200px;
    max-width: 200px;
}

QLabel#logo {
    font-size: 22px;
    font-weight: 800;
    color: #a78bfa;
    padding: 6px 12px;
    letter-spacing: 1px;
}

QLabel#sidebarSubtitle {
    color: #64748b;
    font-size: 11px;
    padding-left: 14px;
    margin-bottom: 12px;
    text-transform: uppercase;
    font-weight: 600;
}

QPushButton#navButton {
    text-align: left;
    padding: 10px 14px;
    border-radius: 8px;
    border: none;
    background-color: transparent;
    color: #94a3b8;
    font-size: 13px;
    font-weight: 600;
}

QPushButton#navButton:hover {
    background-color: #1a1e29;
    color: #f1f5f9;
}

QPushButton#navButton[active="true"] {
    background-color: #262042;
    color: #c4b5fd;
    border-left: 3px solid #8b5cf6;
}

/* Header & Status Bar */
QWidget#headerBar {
    background-color: #12151c;
    border-bottom: 1px solid #1f2330;
    min-height: 48px;
    max-height: 48px;
}

QLabel#headerTitle {
    font-size: 18px;
    font-weight: 700;
    color: #f8fafc;
}

QLabel#headerSubtitle {
    font-size: 12px;
    color: #64748b;
}

/* Card / Panel */
QFrame#card {
    background-color: #141720;
    border: 1px solid #202534;
    border-radius: 10px;
    padding: 14px;
}

QFrame#card:hover {
    border: 1px solid #2c3347;
}

/* Buttons */
QPushButton {
    background-color: #1c202c;
    color: #e2e8f0;
    border: 1px solid #282f42;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #262c3e;
    border-color: #3b445e;
}

QPushButton:pressed {
    background-color: #161922;
}

QPushButton#primary {
    background-color: #7c3aed;
    color: #ffffff;
    border: 1px solid #8b5cf6;
}

QPushButton#primary:hover {
    background-color: #6d28d9;
}

QPushButton#success {
    background-color: #059669;
    color: #ffffff;
    border: 1px solid #10b981;
}

QPushButton#success:hover {
    background-color: #047857;
}

QPushButton#danger {
    background-color: #dc2626;
    color: #ffffff;
    border: 1px solid #ef4444;
}

QPushButton#danger:hover {
    background-color: #b91c1c;
}

/* Inputs, Lists, and Tables */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox {
    background-color: #10121a;
    color: #f1f5f9;
    border: 1px solid #242a3a;
    border-radius: 6px;
    padding: 8px 12px;
    min-height: 26px;
    font-size: 13px;
    selection-background-color: #7c3aed;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 1px solid #8b5cf6;
    background-color: #131622;
}

QListWidget, QTableWidget, QTreeWidget {
    background-color: #12151c;
    color: #e2e8f0;
    border: 1px solid #202534;
    border-radius: 8px;
    gridline-color: #1a1e29;
    selection-background-color: #25203d;
    selection-color: #e2e8f0;
}

QListWidget::item {
    padding: 8px;
    border-radius: 6px;
    margin: 2px 4px;
}

QListWidget::item:hover {
    background-color: #1a1e29;
}

QListWidget::item:selected {
    background-color: #2b2349;
    border: 1px solid #6d28d9;
}

QHeaderView::section {
    background-color: #161922;
    color: #94a3b8;
    padding: 8px;
    border: none;
    border-bottom: 1px solid #202534;
    font-weight: 700;
}

/* Scrollbars */
QScrollBar:vertical {
    border: none;
    background: #0d0f14;
    width: 8px;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background: #242a3a;
    min-height: 25px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background: #3b445e;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    border: none;
    background: none;
}

/* Tab Widgets */
QTabWidget::pane {
    border: 1px solid #202534;
    background-color: #12151c;
    border-radius: 8px;
}

QTabBar::tab {
    background: #141720;
    color: #94a3b8;
    padding: 9px 18px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 4px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background: #1e2230;
    color: #f1f5f9;
    border-bottom: 2px solid #7c3aed;
}

/* Badges & Pills */
QLabel#pill {
    background-color: #1e2330;
    color: #94a3b8;
    border-radius: 10px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#pillSuccess {
    background-color: rgba(16, 185, 129, 0.15);
    color: #34d399;
    border: 1px solid rgba(16, 185, 129, 0.3);
    border-radius: 10px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#pillDanger {
    background-color: rgba(239, 68, 68, 0.15);
    color: #f87171;
    border: 1px solid rgba(239, 68, 68, 0.3);
    border-radius: 10px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#pillAccent {
    background-color: rgba(124, 58, 237, 0.15);
    color: #c4b5fd;
    border: 1px solid rgba(124, 58, 237, 0.3);
    border-radius: 10px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
}

/* Terminal & Log Viewer */
QPlainTextEdit#terminalView {
    background-color: #08090d;
    color: #10b981;
    font-family: "Cascadia Code", "Consolas", "Courier New", monospace;
    font-size: 12px;
    border: 1px solid #1c202c;
    border-radius: 6px;
}
"""

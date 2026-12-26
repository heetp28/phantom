from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from phantom.core.config import APP_NAME, APP_SUBTITLE, APP_VERSION


class SidebarNavigation(QWidget):
    """Left sidebar navigation panel with badges and active page indicators."""

    page_selected = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sidebar")
        self._buttons: list[QPushButton] = []
        self._current_index = 0
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 16, 10, 16)
        layout.setSpacing(4)

        # Brand Logo
        logo = QLabel(f"👻 {APP_NAME.upper()}")
        logo.setObjectName("logo")
        layout.addWidget(logo)

        subtitle = QLabel(APP_SUBTITLE)
        subtitle.setObjectName("sidebarSubtitle")
        layout.addWidget(subtitle)

        # Navigation Items (Label, Icon, Index)
        nav_items = [
            ("⌂  Dashboard", 0),
            ("▣  Projects", 1),
            ("⌕  Universal Search", 2),
            ("⚡  System & Ports", 3),
            ("🚀  Server Control", 4),
            ("📚  College Library", 5),
            ("🛡️  Backups & Safety", 6),
            ("🤖  Phantom AI", 7),
            ("🎮  Controller", 8),
            ("⚙  Settings", 9),
        ]

        for label, idx in nav_items:
            btn = QPushButton(label)
            btn.setObjectName("navButton")
            btn.setProperty("active", "false")
            btn.clicked.connect(lambda checked=False, i=idx: self.set_active_page(i))
            layout.addWidget(btn)
            self._buttons.append(btn)

        layout.addStretch()

        # Bottom Version & Health
        ver_box = QFrame()
        ver_box.setObjectName("card")
        ver_layout = QVBoxLayout(ver_box)
        ver_layout.setContentsMargins(8, 8, 8, 8)

        ver_lbl = QLabel(f"Phantom v{APP_VERSION}")
        ver_lbl.setStyleSheet("color: #64748b; font-size: 11px; font-weight: bold;")
        status_lbl = QLabel("● Local-First Engine Active")
        status_lbl.setStyleSheet("color: #10b981; font-size: 11px; font-weight: 600;")

        ver_layout.addWidget(ver_lbl)
        ver_layout.addWidget(status_lbl)
        layout.addWidget(ver_box)

        self.set_active_page(0)

    def set_active_page(self, index: int) -> None:
        """Update active button appearance and emit page change signal."""
        self._current_index = index
        for i, btn in enumerate(self._buttons):
            is_active = (i == index)
            btn.setProperty("active", "true" if is_active else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        self.page_selected.emit(index)

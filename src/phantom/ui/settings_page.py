import os
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from phantom.api.routes import get_or_create_pairing_token
from phantom.core.config import (
    DEFAULT_API_HOST,
    DEFAULT_API_PORT,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_URL,
    get_data_directory,
    get_local_ip,
)
from phantom.core.network import trigger_allow_firewall
from phantom.core.database import get_setting, set_setting
from phantom.core.startup import (
    create_desktop_shortcut,
    create_start_menu_shortcut,
    disable_windows_startup,
    enable_windows_startup,
    is_startup_enabled,
)
from phantom.modules.projects.launcher import open_folder


class SettingsPage(QWidget):
    """Spacious, modern application settings page with mobile pairing and uncompressed controls."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()
        self.load_settings()

    def _build_ui(self) -> None:
        # Root layout with fixed header + full-page scroll area to prevent any widget compression
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Top Fixed Action Header Bar
        header_widget = QWidget()
        header_widget.setStyleSheet("""
            QWidget {
                background-color: #12151c;
                border-bottom: 1px solid #1f2330;
            }
        """)
        header_layout = QHBoxLayout(header_widget)
        header_layout.setContentsMargins(28, 16, 28, 16)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Settings & Preferences")
        title.setObjectName("headerTitle")
        title.setStyleSheet("font-size: 18px; font-weight: 800; color: #f8fafc;")

        subtitle = QLabel("Configure developer editors, terminal preferences, phone/LAN companion, and AI models")
        subtitle.setObjectName("headerSubtitle")
        subtitle.setStyleSheet("font-size: 12px; color: #64748b;")

        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header_layout.addLayout(title_box)
        header_layout.addStretch()

        btn_save_top = QPushButton("💾 Save All Settings")
        btn_save_top.setObjectName("primary")
        btn_save_top.setMinimumHeight(38)
        btn_save_top.setStyleSheet("font-weight: 700; padding: 8px 18px; font-size: 13px;")
        btn_save_top.clicked.connect(self.save_settings)
        header_layout.addWidget(btn_save_top)

        root_layout.addWidget(header_widget)

        # 2. Smooth Scroll Area wrapping all cards
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        scroll_content = QWidget()
        scroll_content.setObjectName("content")
        layout = QVBoxLayout(scroll_content)
        layout.setContentsMargins(28, 20, 28, 28)
        layout.setSpacing(20)

        # -------------------------------------------------------------
        # CARD 1: Mobile Companion & Remote Network Access
        # -------------------------------------------------------------
        card_api = QFrame()
        card_api.setObjectName("card")
        ca_layout = QVBoxLayout(card_api)
        ca_layout.setContentsMargins(20, 18, 20, 18)
        ca_layout.setSpacing(14)

        ca_header_row = QHBoxLayout()
        ca_head = QLabel("📱 Mobile Companion & LAN Remote Access")
        ca_head.setStyleSheet("font-size: 15px; font-weight: 800; color: #f1f5f9;")
        ca_badge = QLabel("● SERVER ACTIVE")
        ca_badge.setStyleSheet("""
            background-color: rgba(16, 185, 129, 0.15);
            color: #10b981;
            border: 1px solid rgba(16, 185, 129, 0.35);
            border-radius: 10px;
            padding: 3px 10px;
            font-size: 11px;
            font-weight: 700;
        """)
        ca_header_row.addWidget(ca_head)
        ca_header_row.addStretch()
        ca_header_row.addWidget(ca_badge)
        ca_layout.addLayout(ca_header_row)

        ca_desc = QLabel(
            "Access Phantom's remote dashboard, server manager, project launcher, and clipboard directly "
            "from your smartphone, tablet, or secondary laptop on the same local Wi-Fi network."
        )
        ca_desc.setWordWrap(True)
        ca_desc.setStyleSheet("color: #94a3b8; font-size: 12px; margin-bottom: 2px;")
        ca_layout.addWidget(ca_desc)

        # Highlight callout frame for phone access
        self.mobile_banner = QFrame()
        self.mobile_banner.setStyleSheet("""
            QFrame {
                background-color: #161526;
                border: 1.5px solid #7c3aed;
                border-radius: 10px;
                padding: 14px;
            }
        """)
        mb_layout = QVBoxLayout(self.mobile_banner)
        mb_layout.setSpacing(10)

        mb_top = QHBoxLayout()
        mb_title = QLabel("📱 Open on your phone (Chrome / Safari):")
        mb_title.setStyleSheet("color: #c4b5fd; font-weight: 700; font-size: 13px;")
        mb_top.addWidget(mb_title)
        mb_top.addStretch()
        mb_layout.addLayout(mb_top)

        # Phone URL display with prominent buttons
        lan_ip = get_local_ip()
        self._current_lan_url = f"http://{lan_ip}:{DEFAULT_API_PORT}/"
        self._current_local_url = f"http://127.0.0.1:{DEFAULT_API_PORT}/"

        url_row = QHBoxLayout()
        url_row.setSpacing(10)

        self.lan_url_display = QLineEdit(self._current_lan_url)
        self.lan_url_display.setReadOnly(True)
        self.lan_url_display.setMinimumHeight(40)
        self.lan_url_display.setStyleSheet("""
            QLineEdit {
                background-color: #0b0d14;
                color: #38bdf8;
                font-size: 15px;
                font-weight: 700;
                font-family: 'Cascadia Code', 'Consolas', monospace;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 0 12px;
            }
        """)
        url_row.addWidget(self.lan_url_display, 1)

        btn_copy_mobile = QPushButton("📋 Copy Mobile URL")
        btn_copy_mobile.setMinimumHeight(40)
        btn_copy_mobile.setObjectName("primary")
        btn_copy_mobile.clicked.connect(self._copy_mobile_url)
        url_row.addWidget(btn_copy_mobile)

        btn_open_browser = QPushButton("🌐 Open in Browser")
        btn_open_browser.setMinimumHeight(40)
        btn_open_browser.clicked.connect(self._open_mobile_url)
        url_row.addWidget(btn_open_browser)

        btn_firewall = QPushButton("🛡️ Allow in Windows Firewall")
        btn_firewall.setMinimumHeight(40)
        btn_firewall.setToolTip("Click to open port 8765 in Windows Defender Firewall with administrator elevation")
        btn_firewall.setStyleSheet("""
            QPushButton {
                background-color: #1e1b4b;
                border: 1px solid #6366f1;
                color: #c7d2fe;
                font-weight: 700;
                padding: 0 14px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #312e81;
                color: #ffffff;
            }
        """)
        btn_firewall.clicked.connect(self._allow_firewall)
        url_row.addWidget(btn_firewall)
        mb_layout.addLayout(url_row)

        tip_lbl = QLabel(
            "💡 Instructions: Ensure your phone is connected to the same Wi-Fi router as this laptop. "
            "Type or paste the URL above into your phone's browser to control servers and sync clips."
        )
        tip_lbl.setWordWrap(True)
        tip_lbl.setStyleSheet("color: #a5b4fc; font-size: 11px;")
        mb_layout.addWidget(tip_lbl)
        ca_layout.addWidget(self.mobile_banner)

        # Localhost URL & Port row
        loc_row = QHBoxLayout()
        loc_row.setSpacing(12)

        port_box = QVBoxLayout()
        port_box.setSpacing(4)
        lbl_port = QLabel("API Listening Port:")
        lbl_port.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: 600;")
        self.api_port_spin = QSpinBox()
        self.api_port_spin.setRange(1024, 65535)
        self.api_port_spin.setValue(DEFAULT_API_PORT)
        self.api_port_spin.setMinimumHeight(38)
        self.api_port_spin.setMinimumWidth(140)
        port_box.addWidget(lbl_port)
        port_box.addWidget(self.api_port_spin)
        loc_row.addLayout(port_box)

        loc_url_box = QVBoxLayout()
        loc_url_box.setSpacing(4)
        lbl_loc = QLabel("Localhost URL (This PC):")
        lbl_loc.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: 600;")
        self.localhost_display = QLineEdit(self._current_local_url)
        self.localhost_display.setReadOnly(True)
        self.localhost_display.setMinimumHeight(38)
        self.localhost_display.setStyleSheet("font-family: 'Cascadia Code', 'Consolas', monospace;")
        loc_url_box.addWidget(lbl_loc)
        loc_url_box.addWidget(self.localhost_display)
        loc_row.addLayout(loc_url_box, 1)

        ca_layout.addLayout(loc_row)

        # Pairing Token
        tok_box = QVBoxLayout()
        tok_box.setSpacing(4)
        lbl_tok = QLabel("API Pairing Token:")
        lbl_tok.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: 600;")
        tok_row = QHBoxLayout()
        tok_row.setSpacing(10)
        self.token_display = QLineEdit()
        self.token_display.setReadOnly(True)
        self.token_display.setMinimumHeight(38)
        self.token_display.setStyleSheet("""
            QLineEdit {
                font-family: 'Cascadia Code', 'Consolas', monospace;
                letter-spacing: 1px;
                color: #e2e8f0;
            }
        """)
        btn_copy_token = QPushButton("Copy Token")
        btn_copy_token.setMinimumHeight(38)
        btn_copy_token.clicked.connect(self._copy_token)
        tok_row.addWidget(self.token_display, 1)
        tok_row.addWidget(btn_copy_token)
        tok_box.addWidget(lbl_tok)
        tok_box.addWidget(QLabel("Security token required for authenticated API endpoints.", styleSheet="color:#64748b; font-size:11px;"))
        tok_box.addLayout(tok_row)
        ca_layout.addLayout(tok_box)

        layout.addWidget(card_api)

        # -------------------------------------------------------------
        # CARD 2: Editor & Terminal Tools
        # -------------------------------------------------------------
        card_editor = QFrame()
        card_editor.setObjectName("card")
        ce_layout = QVBoxLayout(card_editor)
        ce_layout.setContentsMargins(20, 18, 20, 18)
        ce_layout.setSpacing(14)

        ce_head = QLabel("🖥️ Developer Editor & Terminal Tools")
        ce_head.setStyleSheet("font-size: 15px; font-weight: 800; color: #f1f5f9;")
        ce_layout.addWidget(ce_head)

        # Editor path
        ed_box = QVBoxLayout()
        ed_box.setSpacing(4)
        lbl_editor = QLabel("Custom Code Editor Executable:")
        lbl_editor.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: 600;")
        lbl_editor_desc = QLabel("Path to your custom IDE (leave empty to auto-detect VS Code, Cursor, or Windsurf).")
        lbl_editor_desc.setStyleSheet("color: #64748b; font-size: 11px;")

        ed_row = QHBoxLayout()
        ed_row.setSpacing(10)
        self.editor_input = QLineEdit()
        self.editor_input.setPlaceholderText("Auto-detect: C:\\...\\Code.exe (or custom IDE)")
        self.editor_input.setMinimumHeight(38)
        btn_browse_editor = QPushButton("Browse...")
        btn_browse_editor.setMinimumHeight(38)
        btn_browse_editor.clicked.connect(self._browse_editor)
        ed_row.addWidget(self.editor_input, 1)
        ed_row.addWidget(btn_browse_editor)

        ed_box.addWidget(lbl_editor)
        ed_box.addWidget(lbl_editor_desc)
        ed_box.addLayout(ed_row)
        ce_layout.addLayout(ed_box)

        # Preferred Terminal
        term_box = QVBoxLayout()
        term_box.setSpacing(4)
        lbl_term = QLabel("Preferred Terminal Emulator:")
        lbl_term.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: 600;")
        lbl_term_desc = QLabel("Terminal application launched when opening project consoles.")
        lbl_term_desc.setStyleSheet("color: #64748b; font-size: 11px;")

        self.term_combo = QComboBox()
        self.term_combo.setMinimumHeight(38)
        self.term_combo.addItems([
            "Auto (Windows Terminal preferred)",
            "Windows Terminal (wt.exe)",
            "PowerShell",
            "CMD (Command Prompt)",
        ])
        term_box.addWidget(lbl_term)
        term_box.addWidget(lbl_term_desc)
        term_box.addWidget(self.term_combo)
        ce_layout.addLayout(term_box)

        layout.addWidget(card_editor)

        # -------------------------------------------------------------
        # CARD 3: AI & Local Ollama Configuration
        # -------------------------------------------------------------
        card_ai = QFrame()
        card_ai.setObjectName("card")
        cai_layout = QVBoxLayout(card_ai)
        cai_layout.setContentsMargins(20, 18, 20, 18)
        cai_layout.setSpacing(14)

        cai_head = QLabel("🤖 Local Ollama & AI Configuration")
        cai_head.setStyleSheet("font-size: 15px; font-weight: 800; color: #f1f5f9;")
        cai_layout.addWidget(cai_head)

        ai_url_box = QVBoxLayout()
        ai_url_box.setSpacing(4)
        lbl_ai_url = QLabel("Ollama Endpoint URL:")
        lbl_ai_url.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: 600;")
        lbl_ai_url_desc = QLabel("Address where local Ollama is running (defaults to http://localhost:11434).")
        lbl_ai_url_desc.setStyleSheet("color: #64748b; font-size: 11px;")
        self.ollama_url_input = QLineEdit()
        self.ollama_url_input.setPlaceholderText(DEFAULT_OLLAMA_URL)
        self.ollama_url_input.setMinimumHeight(38)
        ai_url_box.addWidget(lbl_ai_url)
        ai_url_box.addWidget(lbl_ai_url_desc)
        ai_url_box.addWidget(self.ollama_url_input)
        cai_layout.addLayout(ai_url_box)

        ai_model_box = QVBoxLayout()
        ai_model_box.setSpacing(4)
        lbl_ai_model = QLabel("Preferred Model Name:")
        lbl_ai_model.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: 600;")
        lbl_ai_model_desc = QLabel("Target model name to invoke (e.g. llama3, mistral, codellama, qwen).")
        lbl_ai_model_desc.setStyleSheet("color: #64748b; font-size: 11px;")
        self.ollama_model_input = QLineEdit()
        self.ollama_model_input.setPlaceholderText(DEFAULT_OLLAMA_MODEL)
        self.ollama_model_input.setMinimumHeight(38)
        ai_model_box.addWidget(lbl_ai_model)
        ai_model_box.addWidget(lbl_ai_model_desc)
        ai_model_box.addWidget(self.ollama_model_input)
        cai_layout.addLayout(ai_model_box)

        layout.addWidget(card_ai)

        # -------------------------------------------------------------
        # CARD 4: Desktop Integration, Windows Startup & Data
        # -------------------------------------------------------------
        card_desk = QFrame()
        card_desk.setObjectName("card")
        cd_layout = QVBoxLayout(card_desk)
        cd_layout.setContentsMargins(20, 18, 20, 18)
        cd_layout.setSpacing(14)

        cd_head = QLabel("⚙️ Desktop Integration, Auto-Start & Storage")
        cd_head.setStyleSheet("font-size: 15px; font-weight: 800; color: #f1f5f9;")
        cd_layout.addWidget(cd_head)

        self.chk_startup = QCheckBox("Start Phantom automatically on laptop boot (Windows Startup)")
        self.chk_startup.setStyleSheet("font-size: 13px; font-weight: 600; color: #f1f5f9;")
        self.chk_startup.setChecked(True)
        cd_layout.addWidget(self.chk_startup)

        self.chk_tray = QCheckBox("Minimize Phantom to Windows System Tray on Close")
        self.chk_tray.setStyleSheet("font-size: 13px; font-weight: 600; color: #f1f5f9;")
        self.chk_tray.setChecked(True)
        cd_layout.addWidget(self.chk_tray)

        shortcut_row = QHBoxLayout()
        shortcut_row.setSpacing(10)
        btn_create_desktop = QPushButton("🖥️ Create Desktop Shortcut")
        btn_create_desktop.setMinimumHeight(38)
        btn_create_desktop.clicked.connect(self._create_desktop_shortcut)

        btn_create_start_menu = QPushButton("📁 Create Start Menu Shortcut")
        btn_create_start_menu.setMinimumHeight(38)
        btn_create_start_menu.clicked.connect(self._create_start_menu_shortcut)

        shortcut_row.addWidget(btn_create_desktop)
        shortcut_row.addWidget(btn_create_start_menu)
        cd_layout.addLayout(shortcut_row)

        data_row = QHBoxLayout()
        data_row.setSpacing(10)
        data_path = get_data_directory()
        lbl_data_dir = QLabel(f"Data Storage Directory: {data_path}")
        lbl_data_dir.setStyleSheet("color: #94a3b8; font-size: 12px;")
        btn_open_data = QPushButton("Open in Explorer")
        btn_open_data.setMinimumHeight(36)
        btn_open_data.clicked.connect(lambda: open_folder(data_path))
        data_row.addWidget(lbl_data_dir, 1)
        data_row.addWidget(btn_open_data)
        cd_layout.addLayout(data_row)

        layout.addWidget(card_desk)

        # -------------------------------------------------------------
        # Bottom Save Button Bar
        # -------------------------------------------------------------
        bottom_bar = QHBoxLayout()
        bottom_bar.addStretch()
        btn_save_bottom = QPushButton("💾 Save All Settings")
        btn_save_bottom.setObjectName("primary")
        btn_save_bottom.setMinimumHeight(42)
        btn_save_bottom.setStyleSheet("font-weight: 700; padding: 10px 24px; font-size: 14px;")
        btn_save_bottom.clicked.connect(self.save_settings)
        bottom_bar.addWidget(btn_save_bottom)
        layout.addLayout(bottom_bar)

        scroll.setWidget(scroll_content)
        root_layout.addWidget(scroll)

    def _copy_mobile_url(self) -> None:
        """Copy the LAN / mobile URL to the clipboard."""
        clipboard = QGuiApplication.clipboard()
        clipboard.setText(self.lan_url_display.text())
        QMessageBox.information(
            self,
            "Mobile URL Copied",
            f"Copied to clipboard:\n{self.lan_url_display.text()}\n\n"
            "Open this link on your smartphone's web browser (connected to the same Wi-Fi).",
        )

    def _open_mobile_url(self) -> None:
        """Open mobile companion in system default browser."""
        QDesktopServices.openUrl(QUrl(self.lan_url_display.text()))

    def load_settings(self) -> None:
        """Load settings from database and refresh network IP."""
        self.editor_input.setText(get_setting("editor_path", ""))

        term = get_setting("terminal_type", "auto")
        if term == "wt":
            self.term_combo.setCurrentIndex(1)
        elif term == "powershell":
            self.term_combo.setCurrentIndex(2)
        elif term == "cmd":
            self.term_combo.setCurrentIndex(3)
        else:
            self.term_combo.setCurrentIndex(0)

        self.token_display.setText(get_or_create_pairing_token())
        self.ollama_url_input.setText(get_setting("ollama_url", DEFAULT_OLLAMA_URL))
        self.ollama_model_input.setText(get_setting("ollama_model", DEFAULT_OLLAMA_MODEL))
        self.chk_tray.setChecked(get_setting("minimize_to_tray", "1") == "1")
        self.chk_startup.setChecked(is_startup_enabled() or get_setting("start_on_boot", "1") == "1")

        # Refresh local IP
        lan_ip = get_local_ip()
        self._current_lan_url = f"http://{lan_ip}:{self.api_port_spin.value()}/"
        self._current_local_url = f"http://127.0.0.1:{self.api_port_spin.value()}/"
        self.lan_url_display.setText(self._current_lan_url)
        self.localhost_display.setText(self._current_local_url)

    def save_settings(self) -> None:
        """Save settings to database and sync startup behavior."""
        ed_path = self.editor_input.text().strip()
        if ed_path and not Path(ed_path).is_file():
            QMessageBox.warning(self, "Invalid Path", "Selected editor executable does not exist.")
            return

        set_setting("editor_path", ed_path)

        term_map = ["auto", "wt", "powershell", "cmd"]
        set_setting("terminal_type", term_map[self.term_combo.currentIndex()])

        set_setting("ollama_url", self.ollama_url_input.text().strip() or DEFAULT_OLLAMA_URL)
        set_setting("ollama_model", self.ollama_model_input.text().strip() or DEFAULT_OLLAMA_MODEL)
        set_setting("minimize_to_tray", "1" if self.chk_tray.isChecked() else "0")

        # Windows startup handling
        if self.chk_startup.isChecked():
            enable_windows_startup()
        else:
            disable_windows_startup()

        QMessageBox.information(self, "Settings Saved", "Phantom settings saved successfully!")

    def _create_desktop_shortcut(self) -> None:
        ok, msg, p = create_desktop_shortcut()
        if ok:
            QMessageBox.information(self, "Shortcut Created", f"Desktop shortcut created successfully:\n{p}")
        else:
            QMessageBox.critical(self, "Error", msg)

    def _create_start_menu_shortcut(self) -> None:
        ok, msg, p = create_start_menu_shortcut()
        if ok:
            QMessageBox.information(self, "Shortcut Created", f"Start Menu shortcut created successfully:\n{p}")
        else:
            QMessageBox.critical(self, "Error", msg)

    def _browse_editor(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Code Editor Executable",
            "",
            "Executable (*.exe);;All files (*)",
        )
        if file_path:
            self.editor_input.setText(file_path)

    def _copy_token(self) -> None:
        clipboard = QGuiApplication.clipboard()
        clipboard.setText(self.token_display.text())
        QMessageBox.information(self, "Copied", "Pairing token copied to clipboard.")

    def _allow_firewall(self) -> None:
        """Trigger Windows UAC prompt to add port 8765 to Windows Defender Firewall."""
        ok, msg = trigger_allow_firewall()
        if ok:
            QMessageBox.information(
                self,
                "Firewall Configuration Requested",
                "Administrator elevation requested.\n\n"
                "Please click 'YES' on the Windows User Account Control (UAC) prompt on your screen to open port 8765.\n\n"
                "Once allowed, your smartphone will be able to connect immediately!",
            )
        else:
            QMessageBox.warning(
                self,
                "Firewall Configuration",
                f"Could not automatically trigger elevation:\n{msg}\n\n"
                "Please right-click 'Allow_Firewall.bat' in the project directory and choose 'Run as administrator'.",
            )


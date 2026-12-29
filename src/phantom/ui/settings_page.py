from pathlib import Path
import threading

from PySide6.QtCore import Qt, Signal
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
    QVBoxLayout,
    QWidget,
)

from phantom.core.config import (
    APP_VERSION,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_URL,
    get_data_directory,
)
from phantom.core.database import get_setting, set_setting
from phantom.core.updater import (
    DEFAULT_UPDATE_MANIFEST_URL,
    UpdateCheckResult,
    apply_update,
    check_for_cockpit_update,
)
from phantom.core.startup import (
    create_desktop_shortcut,
    create_start_menu_shortcut,
    disable_windows_startup,
    enable_windows_startup,
    is_startup_enabled,
)
from phantom.modules.projects.launcher import open_folder


class SettingsPage(QWidget):
    """Streamlined application settings page with uncompressed controls."""

    _update_result_signal = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._update_result_signal.connect(self._on_update_result)
        self._build_ui()
        self.load_settings()

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Fixed Action Header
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

        subtitle = QLabel("Configure developer editors, terminal preferences, AI models, and desktop startup")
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

        # 2. Scroll Area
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

        # CARD 1: Editor & Terminal Tools
        card_editor = QFrame()
        card_editor.setObjectName("card")
        ce_layout = QVBoxLayout(card_editor)
        ce_layout.setContentsMargins(20, 18, 20, 18)
        ce_layout.setSpacing(14)

        ce_head = QLabel("🖥️ Developer Editor & Terminal Tools")
        ce_head.setStyleSheet("font-size: 15px; font-weight: 800; color: #f1f5f9;")
        ce_layout.addWidget(ce_head)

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

        # CARD 2: AI & Local Ollama Configuration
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

        # CARD 3: Desktop Integration, Windows Startup & Storage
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

        # CARD 4: Software Updates (GitHub Releases / version.json)
        card_upd = QFrame()
        card_upd.setObjectName("card")
        cu_layout = QVBoxLayout(card_upd)
        cu_layout.setContentsMargins(20, 18, 20, 18)
        cu_layout.setSpacing(12)

        cu_head = QLabel("🔄 Software Updates")
        cu_head.setStyleSheet("font-size: 15px; font-weight: 800; color: #f1f5f9;")
        cu_layout.addWidget(cu_head)

        self.lbl_version = QLabel(f"Installed Version: v{APP_VERSION}")
        self.lbl_version.setStyleSheet("color: #cbd5e1; font-size: 13px; font-weight: 600;")
        cu_layout.addWidget(self.lbl_version)

        self.chk_auto_update = QCheckBox("Automatically check for updates on startup")
        self.chk_auto_update.setStyleSheet("font-size: 13px; font-weight: 600; color: #f1f5f9;")
        self.chk_auto_update.setChecked(True)
        cu_layout.addWidget(self.chk_auto_update)

        upd_url_lbl = QLabel("Update Manifest URL (version.json):")
        upd_url_lbl.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: 600;")
        cu_layout.addWidget(upd_url_lbl)

        self.update_url_input = QLineEdit()
        self.update_url_input.setPlaceholderText(DEFAULT_UPDATE_MANIFEST_URL)
        self.update_url_input.setMinimumHeight(38)
        cu_layout.addWidget(self.update_url_input)

        upd_row = QHBoxLayout()
        upd_row.setSpacing(12)
        self.btn_check_updates = QPushButton("🔍 Check for Updates")
        self.btn_check_updates.setMinimumHeight(38)
        self.btn_check_updates.clicked.connect(self._check_updates_clicked)
        self.lbl_update_status = QLabel("")
        self.lbl_update_status.setStyleSheet("color: #94a3b8; font-size: 12px;")
        self.lbl_update_status.setWordWrap(True)
        upd_row.addWidget(self.btn_check_updates)
        upd_row.addWidget(self.lbl_update_status, 1)
        cu_layout.addLayout(upd_row)

        layout.addWidget(card_upd)
        layout.addStretch()

        scroll.setWidget(scroll_content)
        root_layout.addWidget(scroll)

    def load_settings(self) -> None:
        """Load settings from database."""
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

        self.ollama_url_input.setText(get_setting("ollama_url", DEFAULT_OLLAMA_URL))
        self.ollama_model_input.setText(get_setting("ollama_model", DEFAULT_OLLAMA_MODEL))
        self.chk_tray.setChecked(get_setting("minimize_to_tray", "1") == "1")
        self.chk_startup.setChecked(is_startup_enabled() or get_setting("start_on_boot", "1") == "1")
        self.chk_auto_update.setChecked(get_setting("auto_check_updates", "1") == "1")
        self.update_url_input.setText(get_setting("update_manifest_url", DEFAULT_UPDATE_MANIFEST_URL))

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
        set_setting("auto_check_updates", "1" if self.chk_auto_update.isChecked() else "0")
        set_setting(
            "update_manifest_url",
            self.update_url_input.text().strip() or DEFAULT_UPDATE_MANIFEST_URL,
        )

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

    def _check_updates_clicked(self) -> None:
        url = self.update_url_input.text().strip() or DEFAULT_UPDATE_MANIFEST_URL
        self.btn_check_updates.setEnabled(False)
        self.lbl_update_status.setText("Checking GitHub for updates...")
        self.lbl_update_status.setStyleSheet("color: #94a3b8; font-size: 12px;")

        def _worker() -> None:
            result = check_for_cockpit_update(manifest_url=url)
            self._update_result_signal.emit(result)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_update_result(self, result: UpdateCheckResult) -> None:
        self.btn_check_updates.setEnabled(True)
        if result.status == "update_available":
            self.lbl_update_status.setText(f"Update available: v{result.latest_version}")
            self.lbl_update_status.setStyleSheet("color: #38bdf8; font-size: 12px; font-weight: 700;")
            notes_block = f"\n\nRelease notes:\n{result.notes}" if result.notes else ""
            reply = QMessageBox.question(
                self,
                "Phantom Update Available",
                f"A new version of Phantom Cockpit is available!\n\n"
                f"Current: v{result.current_version}\n"
                f"Latest:  v{result.latest_version}{notes_block}\n\n"
                f"Do you want to update now?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Yes:
                ok, msg = apply_update(result.download_url)
                if ok:
                    QMessageBox.information(self, "Update Complete", msg)
                else:
                    QMessageBox.information(self, "Update", msg)
        elif result.status == "up_to_date":
            self.lbl_update_status.setText(f"Up to date (v{result.current_version}).")
            self.lbl_update_status.setStyleSheet("color: #22c55e; font-size: 12px;")
        else:
            self.lbl_update_status.setText("Could not reach update server.")
            self.lbl_update_status.setStyleSheet("color: #f59e0b; font-size: 12px;")
            QMessageBox.warning(
                self,
                "Update Check Failed",
                f"Could not check for updates online.\n\n{result.error}",
            )

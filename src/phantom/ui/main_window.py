from pathlib import Path
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QAction, QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from phantom.core.config import APP_NAME, APP_VERSION
from phantom.core.database import get_setting, set_setting
from phantom.core.startup import (
    disable_windows_startup,
    enable_windows_startup,
    is_startup_enabled,
    sync_startup_on_app_start,
)
from phantom.modules.launcher.manager import (
    get_all_launcher_items,
    get_default_workspace,
    launch_default_workspace,
    launch_target,
)
from phantom.modules.controller.input_clipboard import get_clipboard_text, set_clipboard_text
from phantom.modules.controller.manager import controller_manager
from phantom.modules.servers.manager import server_manager
from phantom.modules.system.monitor import system_monitor
from phantom.ui.ai_page import AIPage
from phantom.ui.backup_page import BackupPage
from phantom.ui.blackboard import open_blackboard
from phantom.ui.controller_page import ControllerPage
from phantom.ui.dashboard import DashboardPage
from phantom.ui.knowledge_page import KnowledgePage
from phantom.ui.launcher_dialogs import BookmarksManagerDialog, NewFileDialog, NewProjectDialog
from phantom.ui.navigation import SidebarNavigation
from phantom.ui.projects_page import ProjectsPage
from phantom.ui.search_page import SearchPage
from phantom.ui.servers_page import ServersPage
from phantom.ui.settings_page import SettingsPage
from phantom.ui.styles import APP_STYLE
from phantom.ui.system_page import SystemPage


class SharedClipboardDialog(QDialog):
    """Common clipboard dialog shared between Phantom Cockpit and Phantom Controller."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Phantom Common Clipboard")
        self.resize(520, 360)
        layout = QVBoxLayout(self)

        lbl = QLabel("Common Clipboard (synced with your connected phone):")
        lbl.setStyleSheet("color: #38bdf8; font-weight: bold; font-size: 13px;")
        layout.addWidget(lbl)

        self.editor = QTextEdit()
        self.editor.setPlaceholderText("Text here is shared between your PC and Phantom Controller...")
        current = get_clipboard_text() or get_setting("common_clipboard", "")
        self.editor.setText(current)
        layout.addWidget(self.editor, 1)

        btn_row = QHBoxLayout()
        btn_refresh = QPushButton("↻ Read PC Clipboard")
        btn_refresh.clicked.connect(self._read_pc)
        btn_apply = QPushButton("📋 Copy to PC Clipboard")
        btn_apply.clicked.connect(self._write_pc)
        btn_clear = QPushButton("Clear")
        btn_clear.clicked.connect(self._clear)
        btn_row.addWidget(btn_refresh)
        btn_row.addWidget(btn_apply)
        btn_row.addWidget(btn_clear)
        layout.addLayout(btn_row)

    def _read_pc(self) -> None:
        text = get_clipboard_text()
        if text:
            self.editor.setText(text)
            set_setting("common_clipboard", text)

    def _write_pc(self) -> None:
        text = self.editor.toPlainText()
        set_clipboard_text(text)
        set_setting("common_clipboard", text)

    def _clear(self) -> None:
        self.editor.clear()
        set_setting("common_clipboard", "")


class ScratchpadDialog(QDialog):
    """Persistent developer scratchpad notebook dialog."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Phantom Developer Scratchpad")
        self.resize(550, 420)
        layout = QVBoxLayout(self)

        lbl = QLabel("Quick Scratchpad & Code Snippets (Auto-saves continuously):")
        lbl.setStyleSheet("color: #a78bfa; font-weight: bold; font-size: 13px;")
        layout.addWidget(lbl)

        self.editor = QTextEdit()
        self.editor.setPlaceholderText("Paste commands, API endpoints, tokens, thoughts, or draft code snippets here...")
        saved_text = get_setting("quick_scratchpad", "")
        self.editor.setText(saved_text)
        self.editor.textChanged.connect(self._auto_save)
        layout.addWidget(self.editor, 1)

    def _auto_save(self) -> None:
        set_setting("quick_scratchpad", self.editor.toPlainText())


class PhantomMainWindow(QMainWindow):
    """Main application window for Phantom developer cockpit."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — Personal Developer Cockpit")
        self.resize(1200, 780)
        self.setMinimumSize(920, 600)
        self.setStyleSheet(APP_STYLE)

        self._build_ui()
        self._setup_tray()

        # Synchronize Windows laptop boot startup if configured
        try:
            sync_startup_on_app_start()
        except Exception:
            pass

        # Header live telemetry timer
        self._header_timer = QTimer(self)
        self._header_timer.timeout.connect(self._update_header_stats)
        self._header_timer.start(2500)
        self._update_header_stats()

    def _build_ui(self) -> None:
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Left Sidebar
        self.sidebar = SidebarNavigation()
        self.sidebar.page_selected.connect(self.show_page)
        root_layout.addWidget(self.sidebar)

        # 2. Main Content Area (Header + Stacked Pages)
        content_wrapper = QWidget()
        content_wrapper.setObjectName("content")
        cw_layout = QVBoxLayout(content_wrapper)
        cw_layout.setContentsMargins(0, 0, 0, 0)
        cw_layout.setSpacing(0)

        # Header Status Bar
        header_bar = QWidget()
        header_bar.setObjectName("headerBar")
        hb_layout = QHBoxLayout(header_bar)
        hb_layout.setContentsMargins(24, 0, 24, 0)

        self.header_page_title = QLabel("Dashboard")
        self.header_page_title.setStyleSheet("font-size: 15px; font-weight: 700; color: #f1f5f9;")
        hb_layout.addWidget(self.header_page_title)
        hb_layout.addStretch()

        self.header_stats_lbl = QLabel("CPU: 0% | RAM: 0%")
        self.header_stats_lbl.setObjectName("pill")
        self.header_srv_lbl = QLabel("Servers: 0 Active")
        self.header_srv_lbl.setObjectName("pillSuccess")

        self.btn_scratchpad = QPushButton("📝 Scratchpad")
        self.btn_scratchpad.setStyleSheet("padding: 4px 10px; font-size: 12px;")
        self.btn_scratchpad.clicked.connect(self._open_scratchpad)

        self.btn_blackboard = QPushButton("🎨 Blackboard")
        self.btn_blackboard.setStyleSheet("padding: 4px 10px; font-size: 12px;")
        self.btn_blackboard.clicked.connect(self._open_blackboard)

        hb_layout.addWidget(self.header_stats_lbl)
        hb_layout.addSpacing(6)
        hb_layout.addWidget(self.header_srv_lbl)
        hb_layout.addSpacing(10)
        hb_layout.addWidget(self.btn_scratchpad)
        hb_layout.addSpacing(6)
        hb_layout.addWidget(self.btn_blackboard)
        cw_layout.addWidget(header_bar)

        # Stacked Pages
        self.pages = QStackedWidget()

        self.page_dashboard = DashboardPage(nav_callback=self.sidebar.set_active_page)
        self.page_projects = ProjectsPage()
        self.page_search = SearchPage()
        self.page_system = SystemPage()
        self.page_servers = ServersPage()
        self.page_knowledge = KnowledgePage()
        self.page_backup = BackupPage()
        self.page_ai = AIPage()
        self.page_controller = ControllerPage()
        self.page_settings = SettingsPage()

        self.pages.addWidget(self.page_dashboard)   # 0
        self.pages.addWidget(self.page_projects)    # 1
        self.pages.addWidget(self.page_search)      # 2
        self.pages.addWidget(self.page_system)      # 3
        self.pages.addWidget(self.page_servers)     # 4
        self.pages.addWidget(self.page_knowledge)   # 5
        self.pages.addWidget(self.page_backup)      # 6
        self.pages.addWidget(self.page_ai)          # 7
        self.pages.addWidget(self.page_controller)  # 8
        self.pages.addWidget(self.page_settings)    # 9

        cw_layout.addWidget(self.pages, 1)
        root_layout.addWidget(content_wrapper, 1)
        self.setCentralWidget(root)

    def _setup_tray(self) -> None:
        """Setup Windows system tray icon and dynamic ProjectOpener context menu."""
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setToolTip(f"{APP_NAME} v{APP_VERSION} (ProjectOpener Cockpit)")

        # Custom or default window icon
        icon = self.windowIcon()
        if icon.isNull():
            icon_path = Path("file.ico")
            if icon_path.is_file():
                icon = QIcon(str(icon_path))
            else:
                icon = self.style().standardIcon(self.style().StandardPixmap.SP_ComputerIcon)
        self.tray_icon.setIcon(icon)

        self.tray_menu = QMenu()
        self.tray_menu.aboutToShow.connect(self._refresh_tray_menu)
        self._refresh_tray_menu()

        self.tray_icon.setContextMenu(self.tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _refresh_tray_menu(self) -> None:
        """Rebuild dynamic system tray menu with bookmarks and quick tools."""
        self.tray_menu.clear()

        # 1. Open Phantom
        open_action = QAction("Open Phantom Cockpit", self)
        open_action.triggered.connect(self._restore_from_tray)
        self.tray_menu.addAction(open_action)

        # 2. Default Workspace (ProjectOpener Default)
        default_ws = get_default_workspace()
        if default_ws:
            def_name = Path(default_ws).name or default_ws
            def_action = QAction(f"📁 Open Workspace ({def_name})", self)
            def_action.triggered.connect(lambda: launch_default_workspace())
            self.tray_menu.addAction(def_action)

        self.tray_menu.addSeparator()

        # 3. Dynamic Categories: URLs, Files, Apps, Other
        bookmarks = get_all_launcher_items()

        # URLs
        urls_menu = self.tray_menu.addMenu("🌐 Open URLs")
        urls = bookmarks.get("URLs", {})
        if urls:
            for name, target in sorted(urls.items()):
                action = urls_menu.addAction(name)
                action.triggered.connect(lambda checked=False, t=target: launch_target(t, "URLs"))
        else:
            urls_menu.addAction("(No URLs bookmarked)").setEnabled(False)

        # Files
        files_menu = self.tray_menu.addMenu("📁 Open Files")
        files = bookmarks.get("Files", {})
        if files:
            for name, target in sorted(files.items()):
                action = files_menu.addAction(name)
                action.triggered.connect(lambda checked=False, t=target: launch_target(t, "Files"))
        else:
            files_menu.addAction("(No Files bookmarked)").setEnabled(False)

        # Apps
        apps_menu = self.tray_menu.addMenu("🚀 Run Apps")
        apps = bookmarks.get("Apps", {})
        if apps:
            for name, target in sorted(apps.items()):
                action = apps_menu.addAction(name)
                action.triggered.connect(lambda checked=False, t=target: launch_target(t, "Apps"))
        else:
            apps_menu.addAction("(No Apps bookmarked)").setEnabled(False)

        # Other
        other_menu = self.tray_menu.addMenu("🔖 Other")
        other = bookmarks.get("Other", {})
        if other:
            for name, target in sorted(other.items()):
                action = other_menu.addAction(name)
                action.triggered.connect(lambda checked=False, t=target: launch_target(t, "Other"))
        else:
            other_menu.addAction("(No Other bookmarked)").setEnabled(False)

        self.tray_menu.addSeparator()

        # 4. Scaffolding & Quick Tools
        act_new_proj = QAction("✨ Scaffold New Project...", self)
        act_new_proj.triggered.connect(self._open_new_project_dialog)
        self.tray_menu.addAction(act_new_proj)

        act_new_file = QAction("📄 Quick New File...", self)
        act_new_file.triggered.connect(self._open_new_file_dialog)
        self.tray_menu.addAction(act_new_file)

        act_paint = QAction("🎨 Blackboard / Paint Canvas", self)
        act_paint.triggered.connect(self._open_blackboard)
        self.tray_menu.addAction(act_paint)

        act_scratchpad = QAction("📝 Developer Scratchpad", self)
        act_scratchpad.triggered.connect(self._open_scratchpad)
        self.tray_menu.addAction(act_scratchpad)

        act_clipboard = QAction("📋 Common Clipboard", self)
        act_clipboard.triggered.connect(self._open_common_clipboard)
        self.tray_menu.addAction(act_clipboard)

        self.tray_menu.addSeparator()

        act_manage_bm = QAction("⚙ Manage Bookmarks...", self)
        act_manage_bm.triggered.connect(self._open_bookmarks_manager)
        self.tray_menu.addAction(act_manage_bm)

        boot_enabled = is_startup_enabled()
        boot_action = QAction(f"{'✔' if boot_enabled else '○'} Start on Laptop Boot", self)
        boot_action.triggered.connect(self._toggle_startup)
        self.tray_menu.addAction(boot_action)

        self.tray_menu.addSeparator()

        quit_action = QAction("Exit", self)
        quit_action.triggered.connect(self._quit_application)
        self.tray_menu.addAction(quit_action)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            default_ws = get_default_workspace()
            if default_ws:
                launch_default_workspace()
            else:
                self._restore_from_tray()
        elif reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._restore_from_tray()

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.activateWindow()

    def _quit_application(self) -> None:
        controller_manager.stop()
        server_manager.stop_all()
        if hasattr(self, "tray_icon"):
            self.tray_icon.hide()
        import sys
        from PySide6.QtWidgets import QApplication
        QApplication.quit()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Minimize to system tray if configured, otherwise terminate cleanly."""
        minimize_to_tray = get_setting("minimize_to_tray", "1") == "1"
        if minimize_to_tray and hasattr(self, "tray_icon") and self.tray_icon.isVisible():
            self.hide()
            self.tray_icon.showMessage(
                APP_NAME,
                "Phantom is running in the system tray in the background.",
                QSystemTrayIcon.MessageIcon.Information,
                2000,
            )
            event.ignore()
        else:
            controller_manager.stop()
            server_manager.stop_all()
            event.accept()

    def show_page(self, index: int) -> None:
        """Switch current stacked page and trigger any view refreshes."""
        self.pages.setCurrentIndex(index)
        page_names = [
            "Dashboard", "Projects Manager", "Universal Search", "System Monitor & Ports",
            "Server Control", "College Library", "Backups & Recovery", "Phantom AI",
            "Wireless Controller", "Settings"
        ]
        self.header_page_title.setText(page_names[index] if index < len(page_names) else "")

        # Page-specific refresh calls
        if index == 0:
            self.page_dashboard.refresh_data()
        elif index == 1:
            self.page_projects.refresh_projects()
        elif index == 2:
            self.page_search.refresh_projects_dropdown()
        elif index == 3:
            self.page_system.refresh_all()
        elif index == 4:
            self.page_servers.refresh_profiles()
        elif index == 5:
            self.page_knowledge.refresh_documents()
        elif index == 6:
            self.page_backup.refresh_all()
        elif index == 7:
            self.page_ai.check_status()
        elif index == 8:
            self.page_controller.refresh_status()
        elif index == 9:
            self.page_settings.load_settings()

    def _open_common_clipboard(self) -> None:
        """Open common PC/Phone clipboard dialog from tray."""
        if not hasattr(self, "_clipboard_dlg") or self._clipboard_dlg is None:
            self._clipboard_dlg = SharedClipboardDialog(self)
        self._clipboard_dlg._read_pc()
        self._clipboard_dlg.show()
        self._clipboard_dlg.activateWindow()

    def _open_scratchpad(self) -> None:
        """Open persistent developer scratchpad window."""
        if not hasattr(self, "_scratchpad_dlg") or self._scratchpad_dlg is None:
            self._scratchpad_dlg = ScratchpadDialog(self)
        self._scratchpad_dlg.show()
        self._scratchpad_dlg.activateWindow()

    def _open_blackboard(self) -> None:
        """Open fullscreen screen annotator / chalkboard."""
        open_blackboard()

    def _open_new_project_dialog(self) -> None:
        """Open project scaffolder dialog."""
        dlg = NewProjectDialog(self)
        if dlg.exec():
            if hasattr(self, "page_projects"):
                self.page_projects.refresh_projects()
            if hasattr(self, "page_dashboard"):
                self.page_dashboard.refresh_data()

    def _open_new_file_dialog(self) -> None:
        """Open quick file creation dialog."""
        dlg = NewFileDialog(self)
        dlg.exec()

    def _open_bookmarks_manager(self) -> None:
        """Open quick launcher bookmarks management dialog."""
        dlg = BookmarksManagerDialog(self)
        if dlg.exec():
            self._refresh_tray_menu()

    def _toggle_startup(self) -> None:
        """Toggle Windows startup on boot from tray menu."""
        if is_startup_enabled():
            disable_windows_startup()
        else:
            enable_windows_startup()
        self._refresh_tray_menu()

    def _update_header_stats(self) -> None:
        """Update top bar CPU, RAM, and server counts."""
        try:
            stats = system_monitor.get_snapshot(force_fresh=False)
            active_srv = server_manager.get_active_servers()
            self.header_stats_lbl.setText(f"CPU: {stats['cpu_percent']}% | RAM: {stats['ram_percent']}%")
            self.header_srv_lbl.setText(f"{len(active_srv)} Server{'s' if len(active_srv) != 1 else ''} Active")
        except Exception:
            pass

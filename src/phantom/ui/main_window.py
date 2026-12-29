from pathlib import Path
import threading
from typing import Callable

from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QAction, QCloseEvent, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from phantom.core.config import APP_NAME, APP_VERSION
from phantom.core.database import get_setting, set_setting
from phantom.core.updater import (
    DEFAULT_UPDATE_MANIFEST_URL,
    UpdateCheckResult,
    apply_update,
    check_for_cockpit_update,
)
from phantom.core.startup import (
    disable_windows_startup,
    enable_windows_startup,
    is_startup_enabled,
    sync_startup_on_app_start,
)
from phantom.modules.controller.input_clipboard import get_clipboard_text, set_clipboard_text
from phantom.modules.controller.manager import controller_manager
from phantom.modules.launcher.manager import (
    get_all_launcher_items,
    get_default_workspace,
    launch_default_workspace,
    launch_target,
)
from phantom.modules.servers.manager import server_manager
from phantom.modules.system.monitor import system_monitor
from phantom.ui.blackboard import open_blackboard
from phantom.ui.dashboard import DashboardPage
from phantom.ui.launcher_dialogs import BookmarksManagerDialog, NewFileDialog, NewProjectDialog
from phantom.ui.navigation import SidebarNavigation
from phantom.ui.styles import APP_STYLE


class QuickNotesDialog(QDialog):
    """Unified dialog combining the persistent Scratchpad and Common Clipboard."""

    def __init__(self, parent: QWidget | None = None, initial_tab: int = 0) -> None:
        super().__init__(parent)
        self.setWindowTitle("Phantom Quick Notes & Clipboard")
        self.resize(560, 430)

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()

        # Tab 0: Persistent Scratchpad
        pad_tab = QWidget()
        pad_layout = QVBoxLayout(pad_tab)
        lbl_pad = QLabel("Quick Scratchpad & Code Snippets (auto-saves continuously):")
        lbl_pad.setStyleSheet("color: #a78bfa; font-weight: bold; font-size: 13px;")
        pad_layout.addWidget(lbl_pad)

        self.scratchpad_editor = QTextEdit()
        self.scratchpad_editor.setPlaceholderText("Paste commands, notes, or draft code snippets here...")
        self.scratchpad_editor.setText(get_setting("quick_scratchpad", ""))
        self.scratchpad_editor.textChanged.connect(self._auto_save_scratchpad)
        pad_layout.addWidget(self.scratchpad_editor, 1)

        # Tab 1: Shared Clipboard (PC <-> Controller)
        clip_tab = QWidget()
        clip_layout = QVBoxLayout(clip_tab)
        lbl_clip = QLabel("Common Clipboard (synced with your connected phone):")
        lbl_clip.setStyleSheet("color: #38bdf8; font-weight: bold; font-size: 13px;")
        clip_layout.addWidget(lbl_clip)

        self.clipboard_editor = QTextEdit()
        self.clipboard_editor.setPlaceholderText("Text here is shared between your PC and Phantom Controller...")
        current = get_clipboard_text() or get_setting("common_clipboard", "")
        self.clipboard_editor.setText(current)
        clip_layout.addWidget(self.clipboard_editor, 1)

        btn_row = QHBoxLayout()
        btn_refresh = QPushButton("↻ Read PC Clipboard")
        btn_refresh.clicked.connect(self.refresh_clipboard)
        btn_apply = QPushButton("📋 Copy to PC Clipboard")
        btn_apply.clicked.connect(self._write_clipboard)
        btn_clear = QPushButton("Clear")
        btn_clear.clicked.connect(self._clear_clipboard)
        btn_row.addWidget(btn_refresh)
        btn_row.addWidget(btn_apply)
        btn_row.addWidget(btn_clear)
        clip_layout.addLayout(btn_row)

        self.tabs.addTab(pad_tab, "📝 Scratchpad")
        self.tabs.addTab(clip_tab, "📋 Common Clipboard")
        self.tabs.setCurrentIndex(initial_tab)
        layout.addWidget(self.tabs)

    def _auto_save_scratchpad(self) -> None:
        set_setting("quick_scratchpad", self.scratchpad_editor.toPlainText())

    def refresh_clipboard(self) -> None:
        text = get_clipboard_text()
        if text:
            self.clipboard_editor.setText(text)
            set_setting("common_clipboard", text)

    def _write_clipboard(self) -> None:
        text = self.clipboard_editor.toPlainText()
        set_clipboard_text(text)
        set_setting("common_clipboard", text)

    def _clear_clipboard(self) -> None:
        self.clipboard_editor.clear()
        set_setting("common_clipboard", "")


class PhantomMainWindow(QMainWindow):
    """Streamlined main window with lazy-loaded pages, Ctrl+K search, and tray-aware timers."""

    PAGE_NAMES = [
        "Dashboard",
        "Projects & Servers",
        "System Monitor & Ports",
        "Document Summary",
        "Phantom AI",
        "Wireless Controller",
        "Settings",
    ]

    _update_prompt_signal = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — Personal Developer Cockpit")
        self.resize(1200, 780)
        self.setMinimumSize(920, 600)
        self.setStyleSheet(APP_STYLE)

        self._loaded_pages: dict[int, QWidget] = {}
        self._page_placeholders: list[QWidget] = []
        self._search_dlg = None
        self._quick_notes_dlg: QuickNotesDialog | None = None
        self._update_prompt_signal.connect(self._show_update_prompt)

        self._build_ui()
        self._setup_shortcuts()
        self._setup_tray()

        try:
            sync_startup_on_app_start()
        except Exception:
            pass

        # Single shared UI telemetry timer (paused automatically when minimized to tray)
        self._ui_timer = QTimer(self)
        self._ui_timer.timeout.connect(self._on_ui_tick)
        self._ui_timer.start(2500)
        self._on_ui_tick()

        # Non-blocking update check shortly after launch (asks permission before updating)
        QTimer.singleShot(3000, self._maybe_check_for_updates)

    def _maybe_check_for_updates(self) -> None:
        if get_setting("auto_check_updates", "1") != "1":
            return
        url = get_setting("update_manifest_url", DEFAULT_UPDATE_MANIFEST_URL)

        def _worker() -> None:
            result = check_for_cockpit_update(manifest_url=url)
            if result.status == "update_available":
                self._update_prompt_signal.emit(result)

        threading.Thread(target=_worker, daemon=True).start()

    def _show_update_prompt(self, result: UpdateCheckResult) -> None:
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
            QMessageBox.information(
                self,
                "Update Complete" if ok else "Update",
                msg,
            )

    def _build_ui(self) -> None:
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Left Sidebar (7 focused items)
        self.sidebar = SidebarNavigation()
        self.sidebar.page_selected.connect(self.show_page)
        root_layout.addWidget(self.sidebar)

        # 2. Content Wrapper (Header + Stacked Pages)
        content_wrapper = QWidget()
        content_wrapper.setObjectName("content")
        cw_layout = QVBoxLayout(content_wrapper)
        cw_layout.setContentsMargins(0, 0, 0, 0)
        cw_layout.setSpacing(0)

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
        self.header_srv_lbl = QLabel("0 Servers Active")
        self.header_srv_lbl.setObjectName("pillSuccess")

        self.btn_search = QPushButton("⌕ Search (Ctrl+K)")
        self.btn_search.setStyleSheet("padding: 4px 10px; font-size: 12px;")
        self.btn_search.clicked.connect(self._open_search_dialog)

        self.btn_notes = QPushButton("📝 Notes / Clip")
        self.btn_notes.setStyleSheet("padding: 4px 10px; font-size: 12px;")
        self.btn_notes.clicked.connect(lambda: self._open_quick_notes(0))

        self.btn_blackboard = QPushButton("🎨 Blackboard")
        self.btn_blackboard.setStyleSheet("padding: 4px 10px; font-size: 12px;")
        self.btn_blackboard.clicked.connect(self._open_blackboard)

        hb_layout.addWidget(self.header_stats_lbl)
        hb_layout.addSpacing(6)
        hb_layout.addWidget(self.header_srv_lbl)
        hb_layout.addSpacing(10)
        hb_layout.addWidget(self.btn_search)
        hb_layout.addSpacing(6)
        hb_layout.addWidget(self.btn_notes)
        hb_layout.addSpacing(6)
        hb_layout.addWidget(self.btn_blackboard)
        cw_layout.addWidget(header_bar)

        # Stacked Pages (only Dashboard instantiated eagerly; others lazy-load on first visit)
        self.pages = QStackedWidget()
        self.page_dashboard = DashboardPage(
            nav_callback=self.sidebar.set_active_page,
            search_callback=self._open_search_dialog,
            servers_callback=self._open_servers_tab,
        )
        self._loaded_pages[0] = self.page_dashboard
        self.pages.addWidget(self.page_dashboard)
        self._page_placeholders.append(self.page_dashboard)

        for _ in range(1, len(self.PAGE_NAMES)):
            placeholder = QWidget()
            self._page_placeholders.append(placeholder)
            self.pages.addWidget(placeholder)

        cw_layout.addWidget(self.pages, 1)
        root_layout.addWidget(content_wrapper, 1)
        self.setCentralWidget(root)

    def _setup_shortcuts(self) -> None:
        self._search_shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        self._search_shortcut.activated.connect(self._open_search_dialog)

    def _create_page(self, index: int) -> QWidget:
        """Instantiate a page lazily on first access."""
        factories: dict[int, Callable[[], QWidget]] = {
            1: self._make_projects_page,
            2: self._make_system_page,
            3: self._make_knowledge_page,
            4: self._make_ai_page,
            5: self._make_controller_page,
            6: self._make_settings_page,
        }
        widget = factories[index]()
        placeholder = self._page_placeholders[index]
        self.pages.insertWidget(index, widget)
        self.pages.removeWidget(placeholder)
        placeholder.deleteLater()
        self._page_placeholders[index] = widget
        self._loaded_pages[index] = widget
        return widget

    def _make_projects_page(self) -> QWidget:
        from phantom.ui.projects_page import ProjectsPage
        self.page_projects = ProjectsPage(ai_callback=self._send_to_ai)
        return self.page_projects

    def _make_system_page(self) -> QWidget:
        from phantom.ui.system_page import SystemPage
        self.page_system = SystemPage()
        return self.page_system

    def _make_knowledge_page(self) -> QWidget:
        from phantom.ui.knowledge_page import KnowledgePage
        self.page_knowledge = KnowledgePage(ai_callback=self._send_to_ai)
        return self.page_knowledge

    def _make_ai_page(self) -> QWidget:
        from phantom.ui.ai_page import AIPage
        self.page_ai = AIPage()
        return self.page_ai

    def _make_controller_page(self) -> QWidget:
        from phantom.ui.controller_page import ControllerPage
        self.page_controller = ControllerPage()
        return self.page_controller

    def _make_settings_page(self) -> QWidget:
        from phantom.ui.settings_page import SettingsPage
        self.page_settings = SettingsPage()
        return self.page_settings

    def _ensure_page(self, index: int) -> QWidget:
        if index not in self._loaded_pages:
            return self._create_page(index)
        return self._loaded_pages[index]

    def _setup_tray(self) -> None:
        """Setup Windows system tray icon and dynamic context menu."""
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setToolTip(f"{APP_NAME} v{APP_VERSION}")

        icon = self.windowIcon()
        if icon.isNull():
            icon = QApplication.windowIcon()
        if icon.isNull():
            import sys
            candidates = []
            if getattr(sys, "frozen", False):
                meipass = getattr(sys, "_MEIPASS", None)
                if meipass:
                    candidates.append(Path(meipass) / "assets" / "file.ico")
                candidates.append(Path(sys.executable).resolve().parent / "assets" / "file.ico")
            candidates.append(Path(__file__).resolve().parents[3] / "assets" / "file.ico")
            for icon_path in candidates:
                if icon_path.is_file():
                    icon = QIcon(str(icon_path))
                    break
        if icon.isNull():
            icon = self.style().standardIcon(self.style().StandardPixmap.SP_ComputerIcon)
        self.tray_icon.setIcon(icon)

        self.tray_menu = QMenu()
        self.tray_menu.aboutToShow.connect(self._refresh_tray_menu)
        self._refresh_tray_menu()

        self.tray_icon.setContextMenu(self.tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _refresh_tray_menu(self) -> None:
        self.tray_menu.clear()

        open_action = QAction("Open Phantom Cockpit", self)
        open_action.triggered.connect(self._restore_from_tray)
        self.tray_menu.addAction(open_action)

        default_ws = get_default_workspace()
        if default_ws:
            def_name = Path(default_ws).name or default_ws
            def_action = QAction(f"📁 Open Workspace ({def_name})", self)
            def_action.triggered.connect(lambda: launch_default_workspace())
            self.tray_menu.addAction(def_action)

        self.tray_menu.addSeparator()

        bookmarks = get_all_launcher_items()
        for title, cat, empty_msg in (
            ("🌐 Open URLs", "URLs", "(No URLs bookmarked)"),
            ("📁 Open Files", "Files", "(No Files bookmarked)"),
            ("🚀 Run Apps", "Apps", "(No Apps bookmarked)"),
            ("🔖 Other", "Other", "(No Other bookmarked)"),
        ):
            menu = self.tray_menu.addMenu(title)
            items = bookmarks.get(cat, {})
            if items:
                for name, target in sorted(items.items()):
                    act = menu.addAction(name)
                    act.triggered.connect(lambda checked=False, t=target, c=cat: launch_target(t, c))
            else:
                menu.addAction(empty_msg).setEnabled(False)

        self.tray_menu.addSeparator()

        act_search = QAction("⌕ Quick Search (Ctrl+K)...", self)
        act_search.triggered.connect(self._open_search_dialog)
        self.tray_menu.addAction(act_search)

        act_new_proj = QAction("✨ Scaffold New Project...", self)
        act_new_proj.triggered.connect(self._open_new_project_dialog)
        self.tray_menu.addAction(act_new_proj)

        act_new_file = QAction("📄 Quick New File...", self)
        act_new_file.triggered.connect(self._open_new_file_dialog)
        self.tray_menu.addAction(act_new_file)

        act_paint = QAction("🎨 Blackboard / Paint Canvas", self)
        act_paint.triggered.connect(self._open_blackboard)
        self.tray_menu.addAction(act_paint)

        act_notes = QAction("📝 Notes & Common Clipboard", self)
        act_notes.triggered.connect(lambda: self._open_quick_notes(0))
        self.tray_menu.addAction(act_notes)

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
        if not self._ui_timer.isActive():
            self._ui_timer.start(2500)
            self._on_ui_tick()

    def _quit_application(self) -> None:
        self._ui_timer.stop()
        controller_manager.stop()
        server_manager.stop_all()
        if hasattr(self, "tray_icon"):
            self.tray_icon.hide()
        QApplication.quit()

    def closeEvent(self, event: QCloseEvent) -> None:
        minimize_to_tray = get_setting("minimize_to_tray", "1") == "1"
        if minimize_to_tray and hasattr(self, "tray_icon") and self.tray_icon.isVisible():
            self._ui_timer.stop()
            self.hide()
            self.tray_icon.showMessage(
                APP_NAME,
                "Phantom is running in the system tray in the background.",
                QSystemTrayIcon.MessageIcon.Information,
                2000,
            )
            event.ignore()
        else:
            self._ui_timer.stop()
            controller_manager.stop()
            server_manager.stop_all()
            event.accept()

    def show_page(self, index: int) -> None:
        """Lazy-load if needed, switch page, and trigger refresh."""
        if not (0 <= index < len(self.PAGE_NAMES)):
            return
        self._ensure_page(index)
        self.pages.setCurrentIndex(index)
        self.header_page_title.setText(self.PAGE_NAMES[index])

        if index == 0:
            self.page_dashboard.refresh_data()
        elif index == 1:
            self.page_projects.refresh_projects()
        elif index == 2:
            self.page_system.refresh_all()
        elif index == 3:
            self.page_knowledge.refresh_documents()
        elif index == 4:
            self.page_ai.check_status()
        elif index == 5:
            self.page_controller.refresh_status()
        elif index == 6:
            self.page_settings.load_settings()

    def _open_servers_tab(self) -> None:
        self.sidebar.set_active_page(1)
        if hasattr(self, "page_projects"):
            self.page_projects.show_servers_tab()

    def _send_to_ai(self, prompt: str, project_id: int | None = None, doc_id: int | None = None) -> None:
        """Switch to Phantom AI and send a focused prompt from any page."""
        self.sidebar.set_active_page(4)
        if hasattr(self, "page_ai"):
            self.page_ai.ask_prompt(prompt, project_id=project_id, doc_id=doc_id)

    def _open_search_dialog(self) -> None:
        if self._search_dlg is None:
            from phantom.ui.search_page import SearchDialog
            self._search_dlg = SearchDialog(self)
        self._search_dlg.open_and_focus()

    def _open_quick_notes(self, tab_index: int = 0) -> None:
        if self._quick_notes_dlg is None:
            self._quick_notes_dlg = QuickNotesDialog(self, initial_tab=tab_index)
        else:
            self._quick_notes_dlg.tabs.setCurrentIndex(tab_index)
        if tab_index == 1:
            self._quick_notes_dlg.refresh_clipboard()
        self._quick_notes_dlg.show()
        self._quick_notes_dlg.activateWindow()

    def _open_blackboard(self) -> None:
        open_blackboard()

    def _open_new_project_dialog(self) -> None:
        dlg = NewProjectDialog(self)
        if dlg.exec():
            if hasattr(self, "page_projects"):
                self.page_projects.refresh_projects()
            if hasattr(self, "page_dashboard"):
                self.page_dashboard.refresh_data()

    def _open_new_file_dialog(self) -> None:
        dlg = NewFileDialog(self)
        dlg.exec()

    def _open_bookmarks_manager(self) -> None:
        dlg = BookmarksManagerDialog(self)
        if dlg.exec():
            self._refresh_tray_menu()

    def _toggle_startup(self) -> None:
        if is_startup_enabled():
            disable_windows_startup()
        else:
            enable_windows_startup()
        self._refresh_tray_menu()

    def _on_ui_tick(self) -> None:
        """Single shared timer updating both the top header bar and visible dashboard."""
        try:
            stats = system_monitor.get_snapshot(force_fresh=False)
            active_srv = server_manager.get_active_servers()
            self.header_stats_lbl.setText(f"CPU: {stats['cpu_percent']}% | RAM: {stats['ram_percent']}%")
            self.header_srv_lbl.setText(f"{len(active_srv)} Server{'s' if len(active_srv) != 1 else ''} Active")
            if self.pages.currentIndex() == 0 and hasattr(self, "page_dashboard"):
                self.page_dashboard.refresh_telemetry()
        except Exception:
            pass

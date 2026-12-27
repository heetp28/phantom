from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from phantom.core.database import get_recent_activity
from phantom.modules.knowledge.importer import get_documents
from phantom.modules.projects.launcher import open_editor, open_folder, open_terminal
from phantom.modules.projects.manager import get_projects
from phantom.modules.servers.manager import server_manager
from phantom.modules.system.monitor import system_monitor
from phantom.ui.blackboard import open_blackboard
from phantom.ui.launcher_dialogs import BookmarksManagerDialog, NewProjectDialog


class DashboardPage(QWidget):
    """Streamlined developer cockpit dashboard."""

    def __init__(
        self,
        nav_callback: Callable[[int], None] | None = None,
        search_callback: Callable[[], None] | None = None,
        servers_callback: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.nav_callback = nav_callback
        self.search_callback = search_callback
        self.servers_callback = servers_callback
        self._build_ui()

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        scroll_content = QWidget()
        scroll_content.setObjectName("content")
        main_layout = QVBoxLayout(scroll_content)
        main_layout.setContentsMargins(28, 20, 28, 28)
        main_layout.setSpacing(20)

        # 1. Header
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Cockpit Dashboard")
        title.setObjectName("headerTitle")
        title.setStyleSheet("font-size: 20px; font-weight: 800; color: #f8fafc;")

        subtitle = QLabel("Streamlined control plane for your local development environment")
        subtitle.setObjectName("headerSubtitle")
        subtitle.setStyleSheet("font-size: 12px; color: #64748b;")

        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()

        quick_search_btn = QPushButton("⌕ Quick Search (Ctrl+K)")
        quick_search_btn.setObjectName("primary")
        quick_search_btn.setMinimumHeight(38)
        quick_search_btn.setStyleSheet("font-weight: 700; padding: 8px 16px;")
        quick_search_btn.clicked.connect(self._trigger_search)
        header.addWidget(quick_search_btn)
        main_layout.addLayout(header)

        # 2. Metric Stat Cards (4 focused metrics)
        cards_layout = QHBoxLayout()
        cards_layout.setSpacing(12)

        self.card_projects = self._create_stat_card("PROJECTS", "0", "Registered repos", "#818cf8")
        self.card_servers = self._create_stat_card("DEV SERVERS", "0", "Active processes", "#34d399")
        self.card_cpu = self._create_stat_card("CPU LOAD", "0%", "psutil telemetry", "#f59e0b")
        self.card_docs = self._create_stat_card("DOCUMENTS", "0", "Stored summaries", "#38bdf8")

        for card in (self.card_projects, self.card_servers, self.card_cpu, self.card_docs):
            cards_layout.addWidget(card)

        main_layout.addLayout(cards_layout)

        # 3. Balanced Two-Column Workspace
        content_split = QHBoxLayout()
        content_split.setSpacing(20)

        # LEFT: Recent Projects
        left_card = QFrame()
        left_card.setObjectName("card")
        left_layout = QVBoxLayout(left_card)
        left_layout.setContentsMargins(18, 16, 18, 16)
        left_layout.setSpacing(12)

        projects_header = QHBoxLayout()
        p_title = QLabel("📁 Recent Projects")
        p_title.setStyleSheet("font-size: 15px; font-weight: 800; color: #f1f5f9;")
        projects_header.addWidget(p_title)
        projects_header.addStretch()

        view_all_btn = QPushButton("View all →")
        view_all_btn.setStyleSheet("background: transparent; border: none; color: #a78bfa; font-weight: 600; font-size: 12px;")
        view_all_btn.clicked.connect(lambda: self._navigate_to(1))
        projects_header.addWidget(view_all_btn)
        left_layout.addLayout(projects_header)

        self.projects_list = QListWidget()
        self.projects_list.setMinimumHeight(300)
        self.projects_list.setStyleSheet("QListWidget { font-size: 13px; border-radius: 8px; }")
        left_layout.addWidget(self.projects_list, 1)

        p_actions = QHBoxLayout()
        p_actions.setSpacing(8)
        btn_open_folder = QPushButton("📁 Explorer")
        btn_open_folder.setMinimumHeight(36)
        btn_open_folder.clicked.connect(self._open_selected_folder)

        btn_open_code = QPushButton("💻 VS Code / Editor")
        btn_open_code.setMinimumHeight(36)
        btn_open_code.clicked.connect(self._open_selected_editor)

        btn_open_term = QPushButton("⚡ Terminal")
        btn_open_term.setMinimumHeight(36)
        btn_open_term.clicked.connect(self._open_selected_term)

        p_actions.addWidget(btn_open_folder)
        p_actions.addWidget(btn_open_code)
        p_actions.addWidget(btn_open_term)
        left_layout.addLayout(p_actions)

        content_split.addWidget(left_card, 1)

        # RIGHT: Quick Actions + Recent Activity
        right_panel = QVBoxLayout()
        right_panel.setSpacing(18)

        qa_card = QFrame()
        qa_card.setObjectName("card")
        qa_card_layout = QVBoxLayout(qa_card)
        qa_card_layout.setContentsMargins(18, 16, 18, 16)
        qa_card_layout.setSpacing(10)

        qa_head = QLabel("⚡ Quick Actions & Tools")
        qa_head.setStyleSheet("font-size: 15px; font-weight: 800; color: #f1f5f9;")
        qa_card_layout.addWidget(qa_head)

        grid_layout = QGridLayout()
        grid_layout.setSpacing(10)

        qa_scaffold_proj = QPushButton("✨ Scaffold Project")
        qa_scaffold_proj.setMinimumHeight(40)
        qa_scaffold_proj.clicked.connect(self._trigger_scaffold)

        qa_add_proj = QPushButton("+ Projects")
        qa_add_proj.setMinimumHeight(40)
        qa_add_proj.clicked.connect(lambda: self._navigate_to(1))

        qa_dev_srv = QPushButton("🚀 Dev Servers")
        qa_dev_srv.setMinimumHeight(40)
        qa_dev_srv.clicked.connect(self._trigger_servers)

        qa_blackboard = QPushButton("🎨 Blackboard (T)")
        qa_blackboard.setMinimumHeight(40)
        qa_blackboard.clicked.connect(open_blackboard)

        qa_bookmarks = QPushButton("🔖 Bookmarks")
        qa_bookmarks.setMinimumHeight(40)
        qa_bookmarks.clicked.connect(self._trigger_bookmarks)

        qa_ask_ai = QPushButton("🤖 Phantom AI")
        qa_ask_ai.setObjectName("primary")
        qa_ask_ai.setMinimumHeight(40)
        qa_ask_ai.clicked.connect(lambda: self._navigate_to(4))

        grid_layout.addWidget(qa_scaffold_proj, 0, 0)
        grid_layout.addWidget(qa_add_proj, 0, 1)
        grid_layout.addWidget(qa_dev_srv, 1, 0)
        grid_layout.addWidget(qa_blackboard, 1, 1)
        grid_layout.addWidget(qa_bookmarks, 2, 0)
        grid_layout.addWidget(qa_ask_ai, 2, 1)

        qa_card_layout.addLayout(grid_layout)
        right_panel.addWidget(qa_card)

        act_card = QFrame()
        act_card.setObjectName("card")
        act_card_layout = QVBoxLayout(act_card)
        act_card_layout.setContentsMargins(18, 16, 18, 16)
        act_card_layout.setSpacing(10)

        act_header = QLabel("⏱️ Recent Activity Stream")
        act_header.setStyleSheet("font-size: 15px; font-weight: 800; color: #f1f5f9;")
        act_card_layout.addWidget(act_header)

        self.activity_list = QListWidget()
        self.activity_list.setMinimumHeight(240)
        self.activity_list.setStyleSheet("QListWidget { font-size: 12px; border-radius: 8px; }")
        act_card_layout.addWidget(self.activity_list, 1)
        right_panel.addWidget(act_card, 1)

        content_split.addLayout(right_panel, 1)
        main_layout.addLayout(content_split, 1)

        scroll.setWidget(scroll_content)
        root_layout.addWidget(scroll)

        self.refresh_data()

    def _create_stat_card(self, title: str, val: str, subtitle: str, color_hex: str) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(4)

        t_lbl = QLabel(title)
        t_lbl.setStyleSheet(f"color: {color_hex}; font-size: 11px; font-weight: 800; letter-spacing: 0.5px;")
        v_lbl = QLabel(val)
        v_lbl.setStyleSheet("font-size: 26px; font-weight: 800; color: #f8fafc;")
        s_lbl = QLabel(subtitle)
        s_lbl.setStyleSheet("color: #64748b; font-size: 11px;")

        layout.addWidget(t_lbl)
        layout.addWidget(v_lbl)
        layout.addWidget(s_lbl)
        card.setProperty("val_label", v_lbl)
        return card

    def _navigate_to(self, page_index: int) -> None:
        if self.nav_callback:
            self.nav_callback(page_index)

    def _trigger_search(self) -> None:
        if self.search_callback:
            self.search_callback()

    def _trigger_servers(self) -> None:
        if self.servers_callback:
            self.servers_callback()
        else:
            self._navigate_to(1)

    def refresh_data(self) -> None:
        """Reload project lists, activity records, and stat cards."""
        projects = get_projects()
        servers = server_manager.get_active_servers()
        docs = get_documents()

        self.card_projects.property("val_label").setText(str(len(projects)))
        self.card_servers.property("val_label").setText(str(len(servers)))
        self.card_docs.property("val_label").setText(str(len(docs)))

        self.projects_list.clear()
        for p in projects[:15]:
            git_info = f" ({p['git_branch']})" if p.get("git_branch") else ""
            lang_info = f" [{p['language']}]" if p.get("language") else ""
            item_text = f"● {p['name']}{lang_info}{git_info}\n   {p['path']}"
            item = QListWidgetItem(item_text)
            item.setData(Qt.ItemDataRole.UserRole, p["path"])
            self.projects_list.addItem(item)

        if self.projects_list.count() > 0:
            self.projects_list.setCurrentRow(0)

        self.activity_list.clear()
        activities = get_recent_activity(12)
        for act in activities:
            time_str = act.get("timestamp", "").split("T")[-1][:5] if "T" in act.get("timestamp", "") else ""
            item = QListWidgetItem(f"[{time_str}] {act['action']}\n{act.get('details', '')}")
            self.activity_list.addItem(item)

    def refresh_telemetry(self) -> None:
        """Refresh CPU load and active server count from cached telemetry."""
        try:
            snapshot = system_monitor.get_snapshot(force_fresh=False)
            self.card_cpu.property("val_label").setText(f"{snapshot['cpu_percent']}%")
            active_srv = server_manager.get_active_servers()
            self.card_servers.property("val_label").setText(str(len(active_srv)))
        except Exception:
            pass

    def _get_selected_project_path(self) -> str | None:
        item = self.projects_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _open_selected_folder(self) -> None:
        p = self._get_selected_project_path()
        if p:
            open_folder(p)

    def _open_selected_editor(self) -> None:
        p = self._get_selected_project_path()
        if p:
            open_editor(p)

    def _open_selected_term(self) -> None:
        p = self._get_selected_project_path()
        if p:
            open_terminal(p)

    def _trigger_scaffold(self) -> None:
        dlg = NewProjectDialog(self)
        if dlg.exec():
            self.refresh_data()

    def _trigger_bookmarks(self) -> None:
        dlg = BookmarksManagerDialog(self)
        dlg.exec()

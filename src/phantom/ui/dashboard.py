from typing import Any, Callable

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from phantom.core.config import DEFAULT_API_PORT
from phantom.core.database import get_recent_activity
from phantom.core.network import get_local_ip, trigger_allow_firewall
from phantom.modules.backup.manager import get_backup_history
from phantom.modules.knowledge.importer import get_documents
from phantom.modules.projects.launcher import open_editor, open_folder, open_terminal
from phantom.modules.projects.manager import get_projects
from phantom.modules.servers.manager import server_manager
from phantom.modules.system.monitor import system_monitor
from phantom.ui.blackboard import open_blackboard
from phantom.ui.launcher_dialogs import BookmarksManagerDialog, NewProjectDialog


class DashboardPage(QWidget):
    """Spacious, responsive developer cockpit dashboard with scroll area and mobile companion."""

    def __init__(self, nav_callback: Callable[[int], None] | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.nav_callback = nav_callback
        self._build_ui()

        # Refresh telemetry periodically
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh_telemetry)
        self._timer.start(3000)

    def _build_ui(self) -> None:
        # Root layout with scroll area to guarantee no widget is ever squished or shrunk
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

        # 1. Header Title & Quick Search
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Cockpit Dashboard")
        title.setObjectName("headerTitle")
        title.setStyleSheet("font-size: 20px; font-weight: 800; color: #f8fafc;")

        subtitle = QLabel("Visual control plane for your local development environment")
        subtitle.setObjectName("headerSubtitle")
        subtitle.setStyleSheet("font-size: 12px; color: #64748b;")

        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()

        quick_search_btn = QPushButton("⌕ Quick Search")
        quick_search_btn.setObjectName("primary")
        quick_search_btn.setMinimumHeight(38)
        quick_search_btn.setStyleSheet("font-weight: 700; padding: 8px 16px;")
        quick_search_btn.clicked.connect(lambda: self._navigate_to(2))
        header.addWidget(quick_search_btn)
        main_layout.addLayout(header)

        # 2. Metric Stat Cards Row
        cards_layout = QHBoxLayout()
        cards_layout.setSpacing(12)

        self.card_projects = self._create_stat_card("PROJECTS", "0", "Registered repos", "#818cf8")
        self.card_servers = self._create_stat_card("DEV SERVERS", "0", "Active processes", "#34d399")
        self.card_cpu = self._create_stat_card("CPU LOAD", "0%", "psutil telemetry", "#f59e0b")
        self.card_knowledge = self._create_stat_card("KNOWLEDGE", "0", "Indexed study docs", "#38bdf8")
        self.card_backups = self._create_stat_card("BACKUPS", "0", "Verified archives", "#ec4899")

        for card in (self.card_projects, self.card_servers, self.card_cpu, self.card_knowledge, self.card_backups):
            cards_layout.addWidget(card)

        main_layout.addLayout(cards_layout)

        # 3. Dedicated Mobile Companion & Remote Cockpit Card
        mobile_card = QFrame()
        mobile_card.setObjectName("card")
        mobile_card.setStyleSheet("""
            QFrame#card {
                background-color: #151326;
                border: 1.5px solid #7c3aed;
                border-radius: 12px;
                padding: 16px;
            }
        """)
        mc_layout = QVBoxLayout(mobile_card)
        mc_layout.setSpacing(10)

        mc_head = QHBoxLayout()
        mc_title = QLabel("📱 Mobile Companion & Remote Access")
        mc_title.setStyleSheet("font-size: 15px; font-weight: 800; color: #f1f5f9;")
        mc_badge = QLabel("● ONLINE (0.0.0.0:8765)")
        mc_badge.setStyleSheet("""
            background-color: rgba(16, 185, 129, 0.15);
            color: #10b981;
            border: 1px solid rgba(16, 185, 129, 0.35);
            border-radius: 10px;
            padding: 3px 10px;
            font-size: 11px;
            font-weight: 700;
        """)
        mc_head.addWidget(mc_title)
        mc_head.addStretch()
        mc_head.addWidget(mc_badge)
        mc_layout.addLayout(mc_head)

        lan_ip = get_local_ip()
        self.mobile_url_str = f"http://{lan_ip}:{DEFAULT_API_PORT}/"

        url_action_row = QHBoxLayout()
        url_action_row.setSpacing(10)

        self.url_label = QLabel(self.mobile_url_str)
        self.url_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.url_label.setStyleSheet("""
            background-color: #0c0e16;
            color: #38bdf8;
            font-size: 15px;
            font-weight: 800;
            font-family: 'Cascadia Code', 'Consolas', monospace;
            border: 1px solid #334155;
            border-radius: 8px;
            padding: 8px 14px;
        """)
        url_action_row.addWidget(self.url_label, 1)

        btn_copy = QPushButton("📋 Copy Phone Link")
        btn_copy.setMinimumHeight(40)
        btn_copy.setObjectName("primary")
        btn_copy.setStyleSheet("font-weight: 700; padding: 0 14px;")
        btn_copy.clicked.connect(self._copy_mobile_link)
        url_action_row.addWidget(btn_copy)

        btn_open = QPushButton("🌐 Open in Browser")
        btn_open.setMinimumHeight(40)
        btn_open.setStyleSheet("font-weight: 600; padding: 0 14px;")
        btn_open.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.mobile_url_str)))
        url_action_row.addWidget(btn_open)

        btn_firewall = QPushButton("🛡️ Allow in Windows Firewall")
        btn_firewall.setMinimumHeight(40)
        btn_firewall.setToolTip("Click once to open port 8765 in Windows Defender Firewall with administrator elevation")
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
        url_action_row.addWidget(btn_firewall)

        mc_layout.addLayout(url_action_row)

        mc_tip = QLabel(
            "💡 Connection Tip: Connect your smartphone to the same Wi-Fi router (or Windows Mobile Hotspot). "
            "If your phone cannot load the page, click 'Allow in Windows Firewall' above or run Allow_Firewall.bat as Administrator."
        )
        mc_tip.setWordWrap(True)
        mc_tip.setStyleSheet("color: #a5b4fc; font-size: 11px;")
        mc_layout.addWidget(mc_tip)

        main_layout.addWidget(mobile_card)

        # 4. Two-Column Workspace (Balanced 50/50 Split)
        content_split = QHBoxLayout()
        content_split.setSpacing(20)

        # ----------------- LEFT COLUMN: Recent Projects -----------------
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
        self.projects_list.setMinimumHeight(280)
        self.projects_list.setStyleSheet("""
            QListWidget {
                font-size: 13px;
                border-radius: 8px;
            }
        """)
        left_layout.addWidget(self.projects_list, 1)

        # Bottom project action row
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

        # ----------------- RIGHT COLUMN: Quick Actions & Recent Activity -----------------
        right_panel = QVBoxLayout()
        right_panel.setSpacing(18)

        # Card A: Quick Actions (Clean 2-Column Grid)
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

        qa_add_proj = QPushButton("+ Register Project")
        qa_add_proj.setMinimumHeight(40)
        qa_add_proj.clicked.connect(lambda: self._navigate_to(1))

        qa_dev_srv = QPushButton("🚀 Launch Server")
        qa_dev_srv.setMinimumHeight(40)
        qa_dev_srv.clicked.connect(lambda: self._navigate_to(4))

        qa_blackboard = QPushButton("🎨 Blackboard (T)")
        qa_blackboard.setMinimumHeight(40)
        qa_blackboard.clicked.connect(open_blackboard)

        qa_bookmarks = QPushButton("🔖 Bookmarks")
        qa_bookmarks.setMinimumHeight(40)
        qa_bookmarks.clicked.connect(self._trigger_bookmarks)

        qa_ask_ai = QPushButton("🤖 Phantom AI")
        qa_ask_ai.setObjectName("primary")
        qa_ask_ai.setMinimumHeight(40)
        qa_ask_ai.clicked.connect(lambda: self._navigate_to(7))

        grid_layout.addWidget(qa_scaffold_proj, 0, 0)
        grid_layout.addWidget(qa_add_proj, 0, 1)
        grid_layout.addWidget(qa_dev_srv, 1, 0)
        grid_layout.addWidget(qa_blackboard, 1, 1)
        grid_layout.addWidget(qa_bookmarks, 2, 0)
        grid_layout.addWidget(qa_ask_ai, 2, 1)

        qa_card_layout.addLayout(grid_layout)
        right_panel.addWidget(qa_card)

        # Card B: Recent Activity Stream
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
        self.activity_list.setStyleSheet("""
            QListWidget {
                font-size: 12px;
                border-radius: 8px;
            }
        """)
        act_card_layout.addWidget(self.activity_list, 1)
        right_panel.addWidget(act_card, 1)

        content_split.addLayout(right_panel, 1)
        main_layout.addLayout(content_split, 1)

        scroll.setWidget(scroll_content)
        root_layout.addWidget(scroll)

        self.refresh_data()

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

    def refresh_data(self) -> None:
        """Reload project lists, activity records, and stat cards."""
        projects = get_projects()
        servers = server_manager.get_active_servers()
        docs = get_documents()
        backups = get_backup_history()

        # Update Stat Cards
        self.card_projects.property("val_label").setText(str(len(projects)))
        self.card_servers.property("val_label").setText(str(len(servers)))
        self.card_knowledge.property("val_label").setText(str(len(docs)))
        self.card_backups.property("val_label").setText(str(len(backups)))

        # Update Projects List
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

        # Update Activity Feed
        self.activity_list.clear()
        activities = get_recent_activity(12)
        for act in activities:
            time_str = act.get("timestamp", "").split("T")[-1][:5] if "T" in act.get("timestamp", "") else ""
            item = QListWidgetItem(f"[{time_str}] {act['action']}\n{act.get('details', '')}")
            self.activity_list.addItem(item)

    def refresh_telemetry(self) -> None:
        """Periodic background refresh for CPU load and servers."""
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

    def _copy_mobile_link(self) -> None:
        clipboard = QGuiApplication.clipboard()
        clipboard.setText(self.mobile_url_str)
        QMessageBox.information(
            self,
            "Mobile URL Copied",
            f"Copied to clipboard:\n{self.mobile_url_str}\n\nOpen this link on your phone connected to the same Wi-Fi!",
        )

from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from phantom.modules.projects.detector import get_git_commit_history
from phantom.modules.projects.launcher import open_editor, open_folder, open_terminal
from phantom.modules.projects.manager import (
    add_project,
    get_project,
    get_projects,
    refresh_project_metadata,
    remove_project,
    scan_directory_for_projects,
    update_project,
)
from phantom.modules.servers.profiles import (
    auto_generate_profiles_for_project,
    get_launch_profiles,
)
from phantom.ui.servers_page import ServersPage


class ProjectsPage(QWidget):
    """Full-featured project management, detection, and launcher hub."""

    def __init__(
        self,
        ai_callback: Callable[..., None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._selected_project_id: int | None = None
        self._projects_data: list[dict[str, Any]] = []
        self.ai_callback = ai_callback
        self._build_ui()
        self.refresh_projects()

    def _build_ui(self) -> None:
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(16, 12, 16, 12)
        outer_layout.setSpacing(10)

        self.tabs = QTabWidget()
        repos_tab = QWidget()
        main_layout = QVBoxLayout(repos_tab)
        main_layout.setContentsMargins(12, 14, 12, 12)
        main_layout.setSpacing(14)

        # Header & Action Toolbar
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Projects & Servers")
        title.setObjectName("headerTitle")
        subtitle = QLabel("Auto-detect technologies, inspect Git status, launch tools, and run dev servers")
        subtitle.setObjectName("headerSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()

        btn_scaffold = QPushButton("✨ Scaffold New Project")
        btn_scaffold.setObjectName("primary")
        btn_scaffold.clicked.connect(self._scaffold_project_dialog)

        btn_add = QPushButton("+ Add Project Folder")
        btn_add.clicked.connect(self._add_project_dialog)

        btn_scan = QPushButton("🔍 Scan Directory...")
        btn_scan.clicked.connect(self._scan_folder_dialog)

        btn_refresh = QPushButton("Refresh All")
        btn_refresh.clicked.connect(self.refresh_projects)

        for b in (btn_scaffold, btn_add, btn_scan, btn_refresh):
            header.addWidget(b)
        main_layout.addLayout(header)

        # Search / Filter Bar
        search_row = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Filter projects by name, language, or path...")
        self.search_input.textChanged.connect(self._filter_projects)
        search_row.addWidget(self.search_input)
        main_layout.addLayout(search_row)

        # Splitter: Left (Project Table), Right (Inspector & Launch Panel)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(8)

        # Projects Table
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["Name", "Language", "Framework", "Git Branch", "Path"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.itemSelectionChanged.connect(self._on_project_selected)
        self.table.doubleClicked.connect(lambda: self._open_action(open_folder))
        splitter.addWidget(self.table)

        # Inspector Panel
        self.inspector_panel = QFrame()
        self.inspector_panel.setObjectName("card")
        ins_layout = QVBoxLayout(self.inspector_panel)
        ins_layout.setContentsMargins(16, 14, 16, 14)
        ins_layout.setSpacing(10)

        self.ins_name = QLabel("No Project Selected")
        self.ins_name.setStyleSheet("font-size: 16px; font-weight: 800; color: #a78bfa;")
        ins_layout.addWidget(self.ins_name)

        self.ins_path = QLabel("")
        self.ins_path.setStyleSheet("color: #64748b; font-size: 11px;")
        self.ins_path.setWordWrap(True)
        ins_layout.addWidget(self.ins_path)

        # Metadata Details
        self.ins_tech_info = QLabel("Select a project from the table to inspect details.")
        self.ins_tech_info.setStyleSheet("color: #94a3b8; font-size: 12px; margin-top: 6px;")
        self.ins_tech_info.setWordWrap(True)
        ins_layout.addWidget(self.ins_tech_info)

        # Launch Profiles info
        prof_row = QHBoxLayout()
        self.ins_profiles_label = QLabel("Launch Profiles: None")
        self.ins_profiles_label.setStyleSheet("color: #94a3b8; font-size: 12px;")
        btn_auto_profiles = QPushButton("⚡ Auto-Detect Tasks")
        btn_auto_profiles.clicked.connect(self._auto_generate_profiles)
        prof_row.addWidget(self.ins_profiles_label, 1)
        prof_row.addWidget(btn_auto_profiles)
        ins_layout.addLayout(prof_row)

        # Notes
        ins_layout.addWidget(QLabel("Project Notes:"))
        self.notes_editor = QTextEdit()
        self.notes_editor.setPlaceholderText("Add private developer notes, setup reminders, or todo items...")
        ins_layout.addWidget(self.notes_editor, 1)

        btn_save_notes = QPushButton("Save Notes")
        btn_save_notes.clicked.connect(self._save_notes)
        ins_layout.addWidget(btn_save_notes)

        # Launcher Action Buttons
        ins_layout.addWidget(QLabel("Launch Actions:"))
        act_grid = QHBoxLayout()
        self.btn_exp = QPushButton("Explorer")
        self.btn_exp.clicked.connect(lambda: self._open_action(open_folder))
        self.btn_code = QPushButton("VS Code / Editor")
        self.btn_code.setObjectName("primary")
        self.btn_code.clicked.connect(lambda: self._open_action(open_editor))
        self.btn_term = QPushButton("Terminal")
        self.btn_term.clicked.connect(lambda: self._open_action(open_terminal))

        act_grid.addWidget(self.btn_exp)
        act_grid.addWidget(self.btn_code)
        act_grid.addWidget(self.btn_term)
        ins_layout.addLayout(act_grid)

        # Maintenance actions
        maint_row = QHBoxLayout()
        self.btn_re_scan = QPushButton("Re-Scan Tech")
        self.btn_re_scan.clicked.connect(self._re_scan_project)
        self.btn_git_history = QPushButton("Git History")
        self.btn_git_history.clicked.connect(self._show_git_history)
        self.btn_remove = QPushButton("Remove Project")
        self.btn_remove.setObjectName("danger")
        self.btn_remove.clicked.connect(self._remove_project)

        maint_row.addWidget(self.btn_re_scan)
        maint_row.addWidget(self.btn_git_history)
        self.btn_ask_ai = QPushButton("🤖 Ask AI")
        self.btn_ask_ai.setToolTip("Open Phantom AI focused on this project")
        self.btn_ask_ai.clicked.connect(self._ask_ai_about_project)
        maint_row.addWidget(self.btn_ask_ai)
        maint_row.addWidget(self.btn_remove)
        ins_layout.addLayout(maint_row)

        splitter.addWidget(self.inspector_panel)
        splitter.setSizes([650, 400])
        main_layout.addWidget(splitter, 1)

        self.servers_tab = ServersPage(ai_callback=self.ai_callback)
        self.tabs.addTab(repos_tab, "📁 Repositories")
        self.tabs.addTab(self.servers_tab, "🚀 Servers & Tasks")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        outer_layout.addWidget(self.tabs)

    def _on_tab_changed(self, index: int) -> None:
        if index == 1:
            self.servers_tab.refresh_profiles()

    def show_servers_tab(self) -> None:
        self.tabs.setCurrentIndex(1)
        self.servers_tab.refresh_profiles()

    def refresh_projects(self) -> None:
        """Fetch all projects from SQLite database and populate table."""
        self._projects_data = get_projects()
        self._filter_projects(self.search_input.text())
        if hasattr(self, "servers_tab") and self.tabs.currentIndex() == 1:
            self.servers_tab.refresh_profiles()

    def _filter_projects(self, filter_text: str = "") -> None:
        query = filter_text.strip().lower()
        self.table.setRowCount(0)

        filtered = [
            p for p in self._projects_data
            if not query or query in p["name"].lower() or query in p.get("language", "").lower() or query in p["path"].lower()
        ]

        for row_idx, p in enumerate(filtered):
            self.table.insertRow(row_idx)

            dirty = " *" if p.get("git_dirty") else ""
            branch = f"{p.get('git_branch', '')}{dirty}" if p.get("git_branch") else "None"

            item_name = QTableWidgetItem(p["name"])
            item_name.setData(Qt.ItemDataRole.UserRole, p["id"])
            item_lang = QTableWidgetItem(p.get("language") or "General")
            item_fw = QTableWidgetItem(p.get("framework") or "-")
            item_branch = QTableWidgetItem(branch)
            item_path = QTableWidgetItem(p["path"])

            if p.get("git_dirty"):
                item_branch.setForeground(Qt.GlobalColor.yellow)

            self.table.setItem(row_idx, 0, item_name)
            self.table.setItem(row_idx, 1, item_lang)
            self.table.setItem(row_idx, 2, item_fw)
            self.table.setItem(row_idx, 3, item_branch)
            self.table.setItem(row_idx, 4, item_path)

        if self.table.rowCount() > 0 and self._selected_project_id is None:
            self.table.selectRow(0)

    def _on_project_selected(self) -> None:
        selected_rows = self.table.selectedItems()
        if not selected_rows:
            return

        proj_id = self.table.item(self.table.currentRow(), 0).data(Qt.ItemDataRole.UserRole)
        self._selected_project_id = proj_id
        project = get_project(proj_id)
        if not project:
            return

        self.ins_name.setText(project["name"])
        self.ins_path.setText(project["path"])

        dirty_txt = " (uncommitted modifications)" if project.get("git_dirty") else " (clean)"
        branch_txt = project.get("git_branch") or "No Git Repo"

        info_lines = [
            f"• Language: {project.get('language') or 'Unknown'}",
            f"• Framework: {project.get('framework') or 'None detected'}",
            f"• Git Branch: {branch_txt}{dirty_txt if project.get('git_branch') else ''}",
            f"• Registered: {project.get('created_at', '')}",
        ]
        self.ins_tech_info.setText("\n".join(info_lines))
        self.notes_editor.setText(project.get("notes") or "")

        # Check launch profiles
        profiles = get_launch_profiles(proj_id)
        if profiles:
            p_names = [f"'{p['name']}' (port: {p['port'] or 'N/A'})" for p in profiles]
            self.ins_profiles_label.setText(f"Launch Profiles ({len(profiles)}): " + ", ".join(p_names))
        else:
            self.ins_profiles_label.setText("Launch Profiles: None configured (add in Servers & Tasks tab)")

    def _open_action(self, action_func) -> None:
        if self._selected_project_id is None:
            return
        p = get_project(self._selected_project_id)
        if p:
            try:
                action_func(p["path"])
            except Exception as exc:
                QMessageBox.warning(self, "Launch Error", str(exc))

    def _add_project_dialog(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Project Folder", str(Path.home()))
        if not folder:
            return
        try:
            add_project(folder)
            self.refresh_projects()
        except Exception as exc:
            QMessageBox.critical(self, "Could not add project", str(exc))

    def _scan_folder_dialog(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Parent Directory to Scan for Projects", str(Path.home()))
        if not folder:
            return

        candidates = scan_directory_for_projects(folder)
        if not candidates:
            QMessageBox.information(self, "Scan Complete", "No recognized coding projects were found in that folder.")
            return

        reply = QMessageBox.question(
            self,
            "Projects Discovered",
            f"Phantom discovered {len(candidates)} coding projects in:\n{folder}\n\nDo you want to import them all?",
        )
        if reply == QMessageBox.StandardButton.Yes:
            added = 0
            for c in candidates:
                try:
                    add_project(c)
                    added += 1
                except Exception:
                    pass
            self.refresh_projects()
            QMessageBox.information(self, "Import Complete", f"Successfully imported {added} new projects!")

    def _re_scan_project(self) -> None:
        if self._selected_project_id is not None:
            refresh_project_metadata(self._selected_project_id)
            self.refresh_projects()

    def _save_notes(self) -> None:
        if self._selected_project_id is not None:
            update_project(self._selected_project_id, notes=self.notes_editor.toPlainText())
            QMessageBox.information(self, "Saved", "Project notes updated successfully.")

    def _remove_project(self) -> None:
        if self._selected_project_id is None:
            return
        project = get_project(self._selected_project_id)
        if not project:
            return

        reply = QMessageBox.question(
            self,
            "Remove Project",
            f"Remove '{project['name']}' from Phantom?\n\n(Its files on disk will NOT be deleted.)",
        )
        if reply == QMessageBox.StandardButton.Yes:
            remove_project(self._selected_project_id)
            self._selected_project_id = None
            self.refresh_projects()

    def _auto_generate_profiles(self) -> None:
        if self._selected_project_id is None:
            QMessageBox.information(self, "Select Project", "Please select a project to inspect.")
            return

        created = auto_generate_profiles_for_project(self._selected_project_id)
        if created:
            QMessageBox.information(
                self,
                "Profiles Created",
                f"Generated {len(created)} new launch tasks:\n\n" + "\n".join([f"• {c['name']} ({c['command']})" for c in created]),
            )
            self._on_project_selected()
        else:
            QMessageBox.information(
                self,
                "No New Tasks",
                "No additional tasks detected (or existing profiles are already configured).",
            )

    def _show_git_history(self) -> None:
        if self._selected_project_id is None:
            QMessageBox.information(self, "Select Project", "Please select a project.")
            return

        project = get_project(self._selected_project_id)
        if not project:
            return

        commits = get_git_commit_history(Path(project["path"]), limit=10)
        if not commits:
            QMessageBox.information(self, "Git History", "No Git commits found in this project (not a git repo or no commits yet).")
            return

        lines = [f"<b>{c['hash']}</b> ({c['relative_date']}) - <i>{c['author']}</i><br>&nbsp;&nbsp;{c['message']}" for c in commits]
        dlg = QMessageBox(self)
        dlg.setWindowTitle(f"Git Commit History — {project['name']}")
        dlg.setTextFormat(Qt.TextFormat.RichText)
        dlg.setText("<br><br>".join(lines))
        dlg.exec()

    def _ask_ai_about_project(self) -> None:
        if not self.ai_callback:
            return
        if self._selected_project_id is None:
            QMessageBox.information(self, "Select Project", "Please select a project first.")
            return
        project = get_project(self._selected_project_id)
        name = project["name"] if project else "this project"
        self.ai_callback(
            f"Summarize the project '{name}', its recent git activity, and suggested next steps.",
            project_id=self._selected_project_id,
        )

    def _scaffold_project_dialog(self) -> None:
        """Open the New Project scaffolding wizard."""
        from phantom.ui.launcher_dialogs import NewProjectDialog
        dlg = NewProjectDialog(self)
        if dlg.exec():
            self.refresh_projects()

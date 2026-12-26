
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QLabel,
    QPushButton,
    QListWidget,
    QListWidgetItem,
    QStackedWidget,
    QFileDialog,
    QMessageBox,
    QLineEdit,
    QFormLayout,
    QFrame,
)

from phantom.database import get_setting, set_setting
from phantom.project_manager import (
    add_project,
    get_projects,
    remove_project,
    open_project_folder,
    open_project_in_vscode,
    open_project_terminal,
)


APP_STYLE = """
QMainWindow, QWidget#content {
    background-color: #111318;
    color: #E7EAF0;
    font-size: 14px;
}

QWidget#sidebar {
    background-color: #191C23;
    min-width: 175px;
    max-width: 175px;
}

QLabel#logo {
    font-size: 25px;
    font-weight: bold;
    color: #B7A1FF;
    padding: 8px;
}

QLabel#pageTitle {
    font-size: 25px;
    font-weight: bold;
}

QLabel#muted {
    color: #9BA3B4;
}

QPushButton {
    background-color: #252A34;
    color: #E7EAF0;
    border: 1px solid #353B48;
    border-radius: 7px;
    padding: 9px 13px;
}

QPushButton:hover {
    background-color: #343B4A;
}

QPushButton#navButton {
    text-align: left;
    padding: 12px;
    border: none;
    background-color: transparent;
}

QPushButton#navButton:hover {
    background-color: #292D38;
}

QPushButton#primary {
    background-color: #7658E8;
    border: none;
    font-weight: bold;
}

QPushButton#primary:hover {
    background-color: #886FF0;
}

QListWidget, QLineEdit {
    background-color: #191C23;
    color: #E7EAF0;
    border: 1px solid #353B48;
    border-radius: 7px;
    padding: 7px;
}

QListWidget::item {
    padding: 12px;
    border-radius: 5px;
}

QListWidget::item:selected {
    background-color: #34304A;
}

QFrame#panel {
    background-color: #191C23;
    border: 1px solid #303542;
    border-radius: 10px;
}

QLabel#statValue {
    font-size: 30px;
    font-weight: bold;
    color: #B7A1FF;
}

QLabel#projectName {
    font-size: 17px;
    font-weight: bold;
}

QLabel#projectPath {
    color: #9BA3B4;
}
"""


class PhantomWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Phantom")
        self.resize(1100, 700)
        self.setMinimumSize(850, 550)
        self.setStyleSheet(APP_STYLE)

        self.pages = QStackedWidget()
        self.project_list = QListWidget()
        self.project_count_label = QLabel("0")
        self.vscode_input = QLineEdit()

        self._build_layout()
        self.refresh_projects()
        self.show_page(0)

    def _build_layout(self):
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(12, 20, 12, 16)

        logo = QLabel("👻 PHANTOM")
        logo.setObjectName("logo")
        sidebar_layout.addWidget(logo)

        subtitle = QLabel("Personal computer hub")
        subtitle.setObjectName("muted")
        sidebar_layout.addWidget(subtitle)
        sidebar_layout.addSpacing(25)

        nav_items = [
            ("⌂   Dashboard", 0),
            ("▣   Projects", 1),
            ("⚙   Settings", 2),
        ]

        for label, page_index in nav_items:
            button = QPushButton(label)
            button.setObjectName("navButton")
            button.clicked.connect(
                lambda checked=False, index=page_index:
                    self.show_page(index)
            )
            sidebar_layout.addWidget(button)

        sidebar_layout.addStretch()

        version = QLabel("Phantom v0.1.0")
        version.setObjectName("muted")
        sidebar_layout.addWidget(version)

        content = QWidget()
        content.setObjectName("content")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(28, 25, 28, 25)

        content_layout.addWidget(self.pages)

        self.pages.addWidget(self._build_dashboard())
        self.pages.addWidget(self._build_projects_page())
        self.pages.addWidget(self._build_settings_page())

        root_layout.addWidget(sidebar)
        root_layout.addWidget(content, 1)

        self.setCentralWidget(root)

    def _make_title(self, title, subtitle):
        layout = QVBoxLayout()

        heading = QLabel(title)
        heading.setObjectName("pageTitle")

        description = QLabel(subtitle)
        description.setObjectName("muted")
        description.setWordWrap(True)

        layout.addWidget(heading)
        layout.addWidget(description)
        layout.addSpacing(15)

        return layout

    def _build_dashboard(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        layout.addLayout(self._make_title(
            "Welcome to Phantom",
            "Your projects, tools and workspace in one place."
        ))

        stats = QFrame()
        stats.setObjectName("panel")
        stats_layout = QVBoxLayout(stats)

        label = QLabel("REGISTERED PROJECTS")
        label.setObjectName("muted")

        self.project_count_label.setObjectName("statValue")

        stats_layout.addWidget(label)
        stats_layout.addWidget(self.project_count_label)
        stats_layout.addWidget(QLabel("Projects saved in Phantom"))

        layout.addWidget(stats)
        layout.addSpacing(20)

        quick_title = QLabel("Quick actions")
        quick_title.setObjectName("projectName")
        layout.addWidget(quick_title)

        add_button = QPushButton("+ Add a project")
        add_button.setObjectName("primary")
        add_button.clicked.connect(self.add_project_dialog)
        layout.addWidget(add_button)

        projects_button = QPushButton("View all projects")
        projects_button.clicked.connect(lambda: self.show_page(1))
        layout.addWidget(projects_button)

        layout.addSpacing(20)

        info = QLabel(
            "Phantom v0.1 is the foundation of your personal hub.\n\n"
            "Next milestones: project detection, Git integration, "
            "system monitoring, search and local AI."
        )
        info.setObjectName("muted")
        info.setWordWrap(True)
        layout.addWidget(info)

        layout.addStretch()
        return page

    def _build_projects_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        layout.addLayout(self._make_title(
            "Projects",
            "Register existing folders and launch your development tools."
        ))

        toolbar = QHBoxLayout()

        add_button = QPushButton("+ Add project")
        add_button.setObjectName("primary")
        add_button.clicked.connect(self.add_project_dialog)

        refresh_button = QPushButton("Refresh")
        refresh_button.clicked.connect(self.refresh_projects)

        toolbar.addWidget(add_button)
        toolbar.addWidget(refresh_button)
        toolbar.addStretch()

        layout.addLayout(toolbar)

        self.project_list.itemSelectionChanged.connect(
            self.update_project_actions
        )
        self.project_list.itemDoubleClicked.connect(
            self.open_selected_folder
        )

        layout.addWidget(self.project_list, 1)

        actions = QHBoxLayout()

        self.open_button = QPushButton("Open folder")
        self.vscode_button = QPushButton("Open in VS Code")
        self.terminal_button = QPushButton("Open terminal")
        self.remove_button = QPushButton("Remove")

        self.open_button.clicked.connect(self.open_selected_folder)
        self.vscode_button.clicked.connect(self.open_selected_vscode)
        self.terminal_button.clicked.connect(self.open_selected_terminal)
        self.remove_button.clicked.connect(self.remove_selected_project)

        for button in (
            self.open_button,
            self.vscode_button,
            self.terminal_button,
            self.remove_button,
        ):
            actions.addWidget(button)

        layout.addLayout(actions)
        return page

    def _build_settings_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        layout.addLayout(self._make_title(
            "Settings",
            "Configure how Phantom launches your development tools."
        ))

        form = QFormLayout()

        self.vscode_input.setPlaceholderText(
            "Leave blank to use the 'code' command"
        )
        self.vscode_input.setText(get_setting("vscode_path", ""))

        browse_button = QPushButton("Browse...")
        browse_button.clicked.connect(self.browse_vscode)

        vscode_row = QHBoxLayout()
        vscode_row.addWidget(self.vscode_input, 1)
        vscode_row.addWidget(browse_button)

        form.addRow("VS Code executable:", vscode_row)
        layout.addLayout(form)

        save_button = QPushButton("Save settings")
        save_button.setObjectName("primary")
        save_button.clicked.connect(self.save_settings)
        layout.addWidget(save_button)

        note = QLabel(
            "If VS Code is available through your PATH, leave its "
            "executable path empty. Otherwise, browse to Code.exe "
            "or configure the appropriate executable for your setup."
        )
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        layout.addStretch()
        return page

    def show_page(self, index):
        self.pages.setCurrentIndex(index)

        if index == 1:
            self.refresh_projects()

        if index == 2:
            self.vscode_input.setText(get_setting("vscode_path", ""))

    def refresh_projects(self):
        selected_id = None
        current_item = self.project_list.currentItem()

        if current_item:
            selected_id = current_item.data(Qt.ItemDataRole.UserRole)

        self.project_list.clear()

        try:
            projects = get_projects()

            for project in projects:
                item = QListWidgetItem(
                    f"{project['name']}\n{project['path']}"
                )
                item.setData(
                    Qt.ItemDataRole.UserRole,
                    project["id"]
                )
                item.setData(
                    Qt.ItemDataRole.UserRole + 1,
                    project["path"]
                )
                item.setToolTip(project["path"])
                self.project_list.addItem(item)

                if project["id"] == selected_id:
                    self.project_list.setCurrentItem(item)

            self.project_count_label.setText(str(len(projects)))

        except Exception as exc:
            self.show_error("Could not load projects", exc)

        self.update_project_actions()

    def add_project_dialog(self):
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select a project folder",
            str(Path.home()),
        )

        if not folder:
            return

        try:
            add_project(folder)
            self.refresh_projects()
            self.show_page(1)

        except Exception as exc:
            self.show_error("Could not add project", exc)

    def get_selected_project(self):
        item = self.project_list.currentItem()

        if not item:
            return None

        return {
            "id": item.data(Qt.ItemDataRole.UserRole),
            "path": item.data(Qt.ItemDataRole.UserRole + 1),
        }

    def update_project_actions(self):
        enabled = self.get_selected_project() is not None

        for button in (
            self.open_button,
            self.vscode_button,
            self.terminal_button,
            self.remove_button,
        ):
            button.setEnabled(enabled)

    def run_project_action(self, action):
        project = self.get_selected_project()

        if not project:
            return

        try:
            action(project["path"])

        except Exception as exc:
            self.show_error("Could not open project", exc)

    def open_selected_folder(self, item=None):
        self.run_project_action(open_project_folder)

    def open_selected_vscode(self):
        self.run_project_action(open_project_in_vscode)

    def open_selected_terminal(self):
        self.run_project_action(open_project_terminal)

    def remove_selected_project(self):
        project = self.get_selected_project()

        if not project:
            return

        answer = QMessageBox.question(
            self,
            "Remove project",
            "Remove this project from Phantom?\n\n"
            "Its files will NOT be deleted.",
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            remove_project(project["id"])
            self.refresh_projects()

        except Exception as exc:
            self.show_error("Could not remove project", exc)

    def browse_vscode(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select VS Code executable",
            "",
            "Executable (*.exe);;All files (*)",
        )

        if file_path:
            self.vscode_input.setText(file_path)

    def save_settings(self):
        value = self.vscode_input.text().strip()

        if value and not Path(value).is_file():
            QMessageBox.warning(
                self,
                "Invalid path",
                "The selected VS Code executable does not exist.",
            )
            return

        try:
            set_setting("vscode_path", value)

            QMessageBox.information(
                self,
                "Settings saved",
                "Your settings have been saved.",
            )

        except Exception as exc:
            self.show_error("Could not save settings", exc)

    def show_error(self, title, error):
        QMessageBox.critical(self, title, str(error))

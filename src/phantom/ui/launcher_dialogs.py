import os
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from phantom.modules.launcher.manager import (
    add_launcher_bookmark,
    get_all_launcher_items,
    get_default_workspace,
    launch_target,
    remove_launcher_bookmark,
    set_default_workspace,
)
from phantom.modules.projects.scaffolder import (
    INVALID_PATH_CHARS,
    scaffold_new_file,
    scaffold_project,
    validate_project_name,
)


class NewProjectDialog(QDialog):
    """Scaffold a new project directory structure and templates (ProjectOpener Merger)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Scaffold New Project")
        self.resize(480, 520)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        header = QLabel("✨ Bootstrap New Project")
        header.setStyleSheet("font-size: 16px; font-weight: 800; color: #a78bfa;")
        layout.addWidget(header)

        sub = QLabel("Create starter codebase, folder structure, starter templates, and Git repository.")
        sub.setStyleSheet("color: #94a3b8; font-size: 12px;")
        sub.setWordWrap(True)
        layout.addWidget(sub)

        form = QFormLayout()
        form.setSpacing(10)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("e.g. MyAwesomeApp")
        form.addRow("Project Name:", self.name_edit)

        dir_box = QHBoxLayout()
        self.dir_edit = QLineEdit()
        default_dir = get_default_workspace() or str(Path.home() / "Documents")
        self.dir_edit.setText(default_dir)
        btn_browse = QPushButton("Browse...")
        btn_browse.clicked.connect(self._browse_dir)
        dir_box.addWidget(self.dir_edit)
        dir_box.addWidget(btn_browse)
        form.addRow("Parent Folder:", dir_box)

        self.type_combo = QComboBox()
        self.type_combo.addItems(["Python", "Java", "C", "C++", "Web", "Node.js", "Other"])
        form.addRow("Project Type:", self.type_combo)

        layout.addLayout(form)

        # Options group
        opts_group = QGroupBox("Directory & File Structure")
        opts_layout = QVBoxLayout(opts_group)

        self.cb_src = QCheckBox("Source Directory (src/)")
        self.cb_src.setChecked(True)
        self.cb_public = QCheckBox("Public Directory (public/)")
        self.cb_docs = QCheckBox("Documentation (docs/)")
        self.cb_docs.setChecked(True)
        self.cb_data = QCheckBox("Data Directory (data/)")
        self.cb_test = QCheckBox("Test Suite (test/)")
        self.cb_test.setChecked(True)
        self.cb_readme = QCheckBox("Generate README.md")
        self.cb_readme.setChecked(True)
        self.cb_env = QCheckBox("Generate .env configuration")
        self.cb_env.setChecked(True)
        self.cb_git = QCheckBox("Initialize Git repository & initial commit")
        self.cb_git.setChecked(True)
        self.cb_register = QCheckBox("Auto-register in Phantom Cockpit")
        self.cb_register.setChecked(True)
        self.cb_open = QCheckBox("Open containing folder in Explorer")
        self.cb_open.setChecked(True)

        for cb in (
            self.cb_src, self.cb_public, self.cb_docs, self.cb_data,
            self.cb_test, self.cb_readme, self.cb_env, self.cb_git,
            self.cb_register, self.cb_open,
        ):
            opts_layout.addWidget(cb)

        layout.addWidget(opts_group)

        # Action buttons
        btn_bar = QHBoxLayout()
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        self.btn_create = QPushButton("Create Project")
        self.btn_create.setObjectName("primary")
        self.btn_create.clicked.connect(self._create_project)

        btn_bar.addStretch()
        btn_bar.addWidget(btn_cancel)
        btn_bar.addWidget(self.btn_create)
        layout.addLayout(btn_bar)

    def _browse_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Parent Folder", self.dir_edit.text())
        if folder:
            self.dir_edit.setText(folder)

    def _create_project(self) -> None:
        name = self.name_edit.text().strip()
        base = self.dir_edit.text().strip()

        ok, msg = validate_project_name(name)
        if not ok:
            QMessageBox.warning(self, "Invalid Name", msg)
            return

        if not base or not os.path.isdir(base):
            QMessageBox.warning(self, "Invalid Directory", "Please select an existing parent directory.")
            return

        success, result_msg, proj_path = scaffold_project(
            base_path=base,
            project_name=name,
            project_type=self.type_combo.currentText(),
            create_src=self.cb_src.isChecked(),
            create_public=self.cb_public.isChecked(),
            create_docs=self.cb_docs.isChecked(),
            create_data=self.cb_data.isChecked(),
            create_test=self.cb_test.isChecked(),
            create_readme=self.cb_readme.isChecked(),
            create_env=self.cb_env.isChecked(),
            init_git=self.cb_git.isChecked(),
            register_in_phantom=self.cb_register.isChecked(),
            open_in_explorer=self.cb_open.isChecked(),
        )

        if success:
            QMessageBox.information(self, "Project Created", f"{result_msg}\n\nLocation: {proj_path}")
            self.accept()
        else:
            QMessageBox.critical(self, "Error", result_msg)


class NewFileDialog(QDialog):
    """Quick file creation dialog (ProjectOpener Merger)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Create New File")
        self.resize(420, 240)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        header = QLabel("📄 Quick File Creator")
        header.setStyleSheet("font-size: 15px; font-weight: 700; color: #f1f5f9;")
        layout.addWidget(header)

        form = QFormLayout()
        form.setSpacing(8)

        dir_box = QHBoxLayout()
        self.dir_edit = QLineEdit(get_default_workspace() or str(Path.home() / "Documents"))
        btn_browse = QPushButton("Browse...")
        btn_browse.clicked.connect(self._browse_dir)
        dir_box.addWidget(self.dir_edit)
        dir_box.addWidget(btn_browse)
        form.addRow("Directory:", dir_box)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("e.g. script.py, index.html, notes.txt")
        form.addRow("Filename:", self.name_edit)

        self.cb_open = QCheckBox("Open folder in Explorer after creating")
        self.cb_open.setChecked(True)
        form.addRow("", self.cb_open)

        layout.addLayout(form)

        btn_bar = QHBoxLayout()
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_create = QPushButton("Create File")
        btn_create.setObjectName("primary")
        btn_create.clicked.connect(self._create_file)

        btn_bar.addStretch()
        btn_bar.addWidget(btn_cancel)
        btn_bar.addWidget(btn_create)
        layout.addLayout(btn_bar)

    def _browse_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Directory", self.dir_edit.text())
        if folder:
            self.dir_edit.setText(folder)

    def _create_file(self) -> None:
        folder = self.dir_edit.text().strip()
        filename = self.name_edit.text().strip()

        if not folder or not os.path.isdir(folder):
            QMessageBox.warning(self, "Directory Error", "Please provide a valid directory.")
            return

        if not filename:
            QMessageBox.warning(self, "Filename Error", "Please specify a filename.")
            return

        ok, msg, path = scaffold_new_file(folder, filename, open_after=self.cb_open.isChecked())
        if ok:
            QMessageBox.information(self, "File Created", f"{msg}\n\nPath: {path}")
            self.accept()
        else:
            QMessageBox.critical(self, "Error", msg)


class BookmarksManagerDialog(QDialog):
    """Dynamic Options & Quick Launcher Bookmarks Manager (ProjectOpener Merger)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Quick Launcher & Bookmarks Manager")
        self.resize(600, 480)
        self._build_ui()
        self._load_data()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        header = QLabel("🔖 Quick Launcher Bookmarks (ProjectOpener Engine)")
        header.setStyleSheet("font-size: 16px; font-weight: 800; color: #a78bfa;")
        layout.addWidget(header)

        # Default Workspace setting
        def_box = QHBoxLayout()
        def_box.addWidget(QLabel("Default Workspace Folder:"))
        self.def_edit = QLineEdit()
        self.def_edit.setText(get_default_workspace())
        btn_def_browse = QPushButton("Browse...")
        btn_def_browse.clicked.connect(self._browse_default)
        btn_def_save = QPushButton("Save Default")
        btn_def_save.clicked.connect(self._save_default)

        def_box.addWidget(self.def_edit, 1)
        def_box.addWidget(btn_def_browse)
        def_box.addWidget(btn_def_save)
        layout.addLayout(def_box)

        # Split: Left categories list, Right items list + Add form
        body_split = QHBoxLayout()

        # Category Selector
        left_panel = QVBoxLayout()
        left_panel.addWidget(QLabel("Category:"))
        self.cat_list = QListWidget()
        for cat in ("URLs", "Files", "Apps", "Other"):
            self.cat_list.addItem(cat)
        self.cat_list.setCurrentRow(0)
        self.cat_list.currentRowChanged.connect(self._load_items_for_selected_cat)
        left_panel.addWidget(self.cat_list)
        body_split.addLayout(left_panel, 1)

        # Items List
        right_panel = QVBoxLayout()
        right_panel.addWidget(QLabel("Saved Bookmarks:"))
        self.items_list = QListWidget()
        right_panel.addWidget(self.items_list, 1)

        # Buttons under items list: Launch / Delete
        item_action_bar = QHBoxLayout()
        btn_launch = QPushButton("🚀 Open / Launch")
        btn_launch.clicked.connect(self._launch_selected)
        btn_delete = QPushButton("Delete Selected")
        btn_delete.setObjectName("btnDanger")
        btn_delete.clicked.connect(self._delete_selected)
        item_action_bar.addWidget(btn_launch)
        item_action_bar.addWidget(btn_delete)
        right_panel.addLayout(item_action_bar)

        # Add Bookmark Form
        add_group = QGroupBox("Add New Bookmark")
        add_form = QFormLayout(add_group)

        self.add_name = QLineEdit()
        self.add_name.setPlaceholderText("Display Name")
        add_form.addRow("Name:", self.add_name)

        target_row = QHBoxLayout()
        target_row.setSpacing(6)
        self.add_target = QLineEdit()
        self.add_target.setPlaceholderText("https://... or D:/path/to/target or app.exe")
        self.btn_browse_target = QPushButton("📁 Browse Folder...")
        self.btn_browse_target.clicked.connect(self._browse_target)

        self.btn_browse_file = QPushButton("📄 File...")
        self.btn_browse_file.setToolTip("Select a specific file rather than a folder")
        self.btn_browse_file.clicked.connect(self._browse_file)

        target_row.addWidget(self.add_target, 1)
        target_row.addWidget(self.btn_browse_target)
        target_row.addWidget(self.btn_browse_file)
        add_form.addRow("Target:", target_row)

        btn_add = QPushButton("+ Add Bookmark")
        btn_add.setObjectName("primary")
        btn_add.clicked.connect(self._add_bookmark)
        add_form.addRow("", btn_add)

        right_panel.addWidget(add_group)
        body_split.addLayout(right_panel, 2)
        layout.addLayout(body_split, 1)

        # Footer
        footer = QHBoxLayout()
        footer.addStretch()
        btn_done = QPushButton("Close")
        btn_done.clicked.connect(self.accept)
        footer.addWidget(btn_done)
        layout.addLayout(footer)

    def _browse_default(self) -> None:
        f = QFileDialog.getExistingDirectory(self, "Select Default Workspace Folder", self.def_edit.text())
        if f:
            self.def_edit.setText(f)

    def _save_default(self) -> None:
        p = self.def_edit.text().strip()
        set_default_workspace(p)
        QMessageBox.information(self, "Saved", f"Default workspace folder updated:\n{p}")

    def _get_current_category(self) -> str:
        item = self.cat_list.currentItem()
        return item.text() if item else "URLs"

    def _load_data(self) -> None:
        self._load_items_for_selected_cat()

    def _load_items_for_selected_cat(self) -> None:
        self.items_list.clear()
        cat = self._get_current_category()
        all_items = get_all_launcher_items()
        cat_items = all_items.get(cat, {})

        for name, target in sorted(cat_items.items()):
            w_item = QListWidgetItem(f"● {name}\n   {target}")
            w_item.setData(Qt.ItemDataRole.UserRole, name)
            w_item.setData(Qt.ItemDataRole.UserRole + 1, target)
            self.items_list.addItem(w_item)

        if self.items_list.count() > 0:
            self.items_list.setCurrentRow(0)

        # Adapt browse button text, tooltips, and file picker mode based on category
        if cat == "URLs":
            self.btn_browse_target.setText("🌐 URL")
            self.btn_browse_target.setEnabled(False)
            self.btn_browse_target.setToolTip("Enter a web URL directly into the field")
            self.btn_browse_file.setVisible(False)
            self.add_target.setPlaceholderText("https://github.com or https://...")
        elif cat == "Files":
            self.btn_browse_target.setText("📁 Browse Folder...")
            self.btn_browse_target.setEnabled(True)
            self.btn_browse_target.setToolTip("Select a folder or workspace directory")
            self.btn_browse_file.setVisible(True)
            self.add_target.setPlaceholderText("D:/Projects/MyWorkspace or folder path")
        elif cat == "Apps":
            self.btn_browse_target.setText("🚀 Browse Runnable (.exe)...")
            self.btn_browse_target.setEnabled(True)
            self.btn_browse_target.setToolTip("Select an application executable (.exe), script (.bat/.cmd), or shortcut")
            self.btn_browse_file.setVisible(False)
            self.add_target.setPlaceholderText("C:/Program Files/.../app.exe or script.bat")
        else:
            self.btn_browse_target.setText("📂 Browse Target...")
            self.btn_browse_target.setEnabled(True)
            self.btn_browse_target.setToolTip("Select target folder or file")
            self.btn_browse_file.setVisible(True)
            self.add_target.setPlaceholderText("Target folder, file, or URL")

    def _browse_target(self) -> None:
        cat = self._get_current_category()
        if cat == "Apps":
            f, _ = QFileDialog.getOpenFileName(
                self,
                "Select Application Runnable",
                "",
                "Runnables & Executables (*.exe *.bat *.cmd *.ps1 *.vbs *.lnk);;All Files (*)",
            )
            if f:
                self.add_target.setText(f)
                if not self.add_name.text().strip():
                    self.add_name.setText(Path(f).stem)
        elif cat == "Files":
            # Files category default: select folder as requested
            f = QFileDialog.getExistingDirectory(self, "Select Folder / Directory", "")
            if f:
                self.add_target.setText(f)
                if not self.add_name.text().strip():
                    self.add_name.setText(Path(f).name or f)
        else:
            f = QFileDialog.getExistingDirectory(self, "Select Folder or Target", "")
            if f:
                self.add_target.setText(f)
                if not self.add_name.text().strip():
                    self.add_name.setText(Path(f).name or f)

    def _browse_file(self) -> None:
        """Allow selecting an individual file for Files/Other categories."""
        f, _ = QFileDialog.getOpenFileName(self, "Select File", "", "All Files (*)")
        if f:
            self.add_target.setText(f)
            if not self.add_name.text().strip():
                self.add_name.setText(Path(f).name)


    def _launch_selected(self) -> None:
        item = self.items_list.currentItem()
        if not item:
            return
        target = item.data(Qt.ItemDataRole.UserRole + 1)
        cat = self._get_current_category()
        ok, msg = launch_target(target, cat)
        if not ok:
            QMessageBox.warning(self, "Launch Error", msg)

    def _delete_selected(self) -> None:
        item = self.items_list.currentItem()
        if not item:
            return
        name = item.data(Qt.ItemDataRole.UserRole)
        cat = self._get_current_category()

        if QMessageBox.question(self, "Confirm Delete", f"Delete bookmark '{name}' from {cat}?") == QMessageBox.StandardButton.Yes:
            remove_launcher_bookmark(cat, name)
            self._load_items_for_selected_cat()

    def _add_bookmark(self) -> None:
        cat = self._get_current_category()
        name = self.add_name.text().strip()
        target = self.add_target.text().strip()

        if not name or not target:
            QMessageBox.warning(self, "Empty Fields", "Name and Target path cannot be empty.")
            return

        ok, msg = add_launcher_bookmark(cat, name, target)
        if ok:
            self.add_name.clear()
            self.add_target.clear()
            self._load_items_for_selected_cat()
        else:
            QMessageBox.critical(self, "Error", msg)

from typing import Any, Callable

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from phantom.core.events import bus
from phantom.modules.projects.manager import get_projects
from phantom.modules.servers.manager import server_manager
from phantom.modules.servers.profiles import (
    add_launch_profile,
    delete_launch_profile,
    get_launch_profiles,
)


class LaunchProfileDialog(QDialog):
    """Dialog for creating a new launch configuration."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Configure Development Launch Task")
        self.resize(460, 320)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.project_combo = QComboBox()
        projects = get_projects()
        for p in projects:
            self.project_combo.addItem(p["name"], p["id"])
        form.addRow("Target Project:", self.project_combo)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("e.g. Frontend Dev Server, API Backend")
        form.addRow("Task Name:", self.name_input)

        self.command_input = QLineEdit()
        self.command_input.setPlaceholderText("e.g. npm run dev, python -m uvicorn app:app --port 8000")
        form.addRow("Shell Command:", self.command_input)

        self.port_spin = QSpinBox()
        self.port_spin.setRange(0, 65535)
        self.port_spin.setValue(0)
        self.port_spin.setSpecialValueText("None (0)")
        form.addRow("Target Port:", self.port_spin)

        self.env_input = QLineEdit()
        self.env_input.setPlaceholderText("KEY=VALUE (optional)")
        form.addRow("Environment:", self.env_input)

        layout.addLayout(form)

        btn_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btn_box.accepted.connect(self._validate_and_accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _validate_and_accept(self) -> None:
        if not self.name_input.text().strip():
            QMessageBox.warning(self, "Validation Error", "Please provide a task name.")
            return
        if not self.command_input.text().strip():
            QMessageBox.warning(self, "Validation Error", "Please enter a shell command to execute.")
            return
        self.accept()

    def get_data(self) -> dict[str, Any]:
        return {
            "project_id": self.project_combo.currentData(),
            "name": self.name_input.text().strip(),
            "command": self.command_input.text().strip(),
            "port": self.port_spin.value(),
            "env_vars": self.env_input.text().strip(),
        }


class ServersPage(QWidget):
    """Development server management and live terminal log monitor."""

    def __init__(
        self,
        ai_callback: Callable[..., None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._selected_profile_id: int | None = None
        self.ai_callback = ai_callback
        self._build_ui()

        # Update log viewer and statuses
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh_status)
        self._timer.start(1500)

        bus.subscribe("server_log", self._on_server_log_event)
        self.refresh_profiles()

    def _build_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(14)

        # Header & Actions
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Server & Task Control")
        title.setObjectName("headerTitle")
        subtitle = QLabel("Start, stop, and monitor background development servers with real-time log output")
        subtitle.setObjectName("headerSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()

        btn_new_profile = QPushButton("+ New Launch Profile")
        btn_new_profile.setObjectName("primary")
        btn_new_profile.clicked.connect(self._open_new_profile_dialog)

        btn_start_all = QPushButton("Start All")
        btn_start_all.setObjectName("success")
        btn_start_all.clicked.connect(self._start_all_servers)

        btn_stop_all = QPushButton("Stop All")
        btn_stop_all.setObjectName("danger")
        btn_stop_all.clicked.connect(self._stop_all_servers)

        for b in (btn_new_profile, btn_start_all, btn_stop_all):
            header.addWidget(b)
        main_layout.addLayout(header)

        # Splitter: Profiles Table (Top/Left) vs Live Logs Terminal (Bottom/Right)
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setHandleWidth(8)

        # Top: Profiles Control Table
        top_box = QFrame()
        top_box.setObjectName("card")
        tb_layout = QVBoxLayout(top_box)
        tb_layout.setContentsMargins(12, 12, 12, 12)

        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["Status", "Task Name", "Project", "Command", "Port", "PID / Uptime"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.itemSelectionChanged.connect(self._on_profile_selected)
        tb_layout.addWidget(self.table)

        # Action Toolbar for Selected Task
        actions_row = QHBoxLayout()
        self.btn_start = QPushButton("▶ Start Server")
        self.btn_start.setObjectName("success")
        self.btn_start.clicked.connect(self._start_selected_server)

        self.btn_stop = QPushButton("⏹ Stop Server")
        self.btn_stop.setObjectName("danger")
        self.btn_stop.clicked.connect(self._stop_selected_server)

        self.btn_restart = QPushButton("🔄 Restart")
        self.btn_restart.clicked.connect(self._restart_selected_server)

        self.btn_delete = QPushButton("Delete Profile")
        self.btn_delete.clicked.connect(self._delete_selected_profile)

        for b in (self.btn_start, self.btn_stop, self.btn_restart, self.btn_delete):
            actions_row.addWidget(b)
        actions_row.addStretch()
        tb_layout.addLayout(actions_row)
        splitter.addWidget(top_box)

        # Bottom: Terminal Log Stream
        log_box = QFrame()
        log_box.setObjectName("card")
        lb_layout = QVBoxLayout(log_box)
        lb_layout.setContentsMargins(12, 12, 12, 12)

        log_head = QHBoxLayout()
        self.log_title = QLabel("Live Console Output: (No server selected)")
        self.log_title.setStyleSheet("font-weight: 700; color: #a78bfa; font-size: 13px;")
        log_head.addWidget(self.log_title)
        log_head.addStretch()

        btn_explain_log = QPushButton("🤖 Explain Logs")
        btn_explain_log.setToolTip("Send recent console output to Phantom AI for diagnosis")
        btn_explain_log.clicked.connect(self._explain_logs_with_ai)
        log_head.addWidget(btn_explain_log)

        btn_clear_log = QPushButton("Clear Console")
        btn_clear_log.clicked.connect(self._clear_logs)
        log_head.addWidget(btn_clear_log)
        lb_layout.addLayout(log_head)

        self.terminal_view = QPlainTextEdit()
        self.terminal_view.setObjectName("terminalView")
        self.terminal_view.setReadOnly(True)
        lb_layout.addWidget(self.terminal_view)
        splitter.addWidget(log_box)

        splitter.setSizes([320, 360])
        main_layout.addWidget(splitter, 1)

    def refresh_profiles(self) -> None:
        """Fetch profiles and populate control table."""
        profiles = get_launch_profiles()
        self.table.setRowCount(len(profiles))

        for row_idx, p in enumerate(profiles):
            st = server_manager.get_server_status(p["id"])

            status_item = QTableWidgetItem(st["status"].upper())
            status_item.setData(Qt.ItemDataRole.UserRole, p["id"])

            if st["status"] == "running":
                status_item.setForeground(Qt.GlobalColor.green)
            elif st["status"] == "failed":
                status_item.setForeground(Qt.GlobalColor.red)
            else:
                status_item.setForeground(Qt.GlobalColor.gray)

            name_item = QTableWidgetItem(p["name"])
            proj_item = QTableWidgetItem(p.get("project_name", "-"))
            cmd_item = QTableWidgetItem(p["command"])
            port_item = QTableWidgetItem(str(p["port"]) if p["port"] > 0 else "-")

            pid_txt = f"PID {st['pid']} ({st['uptime_seconds']}s)" if st["pid"] else "-"
            pid_item = QTableWidgetItem(pid_txt)

            self.table.setItem(row_idx, 0, status_item)
            self.table.setItem(row_idx, 1, name_item)
            self.table.setItem(row_idx, 2, proj_item)
            self.table.setItem(row_idx, 3, cmd_item)
            self.table.setItem(row_idx, 4, port_item)
            self.table.setItem(row_idx, 5, pid_item)

        if self.table.rowCount() > 0 and self._selected_profile_id is None:
            self.table.selectRow(0)

    def refresh_status(self) -> None:
        """Update live status labels and uptime in table."""
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item:
                pid = item.data(Qt.ItemDataRole.UserRole)
                st = server_manager.get_server_status(pid)

                item.setText(st["status"].upper())
                if st["status"] == "running":
                    item.setForeground(Qt.GlobalColor.green)
                elif st["status"] == "failed":
                    item.setForeground(Qt.GlobalColor.red)
                else:
                    item.setForeground(Qt.GlobalColor.gray)

                pid_txt = f"PID {st['pid']} ({st['uptime_seconds']}s)" if st["pid"] else "-"
                self.table.setItem(row, 5, QTableWidgetItem(pid_txt))

    def _on_profile_selected(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            return

        item = self.table.item(row, 0)
        if not item:
            return

        prof_id = item.data(Qt.ItemDataRole.UserRole)
        self._selected_profile_id = prof_id

        st = server_manager.get_server_status(prof_id)
        self.log_title.setText(f"Live Console Output: {st['name']} [{st['status'].upper()}]")

        self.terminal_view.clear()
        for line in st["logs"][-200:]:
            self.terminal_view.appendPlainText(line)

    def _on_server_log_event(self, data: dict[str, Any]) -> None:
        if data.get("profile_id") == self._selected_profile_id:
            self.terminal_view.appendPlainText(data.get("line", ""))

    def _open_new_profile_dialog(self) -> None:
        dlg = LaunchProfileDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            data = dlg.get_data()
            try:
                add_launch_profile(**data)
                self.refresh_profiles()
            except Exception as exc:
                QMessageBox.critical(self, "Error", str(exc))

    def _start_selected_server(self) -> None:
        if self._selected_profile_id is None:
            return
        ok, msg = server_manager.start_server(self._selected_profile_id)
        if not ok:
            QMessageBox.warning(self, "Start Failed", msg)
        self.refresh_status()

    def _stop_selected_server(self) -> None:
        if self._selected_profile_id is None:
            return
        server_manager.stop_server(self._selected_profile_id)
        self.refresh_status()

    def _restart_selected_server(self) -> None:
        if self._selected_profile_id is None:
            return
        server_manager.restart_server(self._selected_profile_id)
        self.refresh_status()

    def _start_all_servers(self) -> None:
        profiles = get_launch_profiles()
        for p in profiles:
            server_manager.start_server(p["id"])
        self.refresh_status()

    def _stop_all_servers(self) -> None:
        server_manager.stop_all()
        self.refresh_status()

    def _delete_selected_profile(self) -> None:
        if self._selected_profile_id is None:
            return
        reply = QMessageBox.question(self, "Delete Profile", "Delete this launch configuration?")
        if reply == QMessageBox.StandardButton.Yes:
            server_manager.stop_server(self._selected_profile_id)
            delete_launch_profile(self._selected_profile_id)
            self._selected_profile_id = None
            self.refresh_profiles()

    def _clear_logs(self) -> None:
        self.terminal_view.clear()

    def _explain_logs_with_ai(self) -> None:
        if not self.ai_callback:
            return
        text = self.terminal_view.toPlainText().strip()
        if not text:
            QMessageBox.information(self, "No Console Output", "Start a server or select one with logs first.")
            return
        tail = "\n".join(text.splitlines()[-40:])
        prompt = f"Explain any errors or warnings in these recent server logs and suggest a fix:\n\n{tail}"
        self.ai_callback(prompt)

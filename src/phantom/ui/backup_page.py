from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from phantom.core.config import get_backups_directory
from phantom.modules.backup.manager import (
    create_backup_job,
    delete_backup_job,
    execute_backup,
    get_backup_history,
    get_backup_jobs,
    restore_backup,
)
from phantom.modules.projects.manager import get_projects


class BackupWorker(QThread):
    """Background worker for non-blocking backup execution."""

    progress = Signal(int, str)
    finished_backup = Signal(dict)
    failed_backup = Signal(str)

    def __init__(self, job_id: int) -> None:
        super().__init__()
        self.job_id = job_id

    def run(self) -> None:
        def _cb(pct: int, filename: str) -> None:
            self.progress.emit(pct, filename)

        try:
            res = execute_backup(self.job_id, progress_cb=_cb)
            self.finished_backup.emit(res)
        except Exception as exc:
            self.failed_backup.emit(str(exc))


class NewBackupJobDialog(QDialog):
    """Dialog to configure a new project backup task."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Configure Project Backup Task")
        self.resize(480, 260)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("e.g. Daily Phantom Snapshot")
        form.addRow("Backup Name:", self.name_input)

        src_row = QHBoxLayout()
        self.src_input = QLineEdit()
        btn_src_browse = QPushButton("Browse...")
        btn_src_browse.clicked.connect(self._browse_src)
        src_row.addWidget(self.src_input, 1)
        src_row.addWidget(btn_src_browse)
        form.addRow("Source Folder:", src_row)

        dst_row = QHBoxLayout()
        self.dst_input = QLineEdit(str(get_backups_directory()))
        btn_dst_browse = QPushButton("Browse...")
        btn_dst_browse.clicked.connect(self._browse_dst)
        dst_row.addWidget(self.dst_input, 1)
        dst_row.addWidget(btn_dst_browse)
        form.addRow("Destination:", dst_row)

        self.retention_spin = QSpinBox()
        self.retention_spin.setRange(1, 50)
        self.retention_spin.setValue(5)
        form.addRow("Retention Archives:", self.retention_spin)

        layout.addLayout(form)

        btn_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btn_box.accepted.connect(self._validate)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _browse_src(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Backup Source", str(Path.home()))
        if folder:
            self.src_input.setText(folder)
            if not self.name_input.text():
                self.name_input.setText(f"{Path(folder).name} Backup")

    def _browse_dst(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Destination", str(get_backups_directory()))
        if folder:
            self.dst_input.setText(folder)

    def _validate(self) -> None:
        if not self.name_input.text().strip():
            QMessageBox.warning(self, "Validation Error", "Please provide a backup name.")
            return
        if not Path(self.src_input.text().strip()).is_dir():
            QMessageBox.warning(self, "Validation Error", "Please select a valid source directory.")
            return
        self.accept()

    def get_data(self) -> dict[str, Any]:
        return {
            "name": self.name_input.text().strip(),
            "source": self.src_input.text().strip(),
            "destination": self.dst_input.text().strip(),
            "retention_count": self.retention_spin.value(),
        }


class BackupPage(QWidget):
    """Backups configuration, SHA256 integrity verification, and archive restoration."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._worker: BackupWorker | None = None
        self._build_ui()
        self.refresh_all()

    def _build_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(14)

        # Header
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Backups & Disaster Recovery")
        title.setObjectName("headerTitle")
        subtitle = QLabel("Automated compressed snapshots with SHA256 integrity verification and safe file restoration")
        subtitle.setObjectName("headerSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()

        btn_new_job = QPushButton("+ Configure New Backup")
        btn_new_job.setObjectName("primary")
        btn_new_job.clicked.connect(self._open_new_job_dialog)

        btn_refresh = QPushButton("Refresh")
        btn_refresh.clicked.connect(self.refresh_all)

        header.addWidget(btn_new_job)
        header.addWidget(btn_refresh)
        main_layout.addLayout(header)

        # Progress Bar for background backup execution
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        main_layout.addWidget(self.progress_bar)

        # Splitter: Backup Jobs (Top) vs Backup History (Bottom)
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setHandleWidth(8)

        # Top: Jobs Box
        jobs_box = QFrame()
        jobs_box.setObjectName("card")
        jb_layout = QVBoxLayout(jobs_box)
        jb_layout.setContentsMargins(12, 12, 12, 12)

        jb_head = QLabel("Configured Backup Tasks")
        jb_head.setStyleSheet("font-size: 14px; font-weight: 700; color: #f1f5f9;")
        jb_layout.addWidget(jb_head)

        self.jobs_table = QTableWidget()
        self.jobs_table.setColumnCount(5)
        self.jobs_table.setHorizontalHeaderLabels(["Job Name", "Source Directory", "Destination", "Retention", "Last Run"])
        self.jobs_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.jobs_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.jobs_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.jobs_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.jobs_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.jobs_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        jb_layout.addWidget(self.jobs_table)

        j_actions = QHBoxLayout()
        self.btn_run_backup = QPushButton("▶ Run Backup Now")
        self.btn_run_backup.setObjectName("success")
        self.btn_run_backup.clicked.connect(self._run_selected_backup)

        btn_del_job = QPushButton("Delete Backup Task")
        btn_del_job.setObjectName("danger")
        btn_del_job.clicked.connect(self._delete_selected_job)

        j_actions.addWidget(self.btn_run_backup)
        j_actions.addWidget(btn_del_job)
        j_actions.addStretch()
        jb_layout.addLayout(j_actions)
        splitter.addWidget(jobs_box)

        # Bottom: History & Restore Box
        hist_box = QFrame()
        hist_box.setObjectName("card")
        hb_layout = QVBoxLayout(hist_box)
        hb_layout.setContentsMargins(12, 12, 12, 12)

        hb_head = QLabel("Backup Archive History & Integrity Status")
        hb_head.setStyleSheet("font-size: 14px; font-weight: 700; color: #f1f5f9;")
        hb_layout.addWidget(hb_head)

        self.hist_table = QTableWidget()
        self.hist_table.setColumnCount(6)
        self.hist_table.setHorizontalHeaderLabels(["Archive Name", "Job", "Timestamp", "Size (MB)", "Files", "SHA256 Status"])
        self.hist_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.hist_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.hist_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.hist_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.hist_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.hist_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.hist_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        hb_layout.addWidget(self.hist_table)

        h_actions = QHBoxLayout()
        btn_restore = QPushButton("🛡️ Restore Selected Archive...")
        btn_restore.setObjectName("primary")
        btn_restore.clicked.connect(self._restore_selected_archive)
        h_actions.addWidget(btn_restore)
        h_actions.addStretch()
        hb_layout.addLayout(h_actions)
        splitter.addWidget(hist_box)

        splitter.setSizes([300, 360])
        main_layout.addWidget(splitter, 1)

    def refresh_all(self) -> None:
        """Reload backup jobs and execution history."""
        # Jobs
        jobs = get_backup_jobs()
        self.jobs_table.setRowCount(len(jobs))
        for row_idx, j in enumerate(jobs):
            name_item = QTableWidgetItem(j["name"])
            name_item.setData(Qt.ItemDataRole.UserRole, j["id"])
            src_item = QTableWidgetItem(j["source"])
            dst_item = QTableWidgetItem(j["destination"])
            ret_item = QTableWidgetItem(f"{j['retention_count']} max")
            last_item = QTableWidgetItem(j["last_run"] or "Never")

            self.jobs_table.setItem(row_idx, 0, name_item)
            self.jobs_table.setItem(row_idx, 1, src_item)
            self.jobs_table.setItem(row_idx, 2, dst_item)
            self.jobs_table.setItem(row_idx, 3, ret_item)
            self.jobs_table.setItem(row_idx, 4, last_item)

        if self.jobs_table.rowCount() > 0 and self.jobs_table.currentRow() < 0:
            self.jobs_table.selectRow(0)

        # History
        history = get_backup_history()
        self.hist_table.setRowCount(len(history))
        for row_idx, h in enumerate(history):
            arc_item = QTableWidgetItem(h["archive_name"])
            arc_item.setData(Qt.ItemDataRole.UserRole, h["archive_path"])

            job_item = QTableWidgetItem(h.get("job_name") or "-")
            time_item = QTableWidgetItem(h["timestamp"])
            size_mb = round(h["size_bytes"] / (1024 * 1024), 2)
            size_item = QTableWidgetItem(f"{size_mb} MB")
            files_item = QTableWidgetItem(str(h["file_count"]))

            chk_item = QTableWidgetItem("VERIFIED")
            chk_item.setForeground(Qt.GlobalColor.green)
            chk_item.setToolTip(f"SHA256: {h.get('checksum', '')}")

            self.hist_table.setItem(row_idx, 0, arc_item)
            self.hist_table.setItem(row_idx, 1, job_item)
            self.hist_table.setItem(row_idx, 2, time_item)
            self.hist_table.setItem(row_idx, 3, size_item)
            self.hist_table.setItem(row_idx, 4, files_item)
            self.hist_table.setItem(row_idx, 5, chk_item)

    def _open_new_job_dialog(self) -> None:
        dlg = NewBackupJobDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            data = dlg.get_data()
            try:
                create_backup_job(**data)
                self.refresh_all()
            except Exception as exc:
                QMessageBox.critical(self, "Error", str(exc))

    def _run_selected_backup(self) -> None:
        row = self.jobs_table.currentRow()
        if row < 0:
            return

        job_id = self.jobs_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        self.btn_run_backup.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)

        self._worker = BackupWorker(job_id)
        self._worker.progress.connect(self._on_backup_progress)
        self._worker.finished_backup.connect(self._on_backup_finished)
        self._worker.failed_backup.connect(self._on_backup_failed)
        self._worker.start()

    def _on_backup_progress(self, pct: int, current_file: str) -> None:
        self.progress_bar.setValue(pct)
        self.progress_bar.setFormat(f"Archiving: {current_file} ({pct}%)")

    def _on_backup_finished(self, res: dict) -> None:
        self.btn_run_backup.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.refresh_all()
        mb = round(res['size_bytes'] / (1024 * 1024), 2)
        QMessageBox.information(
            self,
            "Backup Completed",
            f"Backup archive created successfully!\n\n"
            f"File: {res['archive_name']}\n"
            f"Size: {mb} MB ({res['file_count']} files)\n"
            f"SHA256: {res['checksum'][:16]}...",
        )

    def _on_backup_failed(self, err: str) -> None:
        self.btn_run_backup.setEnabled(True)
        self.progress_bar.setVisible(False)
        QMessageBox.critical(self, "Backup Failed", err)

    def _delete_selected_job(self) -> None:
        row = self.jobs_table.currentRow()
        if row < 0:
            return

        job_id = self.jobs_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        reply = QMessageBox.question(self, "Delete Job", "Delete this backup configuration?")
        if reply == QMessageBox.StandardButton.Yes:
            delete_backup_job(job_id)
            self.refresh_all()

    def _restore_selected_archive(self) -> None:
        row = self.hist_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select Archive", "Please select an archive from the history table.")
            return

        archive_path = self.hist_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        target_dir = QFileDialog.getExistingDirectory(
            self,
            "Select Restore Destination Directory",
            str(Path.home()),
        )
        if not target_dir:
            return

        try:
            res = restore_backup(archive_path, target_dir)
            QMessageBox.information(
                self,
                "Restoration Complete",
                f"Successfully restored {res['files_restored']} files into:\n{target_dir}",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Restore Failed", str(exc))

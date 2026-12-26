import os
from typing import Any

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from phantom.modules.system.monitor import system_monitor
from phantom.modules.system.processes import free_port, get_listening_ports, get_top_processes, kill_process


class SystemPage(QWidget):
    """System resource monitoring, process manager, and dev port inspector."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

        self._timer = QTimer(self)
        self._timer.timeout.connect(lambda: self.refresh_all(force_fresh=False))
        self._timer.start(2000)
        self.refresh_all(force_fresh=False)

    def _build_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(14)

        # Header
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("System Monitor & Port Inspector")
        title.setObjectName("headerTitle")
        subtitle = QLabel("Live resource utilization, active listening ports, and development processes")
        subtitle.setObjectName("headerSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()

        header.addWidget(QLabel("Refresh Rate:"))
        self.interval_combo = QComboBox()
        self.interval_combo.addItems(["1 sec", "2 sec", "5 sec", "Paused"])
        self.interval_combo.setCurrentIndex(1)
        self.interval_combo.currentIndexChanged.connect(self._on_interval_changed)
        header.addWidget(self.interval_combo)

        btn_refresh = QPushButton("Refresh Now")
        btn_refresh.clicked.connect(lambda: self.refresh_all(force_fresh=True))
        header.addWidget(btn_refresh)
        main_layout.addLayout(header)

        # Top Hardware Telemetry Cards Row
        cards_row = QHBoxLayout()
        cards_row.setSpacing(12)

        # CPU Card
        self.card_cpu = QFrame()
        self.card_cpu.setObjectName("card")
        c_layout = QVBoxLayout(self.card_cpu)
        self.lbl_cpu_title = QLabel("CPU LOAD")
        self.lbl_cpu_title.setStyleSheet("color: #f59e0b; font-weight: bold; font-size: 11px;")
        self.lbl_cpu_val = QLabel("0%")
        self.lbl_cpu_val.setStyleSheet("font-size: 24px; font-weight: 800; color: #f8fafc;")
        self.bar_cpu = QProgressBar()
        self.bar_cpu.setRange(0, 100)
        self.bar_cpu.setTextVisible(False)
        c_layout.addWidget(self.lbl_cpu_title)
        c_layout.addWidget(self.lbl_cpu_val)
        c_layout.addWidget(self.bar_cpu)
        cards_row.addWidget(self.card_cpu)

        # RAM Card
        self.card_ram = QFrame()
        self.card_ram.setObjectName("card")
        r_layout = QVBoxLayout(self.card_ram)
        self.lbl_ram_title = QLabel("MEMORY (RAM)")
        self.lbl_ram_title.setStyleSheet("color: #38bdf8; font-weight: bold; font-size: 11px;")
        self.lbl_ram_val = QLabel("0%")
        self.lbl_ram_val.setStyleSheet("font-size: 24px; font-weight: 800; color: #f8fafc;")
        self.bar_ram = QProgressBar()
        self.bar_ram.setRange(0, 100)
        self.bar_ram.setTextVisible(False)
        r_layout.addWidget(self.lbl_ram_title)
        r_layout.addWidget(self.lbl_ram_val)
        r_layout.addWidget(self.bar_ram)
        cards_row.addWidget(self.card_ram)

        # Network Card
        self.card_net = QFrame()
        self.card_net.setObjectName("card")
        n_layout = QVBoxLayout(self.card_net)
        lbl_net_title = QLabel("NETWORK I/O")
        lbl_net_title.setStyleSheet("color: #34d399; font-weight: bold; font-size: 11px;")
        self.lbl_net_val = QLabel("⭡ 0 KB/s | ⭣ 0 KB/s")
        self.lbl_net_val.setStyleSheet("font-size: 14px; font-weight: 700; color: #f8fafc; margin-top: 6px;")
        self.lbl_uptime = QLabel("Uptime: calculating...")
        self.lbl_uptime.setStyleSheet("color: #64748b; font-size: 11px;")
        n_layout.addWidget(lbl_net_title)
        n_layout.addWidget(self.lbl_net_val)
        n_layout.addWidget(self.lbl_uptime)
        cards_row.addWidget(self.card_net)

        main_layout.addLayout(cards_row)

        # Splitter: Left (Dev Port Inspector), Right (Process Viewer)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(8)

        # Left: Dev Ports
        ports_box = QFrame()
        ports_box.setObjectName("card")
        pb_layout = QVBoxLayout(ports_box)
        pb_layout.setContentsMargins(12, 12, 12, 12)

        pb_head = QHBoxLayout()
        pb_title = QLabel("Dev Ports & Listening Services")
        pb_title.setStyleSheet("font-size: 14px; font-weight: 700; color: #f1f5f9;")
        pb_head.addWidget(pb_title)
        pb_head.addStretch()

        btn_open_browser = QPushButton("Open URL")
        btn_open_browser.setObjectName("primary")
        btn_open_browser.clicked.connect(self._open_selected_port_url)

        btn_free_port = QPushButton("⚡ Free Port")
        btn_free_port.setObjectName("danger")
        btn_free_port.setToolTip("Terminate background process occupying this port")
        btn_free_port.clicked.connect(self._free_selected_port)

        pb_head.addWidget(btn_open_browser)
        pb_head.addWidget(btn_free_port)
        pb_layout.addLayout(pb_head)

        self.ports_table = QTableWidget()
        self.ports_table.setColumnCount(5)
        self.ports_table.setHorizontalHeaderLabels(["Port", "Service Type", "Process", "PID", "Local URL"])
        self.ports_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.ports_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.ports_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.ports_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.ports_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.ports_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.ports_table.doubleClicked.connect(self._open_selected_port_url)
        pb_layout.addWidget(self.ports_table)
        splitter.addWidget(ports_box)

        # Right: Processes Viewer
        procs_box = QFrame()
        procs_box.setObjectName("card")
        pr_layout = QVBoxLayout(procs_box)
        pr_layout.setContentsMargins(12, 12, 12, 12)

        pr_head = QHBoxLayout()
        pr_title = QLabel("Process Manager")
        pr_title.setStyleSheet("font-size: 14px; font-weight: 700; color: #f1f5f9;")
        pr_head.addWidget(pr_title)
        pr_head.addStretch()

        self.proc_search = QLineEdit()
        self.proc_search.setPlaceholderText("Filter processes...")
        self.proc_search.setMaximumWidth(150)
        self.proc_search.textChanged.connect(self._filter_processes)
        pr_head.addWidget(self.proc_search)

        btn_kill = QPushButton("Kill Process")
        btn_kill.setObjectName("danger")
        btn_kill.clicked.connect(self._kill_selected_process)
        pr_head.addWidget(btn_kill)
        pr_layout.addLayout(pr_head)

        self.procs_table = QTableWidget()
        self.procs_table.setColumnCount(4)
        self.procs_table.setHorizontalHeaderLabels(["PID", "Process Name", "CPU %", "RAM (MB)"])
        self.procs_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.procs_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.procs_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.procs_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.procs_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        pr_layout.addWidget(self.procs_table)
        splitter.addWidget(procs_box)

        splitter.setSizes([550, 450])
        main_layout.addWidget(splitter, 1)

    def _on_interval_changed(self, index: int) -> None:
        intervals = [1000, 2500, 5000, 0]
        ms = intervals[index]
        if ms == 0:
            self._timer.stop()
        else:
            self._timer.setInterval(ms)
            if not self._timer.isActive():
                self._timer.start()

    def refresh_all(self, force_fresh: bool = False) -> None:
        """Query system monitor, open ports, and active processes with zero GUI lag."""
        stats = system_monitor.get_snapshot(force_fresh=force_fresh)

        # Telemetry Cards
        self.lbl_cpu_val.setText(f"{stats['cpu_percent']}%")
        self.bar_cpu.setValue(int(stats['cpu_percent']))

        self.lbl_ram_val.setText(f"{stats['ram_percent']}% ({stats['ram_used_gb']} GB / {stats['ram_total_gb']} GB)")
        self.bar_ram.setValue(int(stats['ram_percent']))

        self.lbl_net_val.setText(f"⭡ {stats['net_sent_kb_s']} KB/s | ⭣ {stats['net_recv_kb_s']} KB/s")
        uptime_h = stats['uptime_seconds'] // 3600
        uptime_m = (stats['uptime_seconds'] % 3600) // 60
        self.lbl_uptime.setText(f"System Uptime: {uptime_h}h {uptime_m}m")

        # Dev Ports (cached from background worker)
        ports = get_listening_ports(use_cache=not force_fresh)
        self.ports_table.setRowCount(len(ports))
        for row_idx, pt in enumerate(ports):
            p_item = QTableWidgetItem(str(pt["port"]))
            p_item.setData(Qt.ItemDataRole.UserRole, pt["url"])
            p_item.setData(Qt.ItemDataRole.UserRole + 1, pt["port"])

            desc_item = QTableWidgetItem(pt["description"])
            proc_item = QTableWidgetItem(pt["process_name"])
            pid_item = QTableWidgetItem(str(pt["pid"]) if pt["pid"] else "-")
            url_item = QTableWidgetItem(pt["url"])

            if pt["is_dev"]:
                p_item.setForeground(Qt.GlobalColor.cyan)
                desc_item.setForeground(Qt.GlobalColor.green)

            self.ports_table.setItem(row_idx, 0, p_item)
            self.ports_table.setItem(row_idx, 1, desc_item)
            self.ports_table.setItem(row_idx, 2, proc_item)
            self.ports_table.setItem(row_idx, 3, pid_item)
            self.ports_table.setItem(row_idx, 4, url_item)

        # Top Processes (cached from background worker)
        self._raw_processes = get_top_processes(limit=40, use_cache=not force_fresh)
        self._filter_processes(self.proc_search.text())

    def _filter_processes(self, filter_text: str = "") -> None:
        q = filter_text.strip().lower()
        filtered = [
            p for p in getattr(self, "_raw_processes", [])
            if not q or q in p["name"].lower() or q in str(p["pid"])
        ]

        self.procs_table.setRowCount(len(filtered))
        for row_idx, pr in enumerate(filtered):
            pid_item = QTableWidgetItem(str(pr["pid"]))
            pid_item.setData(Qt.ItemDataRole.UserRole, pr["pid"])
            name_item = QTableWidgetItem(pr["name"])
            cpu_item = QTableWidgetItem(f"{pr['cpu_percent']}%")
            ram_item = QTableWidgetItem(f"{pr['memory_mb']} MB")

            if pr.get("is_self"):
                name_item.setForeground(Qt.GlobalColor.magenta)

            self.procs_table.setItem(row_idx, 0, pid_item)
            self.procs_table.setItem(row_idx, 1, name_item)
            self.procs_table.setItem(row_idx, 2, cpu_item)
            self.procs_table.setItem(row_idx, 3, ram_item)

    def _open_selected_port_url(self) -> None:
        row = self.ports_table.currentRow()
        if row >= 0:
            item = self.ports_table.item(row, 0)
            url = item.data(Qt.ItemDataRole.UserRole) if item else None
            if url:
                QDesktopServices.openUrl(QUrl(url))

    def _free_selected_port(self) -> None:
        row = self.ports_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select Port", "Please select a port from the table to free.")
            return

        port_item = self.ports_table.item(row, 0)
        port = port_item.data(Qt.ItemDataRole.UserRole + 1)
        proc_name = self.ports_table.item(row, 2).text()

        reply = QMessageBox.question(
            self,
            "Confirm Free Port",
            f"Terminate '{proc_name}' to free up Port {port}?\n\nThis will immediately release the port for development.",
        )
        if reply == QMessageBox.StandardButton.Yes:
            ok, msg = free_port(port)
            if ok:
                QMessageBox.information(self, "Port Released", msg)
                self.refresh_all(force_fresh=True)
            else:
                QMessageBox.warning(self, "Could Not Free Port", msg)

    def _kill_selected_process(self) -> None:
        row = self.procs_table.currentRow()
        if row < 0:
            return

        pid = self.procs_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        proc_name = self.procs_table.item(row, 1).text()

        reply = QMessageBox.question(
            self,
            "Confirm Kill Process",
            f"Are you sure you want to terminate '{proc_name}' (PID: {pid})?",
        )
        if reply == QMessageBox.StandardButton.Yes:
            try:
                kill_process(pid)
                self.refresh_all(force_fresh=True)
            except Exception as exc:
                QMessageBox.critical(self, "Termination Error", str(exc))

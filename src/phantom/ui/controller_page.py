from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from phantom.modules.controller.manager import controller_manager


class ControllerPage(QWidget):
    """Phantom Controller wireless server management page inside Phantom Cockpit."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh_status)
        self._timer.start(2000)
        self.refresh_status()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        # Header card
        header_card = QFrame()
        header_card.setObjectName("card")
        hc_layout = QHBoxLayout(header_card)
        hc_layout.setContentsMargins(16, 14, 16, 14)

        title_col = QVBoxLayout()
        title_lbl = QLabel("🎮 Wireless Phone Controller")
        title_lbl.setStyleSheet("font-size: 16px; font-weight: 700; color: #f1f5f9;")
        sub_lbl = QLabel("Connect your Android Phantom Controller app over local Wi-Fi (TCP 47500 / UDP 47501).")
        sub_lbl.setStyleSheet("font-size: 12px; color: #94a3b8;")
        title_col.addWidget(title_lbl)
        title_col.addWidget(sub_lbl)
        hc_layout.addLayout(title_col, 1)

        self.status_pill = QLabel("Stopped")
        self.status_pill.setObjectName("pill")
        hc_layout.addWidget(self.status_pill)
        hc_layout.addSpacing(8)

        self.btn_toggle = QPushButton("Start Server")
        self.btn_toggle.clicked.connect(self._toggle_server)
        hc_layout.addWidget(self.btn_toggle)

        self.btn_release = QPushButton("Release All Inputs")
        self.btn_release.clicked.connect(controller_manager.release_all)
        hc_layout.addWidget(self.btn_release)

        layout.addWidget(header_card)

        # Connection details + pairing code card
        info_row = QHBoxLayout()
        info_row.setSpacing(14)

        code_card = QFrame()
        code_card.setObjectName("card")
        cc_layout = QVBoxLayout(code_card)
        cc_layout.setContentsMargins(16, 14, 16, 14)

        cc_title = QLabel("PAIRING CODE")
        cc_title.setStyleSheet("font-size: 11px; font-weight: 700; color: #94a3b8;")
        self.code_lbl = QLabel("------")
        self.code_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.code_lbl.setStyleSheet(
            "font-size: 32px; font-weight: 800; letter-spacing: 6px; "
            "color: #38bdf8; padding: 8px 0;"
        )
        btn_rotate = QPushButton("↻ Rotate Pairing Code")
        btn_rotate.clicked.connect(self._rotate_code)

        cc_layout.addWidget(cc_title)
        cc_layout.addWidget(self.code_lbl)
        cc_layout.addWidget(btn_rotate)
        info_row.addWidget(code_card, 1)

        net_card = QFrame()
        net_card.setObjectName("card")
        nc_layout = QVBoxLayout(net_card)
        nc_layout.setContentsMargins(16, 14, 16, 14)
        nc_layout.setSpacing(6)

        nc_title = QLabel("CONNECTION DETAILS")
        nc_title.setStyleSheet("font-size: 11px; font-weight: 700; color: #94a3b8;")
        self.pc_name_lbl = QLabel("PC: -")
        self.ips_lbl = QLabel("IP(s): -")
        self.ports_lbl = QLabel("Ports: TCP 47500 | UDP 47501 | Discovery 47502")
        self.sessions_lbl = QLabel("Active Sessions: 0")
        self.error_lbl = QLabel("")
        self.error_lbl.setStyleSheet("color: #ef4444; font-size: 12px;")

        for w in (nc_title, self.pc_name_lbl, self.ips_lbl, self.ports_lbl, self.sessions_lbl, self.error_lbl):
            nc_layout.addWidget(w)
        nc_layout.addStretch()
        info_row.addWidget(net_card, 2)

        layout.addLayout(info_row)

        # Trusted devices card
        dev_card = QFrame()
        dev_card.setObjectName("card")
        dc_layout = QVBoxLayout(dev_card)
        dc_layout.setContentsMargins(16, 14, 16, 14)

        dev_hdr = QHBoxLayout()
        dev_title = QLabel("TRUSTED PAIRED DEVICES")
        dev_title.setStyleSheet("font-size: 11px; font-weight: 700; color: #94a3b8;")
        dev_hdr.addWidget(dev_title)
        dev_hdr.addStretch()
        btn_revoke = QPushButton("Revoke Selected")
        btn_revoke.clicked.connect(self._revoke_selected)
        dev_hdr.addWidget(btn_revoke)
        dc_layout.addLayout(dev_hdr)

        self.devices_list = QListWidget()
        dc_layout.addWidget(self.devices_list, 1)

        layout.addWidget(dev_card, 1)

    def _toggle_server(self) -> None:
        if controller_manager.is_running:
            controller_manager.stop()
        else:
            controller_manager.start()
        self.refresh_status()

    def _rotate_code(self) -> None:
        controller_manager.rotate_pairing_code()
        self.refresh_status()

    def _revoke_selected(self) -> None:
        item = self.devices_list.currentItem()
        if item is None:
            return
        device_id = item.data(Qt.ItemDataRole.UserRole)
        if device_id:
            controller_manager.revoke_device(str(device_id))
            self.refresh_status()

    def refresh_status(self) -> None:
        status = controller_manager.get_status()
        running = bool(status["running"])
        self.status_pill.setText("● Running" if running else "○ Stopped")
        self.status_pill.setObjectName("pillSuccess" if running else "pill")
        self.status_pill.style().unpolish(self.status_pill)
        self.status_pill.style().polish(self.status_pill)

        self.btn_toggle.setText("Stop Server" if running else "Start Server")
        self.btn_release.setEnabled(running)
        self.code_lbl.setText(str(status["pairing_code"]))
        self.pc_name_lbl.setText(f"PC Name: {status['pc_name']}")
        self.ips_lbl.setText(f"Local IP(s): {', '.join(status['local_ips'])}")
        self.ports_lbl.setText(
            f"Ports: TCP {status['tcp_port']} | UDP {status['udp_port']} | Discovery {status['discovery_port']}"
        )
        self.sessions_lbl.setText(f"Active Sessions: {status['active_sessions']}")
        self.error_lbl.setText(str(status["error"] or ""))

        self.devices_list.clear()
        for dev in status["trusted_devices"]:
            item = QListWidgetItem(f"{dev.device_name}  ({dev.device_id})")
            item.setData(Qt.ItemDataRole.UserRole, dev.device_id)
            self.devices_list.addItem(item)

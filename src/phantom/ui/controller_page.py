from PySide6.QtCore import QBuffer, QIODevice, QTimer, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from phantom.modules.controller.manager import controller_manager
from phantom.modules.controller.screen_server import (
    ScreenPeekServer,
    has_active_viewer,
    update_latest_frame,
)


class ControllerPage(QWidget):
    """Phantom Controller wireless server management page inside Phantom Cockpit."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._screen_server = ScreenPeekServer(port=47507)
        self._screen_server.start()
        self._frame_timer = QTimer(self)
        self._frame_timer.timeout.connect(self._capture_screen_frame)
        self._frame_timer.start(80)

        self._build_ui()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh_status)
        self._timer.start(2000)
        self.refresh_status()

    def _capture_screen_frame(self) -> None:
        if not has_active_viewer():
            return
        try:
            screen = QApplication.primaryScreen()
            if screen is None:
                return
            pixmap = screen.grabWindow(0)
            if pixmap.width() > 960:
                pixmap = pixmap.scaledToWidth(960, Qt.TransformationMode.FastTransformation)
            buf = QBuffer()
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            pixmap.save(buf, "JPEG", 42)
            update_latest_frame(bytes(buf.data()))
        except Exception:
            pass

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

        btn_copy_uri = QPushButton("Copy Quick-Pair Link")
        btn_copy_uri.clicked.connect(self._copy_pair_uri)

        self.qr_lbl = QLabel("")
        self.qr_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_lbl.setStyleSheet("color: #94a3b8; font-size: 11px;")

        cc_layout.addWidget(cc_title)
        cc_layout.addWidget(self.code_lbl)
        cc_layout.addWidget(self.qr_lbl)
        cc_layout.addWidget(btn_rotate)
        cc_layout.addWidget(btn_copy_uri)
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
        self.engine_lbl = QLabel("Rust File Engine v2: Stopped")
        self.engine_lbl.setStyleSheet("color: #38bdf8; font-size: 12px;")
        self.sessions_lbl = QLabel("Active Sessions: 0")
        self.error_lbl = QLabel("")
        self.error_lbl.setStyleSheet("color: #ef4444; font-size: 12px;")

        for w in (
            nc_title,
            self.pc_name_lbl,
            self.ips_lbl,
            self.ports_lbl,
            self.engine_lbl,
            self.sessions_lbl,
            self.error_lbl,
        ):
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
        btn_phone_screen = QPushButton("📺 View Phone Screen")
        btn_phone_screen.clicked.connect(self._open_phone_screen)
        dev_hdr.addWidget(btn_phone_screen)
        btn_phone_files = QPushButton("📱 Browse Phone Files")
        btn_phone_files.clicked.connect(self._open_phone_files)
        dev_hdr.addWidget(btn_phone_files)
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

    def _update_qr_preview(self, status: dict) -> None:
        ip = status["local_ips"][0] if status["local_ips"] else "127.0.0.1"
        uri = (
            f"phantom://pair?ip={ip}&tcp={status['tcp_port']}"
            f"&udp={status['udp_port']}&code={status['pairing_code']}"
        )
        try:
            import io
            import qrcode  # optional: pip install qrcode pillow
            img = qrcode.make(uri).resize((132, 132))
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            qimg = QImage.fromData(buf.getvalue(), "PNG")
            self.qr_lbl.setPixmap(QPixmap.fromImage(qimg))
        except Exception:
            self.qr_lbl.setPixmap(QPixmap())
            self.qr_lbl.setText("Install 'qrcode pillow' for QR image")

    def _copy_pair_uri(self) -> None:
        status = controller_manager.get_status()
        ip = status["local_ips"][0] if status["local_ips"] else "127.0.0.1"
        uri = (
            f"phantom://pair?ip={ip}&tcp={status['tcp_port']}"
            f"&udp={status['udp_port']}&code={status['pairing_code']}"
        )
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(uri)

    def _default_phone_ip(self) -> str:
        clients = controller_manager.get_status().get("connected_clients") or []
        for c in clients:
            ip = str(c.get("client_ip", ""))
            if ip and not ip.startswith("bt:"):
                return ip
        return ""

    def _open_phone_screen(self) -> None:
        import urllib.request

        ip, ok = QInputDialog.getText(
            self,
            "View Phone Screen",
            "Enter your phone's Wi-Fi IP address (tap 'Share Phone Screen to PC' on phone first):",
            text=self._default_phone_ip(),
        )
        if not ok or not ip.strip():
            return
        phone_ip = ip.strip()

        dlg = QDialog(self)
        dlg.setWindowTitle(f"Phone Screen Mirror — {phone_ip}")
        dlg.resize(420, 760)
        layout = QVBoxLayout(dlg)

        status_lbl = QLabel("Connecting to phone screen stream (port 47508)...")
        status_lbl.setStyleSheet("color: #94a3b8; font-size: 12px;")
        img_lbl = QLabel("Waiting for frames...")
        img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        img_lbl.setStyleSheet("background: #0b0e14; border-radius: 10px;")
        layout.addWidget(status_lbl)
        layout.addWidget(img_lbl, 1)

        timer = QTimer(dlg)

        def fetch() -> None:
            try:
                with urllib.request.urlopen(f"http://{phone_ip}:47508/frame.jpg", timeout=1.2) as resp:
                    data = resp.read()
                qimg = QImage.fromData(data, "JPEG")
                if not qimg.isNull():
                    pix = QPixmap.fromImage(qimg).scaled(
                        img_lbl.size(),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.FastTransformation,
                    )
                    img_lbl.setPixmap(pix)
                    status_lbl.setText(f"Live — {phone_ip}:47508")
            except Exception as exc:
                status_lbl.setText(f"Waiting for phone stream ({exc})")

        timer.timeout.connect(fetch)
        timer.start(80)
        fetch()
        dlg.exec()
        timer.stop()

    def _open_phone_files(self) -> None:
        import json
        import socket

        ip, ok = QInputDialog.getText(
            self,
            "Browse Phone Files",
            "Enter your phone's Wi-Fi IP address (port 47506):",
            text=self._default_phone_ip(),
        )
        if not ok or not ip.strip():
            return
        phone_ip = ip.strip()

        dlg = QDialog(self)
        dlg.setWindowTitle(f"Phone Downloads — {phone_ip}")
        dlg.resize(520, 420)
        layout = QVBoxLayout(dlg)

        path_state = {"rel": ""}
        path_lbl = QLabel("/Download")
        lst = QListWidget()
        btn_row = QHBoxLayout()
        btn_up = QPushButton("⬆ Up")
        btn_dl = QPushButton("Download Selected")
        btn_row.addWidget(btn_up)
        btn_row.addStretch()
        btn_row.addWidget(btn_dl)
        layout.addWidget(path_lbl)
        layout.addWidget(lst, 1)
        layout.addLayout(btn_row)

        def refresh() -> None:
            path_lbl.setText(f"/Download/{path_state['rel']}")
            lst.clear()
            try:
                with socket.create_connection((phone_ip, 47506), timeout=4) as s:
                    s.sendall(f"LIST|{path_state['rel']}\n".encode("utf-8"))
                    buf = b""
                    while b"\n" not in buf:
                        chunk = s.recv(4096)
                        if not chunk:
                            break
                        buf += chunk
                line = buf.split(b"\n", 1)[0].decode("utf-8")
                if not line.startswith("OK|"):
                    QMessageBox.warning(dlg, "Error", line)
                    return
                for entry in json.loads(line[3:]):
                    prefix = "📁 " if entry["is_dir"] else "📄 "
                    item = QListWidgetItem(f"{prefix}{entry['name']}")
                    item.setData(Qt.ItemDataRole.UserRole, entry)
                    lst.addItem(item)
            except Exception as exc:
                QMessageBox.warning(dlg, "Connection Failed", str(exc))

        def on_double_click(item: QListWidgetItem) -> None:
            entry = item.data(Qt.ItemDataRole.UserRole)
            if entry and entry["is_dir"]:
                path_state["rel"] = entry["path"]
                refresh()

        def on_up() -> None:
            parts = [p for p in path_state["rel"].split("/") if p]
            if parts:
                parts.pop()
                path_state["rel"] = "/".join(parts)
                refresh()

        def on_download() -> None:
            item = lst.currentItem()
            if item is None:
                return
            entry = item.data(Qt.ItemDataRole.UserRole)
            if not entry or entry["is_dir"]:
                return
            dest, _ = QFileDialog.getSaveFileName(dlg, "Save File", entry["name"])
            if not dest:
                return
            try:
                with socket.create_connection((phone_ip, 47506), timeout=6) as s:
                    s.sendall(f"GET|{entry['path']}\n".encode("utf-8"))
                    hdr = b""
                    while b"\n" not in hdr:
                        chunk = s.recv(1024)
                        if not chunk:
                            break
                        hdr += chunk
                    line, rest = hdr.split(b"\n", 1)
                    if not line.startswith(b"OK|"):
                        QMessageBox.warning(dlg, "Error", line.decode("utf-8"))
                        return
                    expected = int(line.decode("utf-8").split("|")[1])
                    received = len(rest)
                    with open(dest, "wb") as f:
                        f.write(rest)
                        while received < expected:
                            chunk = s.recv(65536)
                            if not chunk:
                                break
                            f.write(chunk)
                            received += len(chunk)
                QMessageBox.information(dlg, "Downloaded", f"Saved {entry['name']} ({received} bytes).")
            except Exception as exc:
                QMessageBox.warning(dlg, "Download Failed", str(exc))

        lst.itemDoubleClicked.connect(on_double_click)
        btn_up.clicked.connect(on_up)
        btn_dl.clicked.connect(on_download)
        refresh()
        dlg.exec()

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
        self._update_qr_preview(status)
        self.pc_name_lbl.setText(f"PC Name: {status['pc_name']}")
        self.ips_lbl.setText(f"Local IP(s): {', '.join(status['local_ips'])}")
        self.ports_lbl.setText(
            f"Ports: TCP {status['tcp_port']} | UDP {status['udp_port']} | Discovery {status['discovery_port']}"
        )
        if status.get("engine_running"):
            roots = ", ".join(status.get("engine_roots") or [])
            self.engine_lbl.setText(
                f"Rust File Engine v2: Running (TCP {status['engine_file_port']}) | Roots: {roots}"
            )
            self.engine_lbl.setStyleSheet("color: #22c55e; font-size: 12px;")
        else:
            self.engine_lbl.setText("Rust File Engine v2: Not running")
            self.engine_lbl.setStyleSheet("color: #94a3b8; font-size: 12px;")
        connected = status.get("connected_clients") or []
        if connected:
            desc = ", ".join(f"{c['device_name']} ({c['client_ip']})" for c in connected)
            self.sessions_lbl.setText(f"Active Sessions: {len(connected)} — {desc}")
        else:
            self.sessions_lbl.setText("Active Sessions: 0")
        self.error_lbl.setText(str(status["error"] or ""))

        ip_by_name = {c["device_name"]: c["client_ip"] for c in connected}
        self.devices_list.clear()
        for dev in status["trusted_devices"]:
            live_ip = ip_by_name.get(dev.device_name)
            suffix = f"  • LIVE {live_ip}" if live_ip else ""
            item = QListWidgetItem(f"{dev.device_name}  ({dev.device_id}){suffix}")
            item.setData(Qt.ItemDataRole.UserRole, dev.device_id)
            self.devices_list.addItem(item)

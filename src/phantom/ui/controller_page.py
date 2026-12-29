from PySide6.QtCore import QBuffer, QIODevice, QPoint, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QImage, QPainter, QPen, QPixmap, QPolygon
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

from phantom.modules.controller.cursor_capture import capture_screen_with_real_cursor
from phantom.modules.controller.manager import controller_manager
from phantom.modules.controller.screen_server import (
    ScreenPeekServer,
    has_active_viewer,
    update_latest_frame,
)
from phantom.ui.ghost_cursor_overlay import GhostCursorOverlay, warp_real_cursor


class ControllerPage(QWidget):
    """Phantom Controller wireless server management page inside Phantom Cockpit."""

    _ghost_event_signal = Signal(str, str, str, object, object)
    _ghost_disconnect_signal = Signal(str)
    _peer_prompt_signal = Signal(str, str, str, object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._last_device_snapshot: tuple = ()
        self._ghost_enabled = True
        self._ghost_overlay = GhostCursorOverlay()
        self._ghost_event_signal.connect(self._on_ghost_event)
        self._ghost_disconnect_signal.connect(self._on_ghost_disconnect)
        self._peer_prompt_signal.connect(self._show_peer_permission_dialog)
        controller_manager.set_ghost_callbacks(
            lambda ev, sid, name, a, b: self._ghost_event_signal.emit(ev, sid, name, a, b),
            lambda sid: self._ghost_disconnect_signal.emit(sid),
        )
        controller_manager.set_peer_permission_callback(self._request_peer_permission)
        self._screen_server = ScreenPeekServer(port=47507)
        self._screen_server.start()

        import threading

        self._capture_running = True
        self._capture_thread = threading.Thread(
            target=self._capture_loop,
            name="PhantomScreenCapture",
            daemon=True,
        )
        self._capture_thread.start()

        self._build_ui()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh_status)
        self._timer.start(2500)
        self.refresh_status()

    def _request_peer_permission(self, pc_name: str, ip: str, mode: str) -> bool:
        import threading

        holder = {"event": threading.Event(), "allowed": False}
        self._peer_prompt_signal.emit(pc_name, ip, mode, holder)
        holder["event"].wait(timeout=25.0)
        return bool(holder["allowed"])

    def _show_peer_permission_dialog(self, pc_name: str, ip: str, mode: str, holder: object) -> None:
        desc = "Ghost Cursor remote control + screen view" if mode == "ghost_control" else "view your screen"
        reply = QMessageBox.question(
            self,
            "Peer PC Connection Request",
            f"{pc_name} ({ip}) wants to {desc}.\n\nAllow this PC to connect?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if isinstance(holder, dict):
            holder["allowed"] = reply == QMessageBox.StandardButton.Yes
            holder["event"].set()

    def _open_peer_pc_viewer(self) -> None:
        import json
        import socket
        import urllib.request

        ip, ok = QInputDialog.getText(
            self,
            "Connect to Peer PC",
            "Enter peer PC's LAN IP running Phantom Cockpit:",
            text="",
        )
        if not ok or not ip.strip():
            return
        peer_ip = ip.strip()
        mode_choice, ok_mode = QInputDialog.getItem(
            self,
            "Access Mode",
            "Choose access mode:",
            ["ghost_control (Ghost Cursor + Screen)", "view (Screen Only)"],
            0,
            False,
        )
        if not ok_mode:
            return
        mode = "ghost_control" if mode_choice.startswith("ghost_control") else "view"

        try:
            with socket.create_connection((peer_ip, 47500), timeout=30) as s:
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                req = json.dumps({
                    "version": 1,
                    "type": "peer_request",
                    "pc_name": socket.gethostname(),
                    "mode": mode,
                }) + "\n"
                s.sendall(req.encode("utf-8"))
                buf = b""
                while b"\n" not in buf:
                    chunk = s.recv(4096)
                    if not chunk:
                        break
                    buf += chunk
                resp = json.loads(buf.split(b"\n", 1)[0].decode("utf-8"))
                if not resp.get("ok"):
                    QMessageBox.warning(self, "Access Denied", resp.get("message", "Peer denied request."))
                    return
                session_id = resp["session_id"]
                screen_port = int(resp.get("screen_port", 47507))

                dlg = QDialog(self)
                dlg.setWindowTitle(f"Peer PC — {resp.get('pc_name', peer_ip)} ({mode})")
                dlg.resize(960, 580)
                layout = QVBoxLayout(dlg)
                status_lbl = QLabel(f"Connected to {peer_ip} ({mode})")
                img_lbl = QLabel("Loading peer screen...")
                img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                img_lbl.setStyleSheet("background: #0b0e14; border-radius: 10px;")
                img_lbl.setMouseTracking(mode == "ghost_control")
                layout.addWidget(status_lbl)
                layout.addWidget(img_lbl, 1)

                last_pos = {"x": None, "y": None}
                seq = {"n": 0}

                def send_peer_cmd(payload: dict) -> None:
                    try:
                        payload["version"] = 1
                        payload["session_id"] = session_id
                        s.sendall((json.dumps(payload) + "\n").encode("utf-8"))
                    except Exception:
                        pass

                def on_move(ev) -> None:
                    if mode != "ghost_control":
                        return
                    x, y = ev.position().x(), ev.position().y()
                    if last_pos["x"] is not None:
                        dx = (x - last_pos["x"]) * 1.8
                        dy = (y - last_pos["y"]) * 1.8
                        seq["n"] += 1
                        send_peer_cmd({"type": "ghost_cursor_move", "sequence": seq["n"], "dx": dx, "dy": dy})
                    last_pos["x"], last_pos["y"] = x, y

                def on_press(ev) -> None:
                    if mode != "ghost_control":
                        return
                    btn = "right" if ev.button() == Qt.MouseButton.RightButton else "left"
                    send_peer_cmd({"type": "ghost_cursor_click", "button": btn, "action": "tap"})

                img_lbl.mouseMoveEvent = on_move  # type: ignore[method-assign]
                img_lbl.mousePressEvent = on_press  # type: ignore[method-assign]

                timer = QTimer(dlg)

                def fetch() -> None:
                    try:
                        with urllib.request.urlopen(f"http://{peer_ip}:{screen_port}/frame.jpg", timeout=1.2) as r:
                            data = r.read()
                        qimg = QImage.fromData(data, "JPEG")
                        if not qimg.isNull():
                            pix = QPixmap.fromImage(qimg).scaled(
                                img_lbl.size(),
                                Qt.AspectRatioMode.KeepAspectRatio,
                                Qt.TransformationMode.FastTransformation,
                            )
                            img_lbl.setPixmap(pix)
                    except Exception as exc:
                        status_lbl.setText(f"Waiting for peer screen ({exc})")

                timer.timeout.connect(fetch)
                timer.start(80)
                fetch()
                dlg.exec()
                timer.stop()
        except Exception as exc:
            QMessageBox.warning(self, "Peer Connection Failed", str(exc))

    def _on_ghost_event(self, event: str, session_id: str, device_name: str, a: object, b: object) -> None:
        if not self._ghost_enabled:
            return
        if event == "move":
            self._ghost_overlay.move_delta(session_id, device_name, float(a), float(b))
        elif event == "click":
            pos = self._ghost_overlay.get_position(session_id)
            if pos is not None:
                warp_real_cursor(pos[0], pos[1])
            controller_manager.click_real_mouse(str(a), str(b))

    def _on_ghost_disconnect(self, session_id: str) -> None:
        self._ghost_overlay.remove_cursor(session_id)

    def _toggle_ghost_cursors(self) -> None:
        self._ghost_enabled = not self._ghost_enabled
        if not self._ghost_enabled:
            self._ghost_overlay.clear_all()
        self.btn_ghost.setText("👻 Ghost Cursors: ON" if self._ghost_enabled else "👻 Ghost Cursors: OFF")

    def _capture_loop(self) -> None:
        import time

        while self._capture_running:
            if not has_active_viewer():
                time.sleep(0.2)
                continue
            self._capture_screen_frame()
            time.sleep(0.06)

    def _capture_screen_frame(self) -> None:
        if not has_active_viewer():
            return
        try:
            captured = capture_screen_with_real_cursor()
            if captured is not None:
                raw, w, h = captured
                qimg = QImage(raw, w, h, w * 4, QImage.Format.Format_RGB32)
                pixmap = QPixmap.fromImage(qimg)
            else:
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

        self.btn_ghost = QPushButton("👻 Ghost Cursors: ON")
        self.btn_ghost.clicked.connect(self._toggle_ghost_cursors)
        hc_layout.addWidget(self.btn_ghost)

        btn_peer_pc = QPushButton("🖥 Peer PC")
        btn_peer_pc.clicked.connect(self._open_peer_pc_viewer)
        hc_layout.addWidget(btn_peer_pc)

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
        item = self.devices_list.currentItem()
        if item is not None:
            selected_id = str(item.data(Qt.ItemDataRole.UserRole) or "")
            selected_text = item.text()
            for c in clients:
                ip = str(c.get("client_ip", ""))
                if not ip or ip.startswith("bt:"):
                    continue
                if c.get("device_name") and c["device_name"] in selected_text:
                    return ip
                if selected_id and c.get("session_id") == selected_id:
                    return ip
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
        dlg.setWindowTitle(f"Phone Storage — {phone_ip}")
        dlg.resize(620, 480)
        layout = QVBoxLayout(dlg)

        path_state = {"rel": ""}
        path_lbl = QLabel("/Internal Storage")
        lst = QListWidget()
        btn_row = QHBoxLayout()
        btn_up = QPushButton("⬆ Up")
        btn_refresh = QPushButton("↻ Refresh")
        btn_mkdir = QPushButton("📁+ Folder")
        btn_edit = QPushButton("✏ Edit")
        btn_upload = QPushButton("⬆ Upload/Paste")
        btn_dl = QPushButton("⬇ Download")
        btn_del = QPushButton("🗑 Delete")
        for b in (btn_up, btn_refresh, btn_mkdir, btn_edit, btn_upload, btn_dl, btn_del):
            btn_row.addWidget(b)
        layout.addWidget(path_lbl)
        layout.addWidget(lst, 1)
        layout.addLayout(btn_row)

        def fmt_size(size: int) -> str:
            if size < 1024:
                return f"{size} B"
            if size < 1024 * 1024:
                return f"{size / 1024:.1f} KB"
            return f"{size / (1024 * 1024):.1f} MB"

        def refresh() -> None:
            path_lbl.setText(f"/Internal Storage/{path_state['rel']}")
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
                    if entry["is_dir"]:
                        label = f"📁 {entry['name']}"
                    else:
                        label = f"📄 {entry['name']}  ({fmt_size(int(entry.get('size', 0)))})"
                    item = QListWidgetItem(label)
                    item.setData(Qt.ItemDataRole.UserRole, entry)
                    lst.addItem(item)
            except Exception as exc:
                QMessageBox.warning(dlg, "Connection Failed", str(exc))

        def on_double_click(item: QListWidgetItem) -> None:
            entry = item.data(Qt.ItemDataRole.UserRole)
            if not entry:
                return
            if entry["is_dir"]:
                path_state["rel"] = entry["path"]
                refresh()
            else:
                on_edit()

        def on_up() -> None:
            parts = [p for p in path_state["rel"].split("/") if p]
            if parts:
                parts.pop()
                path_state["rel"] = "/".join(parts)
                refresh()

        def on_mkdir() -> None:
            name, ok_name = QInputDialog.getText(dlg, "New Folder", "Folder name:")
            if not ok_name or not name.strip():
                return
            rel = f"{path_state['rel']}/{name.strip()}" if path_state["rel"] else name.strip()
            try:
                with socket.create_connection((phone_ip, 47506), timeout=4) as s:
                    s.sendall(f"MKDIR|{rel}\n".encode("utf-8"))
                    resp = s.recv(1024).decode("utf-8").strip()
                if not resp.startswith("OK"):
                    QMessageBox.warning(dlg, "Error", resp)
                refresh()
            except Exception as exc:
                QMessageBox.warning(dlg, "Failed", str(exc))

        def on_edit() -> None:
            item = lst.currentItem()
            if item is None:
                return
            entry = item.data(Qt.ItemDataRole.UserRole)
            if not entry or entry["is_dir"]:
                return
            try:
                with socket.create_connection((phone_ip, 47506), timeout=5) as s:
                    s.sendall(f"READ|{entry['path']}\n".encode("utf-8"))
                    hdr = b""
                    while b"\n" not in hdr:
                        chunk = s.recv(1024)
                        if not chunk:
                            break
                        hdr += chunk
                    line, rest = hdr.split(b"\n", 1)
                    if not line.startswith(b"OK|"):
                        QMessageBox.warning(dlg, "Cannot Edit", line.decode("utf-8"))
                        return
                    expected = int(line.decode("utf-8").split("|")[1])
                    body = bytearray(rest)
                    while len(body) < expected:
                        chunk = s.recv(65536)
                        if not chunk:
                            break
                        body.extend(chunk)
                text = bytes(body[:expected]).decode("utf-8")
            except Exception as exc:
                QMessageBox.warning(dlg, "Read Failed", str(exc))
                return

            from PySide6.QtWidgets import QTextEdit
            ed_dlg = QDialog(dlg)
            ed_dlg.setWindowTitle(f"Edit — {entry['name']}")
            ed_dlg.resize(560, 420)
            ed_layout = QVBoxLayout(ed_dlg)
            editor = QTextEdit()
            editor.setPlainText(text)
            btn_save = QPushButton("Save to Phone")
            ed_layout.addWidget(editor, 1)
            ed_layout.addWidget(btn_save)

            def do_save() -> None:
                payload = editor.toPlainText().encode("utf-8")
                try:
                    with socket.create_connection((phone_ip, 47506), timeout=6) as s:
                        s.sendall(f"WRITE|{entry['path']}|{len(payload)}\n".encode("utf-8"))
                        s.sendall(payload)
                        resp = s.recv(1024).decode("utf-8").strip()
                    if not resp.startswith("OK"):
                        QMessageBox.warning(ed_dlg, "Save Failed", resp)
                        return
                    ed_dlg.accept()
                    refresh()
                except Exception as exc:
                    QMessageBox.warning(ed_dlg, "Save Failed", str(exc))

            btn_save.clicked.connect(do_save)
            ed_dlg.exec()

        def on_upload() -> None:
            src, _ = QFileDialog.getOpenFileName(dlg, "Select PC File to Copy/Paste to Phone")
            if not src:
                return
            from pathlib import Path
            src_path = Path(src)
            rel = f"{path_state['rel']}/{src_path.name}" if path_state["rel"] else src_path.name
            try:
                size = src_path.stat().st_size
                with socket.create_connection((phone_ip, 47506), timeout=10) as s:
                    s.sendall(f"PUT|{rel}|{size}\n".encode("utf-8"))
                    with open(src_path, "rb") as f:
                        while True:
                            chunk = f.read(65536)
                            if not chunk:
                                break
                            s.sendall(chunk)
                    resp = s.recv(1024).decode("utf-8").strip()
                if not resp.startswith("OK"):
                    QMessageBox.warning(dlg, "Upload Failed", resp)
                    return
                QMessageBox.information(dlg, "Copied", f"Copied '{src_path.name}' to phone!")
                refresh()
            except Exception as exc:
                QMessageBox.warning(dlg, "Upload Failed", str(exc))

        def on_delete() -> None:
            item = lst.currentItem()
            if item is None:
                return
            entry = item.data(Qt.ItemDataRole.UserRole)
            if not entry:
                return
            confirm = QMessageBox.question(
                dlg, "Delete?", f"Delete '{entry['name']}' from phone?"
            )
            if confirm != QMessageBox.StandardButton.Yes:
                return
            try:
                with socket.create_connection((phone_ip, 47506), timeout=4) as s:
                    s.sendall(f"DELETE|{entry['path']}|CONFIRM\n".encode("utf-8"))
                    resp = s.recv(1024).decode("utf-8").strip()
                if not resp.startswith("OK"):
                    QMessageBox.warning(dlg, "Delete Failed", resp)
                refresh()
            except Exception as exc:
                QMessageBox.warning(dlg, "Delete Failed", str(exc))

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
        btn_refresh.clicked.connect(refresh)
        btn_mkdir.clicked.connect(on_mkdir)
        btn_edit.clicked.connect(on_edit)
        btn_upload.clicked.connect(on_upload)
        btn_dl.clicked.connect(on_download)
        btn_del.clicked.connect(on_delete)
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
        snapshot = tuple(
            (dev.device_id, dev.device_name, ip_by_name.get(dev.device_name))
            for dev in status["trusted_devices"]
        )
        if snapshot != self._last_device_snapshot:
            self._last_device_snapshot = snapshot
            self.devices_list.clear()
            for dev_id, dev_name, live_ip in snapshot:
                suffix = f"  • LIVE {live_ip}" if live_ip else ""
                item = QListWidgetItem(f"{dev_name}  ({dev_id}){suffix}")
                item.setData(Qt.ItemDataRole.UserRole, dev_id)
                self.devices_list.addItem(item)

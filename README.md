# Phantom 👻

**Windows-first · Local-first · Modular Architecture**

Phantom is your personal developer cockpit and computer hub: one application that helps you manage coding projects, find files, organize college study materials, monitor hardware and development ports, control development servers, back up your work with checksum verification, interact with everything through a local AI assistant, and pair seamlessly with your Android phone via **Phantom Controller v2**.

Phantom is completely useful without AI, runs 100% on your own computer, and is organized into modular independent subsystems.

---

## Key Features

1. **Project Cockpit & Manager**
   - Automatic technology and framework detection (Python, JS/TS, C#/.NET, Java, Rust, Go, PHP, Docker).
   - Git branch inspection, dirty state tracker, latest commit metadata.
   - One-click launch actions: File Explorer, VS Code, Cursor, Windsurf, custom IDE, Windows Terminal, PowerShell, CMD.
   - Batch recursive project scanning (`Scan Directory...`) and custom developer notes/tagging.

2. **Universal Full-Text Search (SQLite FTS5)**
   - High-speed indexed full-text search across registered projects and imported documents.
   - Contextual matching snippets with search term highlighting and line/page citations.
   - Automatic credential guard excluding `.env`, `*.pem`, `id_rsa`, `node_modules`, `.venv`, `.git`, and build folders.

3. **System Telemetry & Port Inspector**
   - Real-time hardware utilization via `psutil`: CPU, RAM, Disk, Network I/O.
   - **Dev Port Inspector** & active process manager.

4. **Server & Task Control**
   - Reusable launch profiles, port conflict detection, live streaming terminal log viewer, and Start All / Stop All.

5. **College Knowledge Base & Study Library**
   - Ingests PDFs, `.docx`, and Markdown notes with auto-generated notes, flashcards, and quiz questions.

6. **Backups & Disaster Recovery**
   - Automated `.zip` snapshots with SHA-256 verification, retention pruning, and safe restore.

7. **Phantom AI Assistant**
   - Local Ollama integration (`http://localhost:11434`) with context injection and built-in offline fallback.

8. **Wireless Controller & Mobile Companion (Phantom Controller v2)**
   - Integrated **🎮 Controller** tab managing both the Python Wi-Fi/Bluetooth companion server (`TCP 47500` / `UDP 47501` / Discovery `UDP 47502` / Bluetooth RFCOMM ch `4`) and the **Rust File Engine v2** sidecar (`phantom_engine.exe`, `TCP 47503` / `UDP 47504` / IPC `127.0.0.1:47505`).
   - Live **QR Code** pairing preview (`qrcode` + `pillow`), copyable `phantom://pair` Quick-Pair link, connected phone live IP readout, and device revocation.
   - **Bidirectional File Access:** Serve all PC drives & folders to your phone via Rust, and **📱 Browse Phone Files** (`Download/`, port `47506`) directly from Cockpit.
   - **Bidirectional Screen Mirror:** On-demand PC → Phone JPEG mirror (`TCP 47507`, zero CPU when idle) and **📺 View Phone Screen** (`TCP 47508`, Android `MediaProjection`).
   - **Common Shared Clipboard:** **📋 Common Clipboard** dialog right in the Windows system tray synced with the Android app.
   - Driverless keyboard/mouse gamepad mapping with live remapping from the phone.

9. **File Explorer Context Menu & Desktop Polish**
   - **Add to Phantom:** Right-click any folder (or empty space inside a folder) in Windows File Explorer to add it directly to your Phantom tray bookmarks. Enable via `Install_Explorer_Context_Menu.bat` (no Admin required; remove with `Uninstall_Explorer_Context_Menu.bat`).
   - Vesper-inspired dark theme, Windows System Tray (`QSystemTrayIcon`), optional silent auto-start on boot (`Phantom.vbs`).

---

## Requirements

- Windows 10 or later
- Python 3.10 or later
- Dependencies (see `requirements.txt`): `PySide6`, `psutil`, `pymupdf`, `python-docx`, `fastapi`, `uvicorn`, `requests`, `pydantic`, `qrcode`, `pillow`, `pytest`
- Optional: **Rust** (`cargo`) to rebuild `phantom_engine.exe` from the Controller repo

---

## Quick Start

Activate the virtual environment:
```powershell
.\.venv\Scripts\activate
```

Install dependencies:
```powershell
.\.venv\Scripts\pip install -r requirements.txt
```

Open required Windows Firewall ports (run once as Admin):
```powershell
.\Allow_Firewall.bat
```

*(Optional)* Add **"Add to Phantom"** to Windows File Explorer right-click menu:
```powershell
.\Install_Explorer_Context_Menu.bat
```

Run Phantom:
```powershell
.\.venv\Scripts\python -m phantom.main
```

Run the automated test suite:
```powershell
.\.venv\Scripts\pytest -v
```

---

## Data & Log Locations

- **Database**: `%LOCALAPPDATA%\Phantom\phantom.db`
- **Logs**: `%LOCALAPPDATA%\Phantom\logs\phantom.log`
- **Backups**: `%LOCALAPPDATA%\Phantom\backups\`
- **Paired controller devices**: `data\controller_trusted_devices.json`

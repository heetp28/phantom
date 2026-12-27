# Phantom 👻

**Windows-first · Local-first · Streamlined Developer Cockpit**

Phantom is a local-first personal developer cockpit for Windows: manage coding projects and dev servers together, search your files with `Ctrl+K`, monitor hardware and dev ports, summarize stored documents, annotate your screen transparently, chat with local Ollama AI, and pair with your Android phone via **Phantom Controller**.

---

## Pages (7 Tabs + Quick Popups)

1. **Dashboard** — live metrics, recent projects, quick actions, and recent activity.
2. **Projects & Servers** — two tabs in one page:
   - *Repositories:* auto-detect language/framework, inspect Git status/history, launch Explorer/Editor/Terminal, scaffold new projects, and scan folders.
   - *Servers & Tasks:* launch profiles, port conflict checks, live stdout/stderr viewer, and Start All / Stop All.
3. **System & Ports** — real-time CPU, RAM, Disk, Network telemetry, active processes, and 1-click port freeing (`psutil`).
4. **Document Summary** — import PDFs, `.docx`, and Markdown notes to extract text and auto-generate summaries, flashcards, and quizzes.
5. **Phantom AI** — optional local Ollama integration (`http://localhost:11434`) with offline diagnostic fallback.
6. **Controller** — wireless phone companion (Wi-Fi/Bluetooth + Rust `phantom_engine.exe` sidecar) with QR code pairing, file access, screen mirroring, and shared clipboard.
7. **Settings** — editor & terminal preferences, Ollama endpoint/model, Windows boot auto-start, desktop/Start Menu shortcuts, and data folder access.

**Global Quick Tools (Header Bar / System Tray):**
- **`Ctrl+K` Quick Search** — floating full-text SQLite FTS5 search popup across projects and documents (excludes `.env`, keys, `node_modules`, `.venv`, `.git`).
- **Quick Notes & Clipboard** — tabbed dialog combining the auto-saving developer Scratchpad and Common Clipboard.
- **Blackboard / Screen Annotator** — fullscreen transparent screen drawing (`T`), freeze mode (`F`), chalkboard, and whiteboard.
- **Quick Launcher Bookmarks** — tray-accessible folders, URLs, and apps with adaptive browse dialogs.

---

## Requirements

- Windows 10 or later
- Python 3.10 or later
- Dependencies defined in `pyproject.toml`: `PySide6`, `psutil`, `pymupdf`, `python-docx`, `requests`, `qrcode`, `pillow` (plus `pytest` for tests)
- Optional: **Rust** (`cargo`) to rebuild `phantom_engine.exe` from the Controller repo

---

## Quick Start

```powershell
# Activate virtual environment
.\.venv\Scripts\activate

# Install project & test dependencies
.\.venv\Scripts\pip install -e ".[test]"

# Run Phantom
.\.venv\Scripts\python -m phantom.main

# Run tests
.\.venv\Scripts\pytest -v
```

### Helper Scripts (`scripts/`)

- `scripts\Run_Phantom.bat` — launch Phantom from the repo root.
- `scripts\Setup_App.bat` — configure virtual env, Windows startup auto-launch, and shortcuts.
- `scripts\Install_Explorer_Context_Menu.bat` — add **"Add to Phantom"** to Windows File Explorer right-click menu (no Admin required).
- `scripts\Uninstall_Explorer_Context_Menu.bat` — remove the File Explorer context menu entry.

---

## Data & Log Locations

All application state is unified in a single SQLite database:

- **Database**: `%LOCALAPPDATA%\Phantom\phantom.db` (projects, launch profiles, settings, activity log, launcher bookmarks, document summaries, FTS5 indexes, and paired controller devices)
  - Existing `directory.json` and `data\controller_trusted_devices.json` files are automatically imported on first run when their SQLite tables are empty.
- **Logs**: `%LOCALAPPDATA%\Phantom\logs\phantom.log`

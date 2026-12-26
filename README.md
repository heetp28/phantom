# Phantom 👻

**Windows-first · Local-first · Modular Architecture**

Phantom is your personal developer cockpit and computer hub: one application that helps you manage coding projects, find files, organize college study materials, monitor hardware and development ports, control development servers, back up your work with checksum verification, and interact with everything through a local AI assistant.

Phantom is completely useful without AI, runs 100% on your own computer, and is organized into modular independent subsystems.

---

## Key Features

1. **Project Cockpit & Manager**
   - Automatic technology and framework detection (Python, JS/TS, C#/.NET, Java, Rust, Go, PHP, Docker).
   - Git branch inspection, dirty state (uncommitted modifications) tracker, latest commit metadata.
   - One-click launch actions: File Explorer, VS Code, Cursor, Windsurf, custom IDE, Windows Terminal, PowerShell, CMD.
   - Batch recursive project scanning (`Scan Directory...`) to import repositories in bulk.
   - Custom developer notes and tagging per project.

2. **Universal Full-Text Search (SQLite FTS5)**
   - High-speed indexed full-text search across all registered projects and imported documents.
   - Contextual matching snippets with search term highlighting and line/page citations.
   - Filtering by Category (All, Code, Documents), Project, and File Extension.
   - Automatic credential guard: excludes `.env`, `*.pem`, `id_rsa`, `node_modules`, `.venv`, `.git`, and build folders.

3. **System Telemetry & Port Inspector**
   - Real-time hardware utilization via `psutil`: CPU load (overall & per core), RAM (used vs total GB), Disk partition capacities, Network I/O rates (KB/s).
   - **Dev Port Inspector**: Detects active listening ports, highlighting common dev servers (3000, 5173, 8000, 8080, etc.) with owning PID, process name, and one-click browser launcher.
   - Active process manager with memory/CPU sorting and safe process termination.

4. **Server & Task Control**
   - Reusable launch profiles (e.g. `npm run dev`, `python -m uvicorn app:app`, `dotnet run`).
   - Port conflict detection: warns if a target port is already bound before launching.
   - Live streaming terminal log viewer with autoscroll, ANSI text rendering, and log search.
   - Global "Start All" and "Stop All" controls.

5. **College Knowledge Base & Study Library**
   - Ingests textbook PDFs, Word documents (`.docx`), and Markdown notes with page preservation.
   - Full-text search across academic resources.
   - **Study Tools**:
     - Auto-generates structured revision notes & chapter summaries.
     - Auto-generates revision flashcards with citations.
     - Auto-generates self-testing quiz questions.

6. **Backups & Disaster Recovery**
   - Configurable automated project snapshots with timestamped `.zip` archives.
   - SHA256 checksum generation for integrity verification.
   - Retention policy pruning (retains top N snapshots to conserve disk space).
   - Safe restoration workflow with directory traversal protection.

7. **Phantom AI Assistant**
   - Connects directly to local Ollama (`http://localhost:11434`) with model detection (e.g. `llama3`, `mistral`, `deepseek-r1`).
   - Injects rich context on demand: Project metadata, Git status, System diagnostics, and Knowledge base excerpts.
   - **Built-in Offline Fallback Mode**: If Ollama is offline or uninstalled, Phantom automatically switches to its local diagnostic engine so the UI never breaks.

8. **Phone Companion & Local API**
   - Embedded FastAPI daemon running on `127.0.0.1:8765`.
   - Responsive mobile-friendly web cockpit served at `http://127.0.0.1:8765/`.
   - Pairing token authentication.
   - Cross-device clipboard notes sync between phone and desktop.

9. **Desktop Polish & Windows System Tray**
   - Vesper-inspired cyberpunk dark theme (`#0d0f14` base palette).
   - Windows System Tray integration (`QSystemTrayIcon`) with minimize-to-tray on close.
   - Persistent settings and configuration.

---

## Requirements

- Windows 10 or later
- Python 3.10 or later
- Dependencies: PySide6, psutil, pymupdf, python-docx, fastapi, uvicorn, requests, pydantic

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

Phantom stores all runtime metadata in your Windows user profile:
- **Database**: `%LOCALAPPDATA%\Phantom\phantom.db`
- **Logs**: `%LOCALAPPDATA%\Phantom\logs\phantom.log`
- **Backups**: `%LOCALAPPDATA%\Phantom\backups\`

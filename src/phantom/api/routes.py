import secrets
import threading
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Header, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
import uvicorn

from phantom.core.config import APP_NAME, APP_VERSION, DEFAULT_API_HOST, DEFAULT_API_PORT
from phantom.core.database import get_setting, log_activity, set_setting
from phantom.core.logging import get_logger
from phantom.modules.launcher.manager import (
    add_launcher_bookmark,
    get_all_launcher_items,
    get_default_workspace,
    launch_target,
    remove_launcher_bookmark,
)
from phantom.modules.projects.manager import get_projects
from phantom.modules.servers.manager import server_manager
from phantom.modules.servers.profiles import get_launch_profiles
from phantom.modules.system.monitor import system_monitor
from phantom.modules.system.processes import free_port, get_listening_ports

logger = get_logger("api_routes")

app = FastAPI(title="Phantom Companion API", version=APP_VERSION)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_CLIPBOARD_TEXT = ""
_SERVER_INSTANCE: uvicorn.Server | None = None


def get_or_create_pairing_token() -> str:
    """Return existing pairing token or generate a secure new token."""
    token = get_setting("api_pairing_token", "")
    if not token:
        token = secrets.token_hex(16)
        set_setting("api_pairing_token", token)
    return token


MOBILE_WEB_DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Phantom Mobile Companion</title>
  <style>
    :root {
      --bg: #0d0f14;
      --card: #151821;
      --border: #232733;
      --accent: #7c3aed;
      --text: #e2e8f0;
      --muted: #94a3b8;
      --green: #10b981;
      --red: #ef4444;
    }
    body {
      margin: 0; padding: 16px; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg); color: var(--text);
    }
    .header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
    .logo { font-size: 20px; font-weight: 800; color: #a78bfa; letter-spacing: 0.5px; }
    .pill { background: rgba(16, 185, 129, 0.15); color: var(--green); padding: 4px 10px; border-radius: 12px; font-size: 11px; font-weight: bold; }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 14px; margin-bottom: 14px; }
    .title { font-size: 12px; text-transform: uppercase; color: var(--muted); font-weight: 700; margin-bottom: 8px; letter-spacing: 0.5px; }
    .stat-row { display: flex; justify-content: space-between; margin-bottom: 6px; font-size: 14px; }
    .item { border-bottom: 1px solid var(--border); padding: 8px 0; }
    .item:last-child { border-bottom: none; }
    .btn { background: var(--accent); color: white; border: none; border-radius: 6px; padding: 8px 12px; font-weight: bold; cursor: pointer; }
    .btn-sm { padding: 4px 8px; font-size: 11px; border-radius: 4px; }
    .btn-green { background: #059669; }
    .btn-red { background: #dc2626; }
    input, textarea { width: 100%; box-sizing: border-box; background: #0f1118; border: 1px solid var(--border); color: var(--text); border-radius: 6px; padding: 8px; margin-top: 6px; }
  </style>
</head>
<body>
  <div class="header">
    <div class="logo">👻 PHANTOM COMPANION</div>
    <div class="pill">● Connected</div>
  </div>

  <div class="card">
    <div class="title">System Performance</div>
    <div class="stat-row"><span>CPU Load:</span><strong id="cpu">...</strong></div>
    <div class="stat-row"><span>Memory (RAM):</span><strong id="ram">...</strong></div>
    <div class="stat-row"><span>Active Servers:</span><strong id="servers-count">...</strong></div>
  </div>

  <div class="card">
    <div class="title">Server Tasks & Remote Control</div>
    <div id="servers-list">Loading servers...</div>
  </div>

  <div class="card">
    <div class="title">Active Projects</div>
    <div id="projects-list">Loading projects...</div>
  </div>

  <div class="card">
    <div class="title">Quick Bookmarks & Apps (ProjectOpener)</div>
    <div id="launcher-list">Loading bookmarks...</div>
  </div>

  <div class="card">
    <div class="title">Phone ↔ Desktop Clipboard Sync</div>
    <textarea id="clip" rows="3" placeholder="Type text to send directly to your desktop..."></textarea>
    <button class="btn" style="width:100%; margin-top:8px;" onclick="saveClip()">Send to Desktop</button>
  </div>

  <script>
    async function loadData() {
      try {
        const s = await fetch('/api/status').then(r => r.json());
        document.getElementById('cpu').innerText = s.cpu_percent + '%';
        document.getElementById('ram').innerText = s.ram_percent + '% (' + s.ram_used_gb + ' GB)';
        document.getElementById('servers-count').innerText = s.active_servers_count;

        // Profiles
        const profiles = await fetch('/api/profiles').then(r => r.json());
        const sEl = document.getElementById('servers-list');
        if (profiles.length === 0) {
          sEl.innerHTML = '<div style="font-size:12px;color:var(--muted);">No launch profiles configured</div>';
        } else {
          sEl.innerHTML = profiles.map(p => `
            <div class="item" style="display:flex;justify-content:space-between;align-items:center;">
              <div>
                <strong>${p.name}</strong> <span style="font-size:11px;color:${p.status === 'running' ? '#10b981' : '#94a3b8'};">(${p.status.toUpperCase()})</span>
                <div style="font-size:11px;color:var(--muted);">${p.project_name} · Port: ${p.port || 'N/A'}</div>
              </div>
              <div>
                ${p.status === 'running' 
                  ? `<button class="btn btn-sm btn-red" onclick="controlServer(${p.id}, 'stop')">Stop</button>`
                  : `<button class="btn btn-sm btn-green" onclick="controlServer(${p.id}, 'start')">Start</button>`}
              </div>
            </div>
          `).join('');
        }

        // Projects
        const p = await fetch('/api/projects').then(r => r.json());
        const pEl = document.getElementById('projects-list');
        pEl.innerHTML = p.map(item => `
          <div class="item">
            <strong>${item.name}</strong> <span style="color:#a78bfa;font-size:11px;">(${item.language || 'Code'})</span>
            <div style="font-size:11px;color:var(--muted);">${item.git_branch ? 'Branch: ' + item.git_branch : item.path}</div>
          </div>
        `).join('') || '<div>No projects registered</div>';

        // Launcher Bookmarks
        const lData = await fetch('/api/launcher').then(r => r.json());
        const lEl = document.getElementById('launcher-list');
        const cats = lData.categories || {};
        let lHtml = '';
        for (const [cName, items] of Object.entries(cats)) {
          const keys = Object.keys(items);
          if (keys.length > 0) {
            lHtml += `<div style="font-size:12px; font-weight:bold; color:#a78bfa; margin-top:6px;">${cName}:</div>`;
            lHtml += `<div style="display:flex; flex-wrap:wrap; gap:6px; margin-top:4px;">` +
              keys.map(k => `<button class="btn btn-sm" onclick="launchBookmark('${cName}', '${items[k]}')">${k}</button>`).join('') +
              `</div>`;
          }
        }
        lEl.innerHTML = lHtml || '<div style="font-size:12px;color:var(--muted);">No bookmarks configured</div>';

        const c = await fetch('/api/clipboard').then(r => r.json());
        if (c.text && !document.getElementById('clip').matches(':focus')) {
          document.getElementById('clip').value = c.text;
        }
      } catch(e) {
        console.error(e);
      }
    }

    async function controlServer(id, action) {
      await fetch(`/api/servers/${id}/${action}`, { method: 'POST' });
      loadData();
    }

    async function launchBookmark(category, target) {
      await fetch('/api/launcher/open', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({category, target})
      });
      alert('Opened ' + target);
    }

    async function saveClip() {
      const text = document.getElementById('clip').value;
      await fetch('/api/clipboard', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({text})
      });
      alert('Saved to Desktop!');
    }

    loadData();
    setInterval(loadData, 2500);
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def get_companion_page() -> str:
    """Serve the responsive mobile web companion dashboard."""
    return MOBILE_WEB_DASHBOARD_HTML


@app.get("/api/status")
def get_status() -> dict[str, Any]:
    """Return system telemetry snapshot and active services count."""
    snapshot = system_monitor.get_snapshot()
    active_servers = server_manager.get_active_servers()
    ports = get_listening_ports(use_cache=True)
    dev_ports = [p for p in ports if p["is_dev"]]

    return {
        "app": APP_NAME,
        "version": APP_VERSION,
        "cpu_percent": snapshot["cpu_percent"],
        "ram_percent": snapshot["ram_percent"],
        "ram_used_gb": snapshot["ram_used_gb"],
        "ram_total_gb": snapshot["ram_total_gb"],
        "uptime_seconds": snapshot["uptime_seconds"],
        "active_servers_count": len(active_servers),
        "dev_ports_count": len(dev_ports),
    }


@app.get("/api/projects")
def list_projects() -> list[dict[str, Any]]:
    """Return registered coding projects with technology and Git information."""
    return get_projects()


@app.get("/api/profiles")
def list_profiles() -> list[dict[str, Any]]:
    """Return launch profiles with their current running status."""
    profiles = get_launch_profiles()
    res = []
    for p in profiles:
        st = server_manager.get_server_status(p["id"])
        res.append({**p, "status": st["status"]})
    return res


@app.get("/api/servers")
def list_servers() -> list[dict[str, Any]]:
    """Return active running development server instances."""
    return server_manager.get_active_servers()


@app.post("/api/servers/{profile_id}/start")
def start_server_remote(profile_id: int) -> dict[str, Any]:
    """Start a development server task remotely from mobile phone or browser."""
    ok, msg = server_manager.start_server(profile_id)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"status": "started", "message": msg}


@app.post("/api/servers/{profile_id}/stop")
def stop_server_remote(profile_id: int) -> dict[str, Any]:
    """Stop a running development server remotely."""
    server_manager.stop_server(profile_id)
    return {"status": "stopped"}


@app.post("/api/ports/{port}/free")
def free_port_remote(port: int) -> dict[str, Any]:
    """Terminate rogue process occupying target port remotely."""
    ok, msg = free_port(port)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"status": "freed", "message": msg}


@app.get("/api/clipboard")
def get_clipboard() -> dict[str, str]:
    """Retrieve shared clipboard / quick note content."""
    global _CLIPBOARD_TEXT
    return {"text": _CLIPBOARD_TEXT}


@app.post("/api/clipboard")
def update_clipboard(payload: dict[str, str]) -> dict[str, str]:
    """Save shared clipboard text from phone or local browser."""
    global _CLIPBOARD_TEXT
    _CLIPBOARD_TEXT = payload.get("text", "")
    log_activity("Phone Clipboard", f"Received {len(_CLIPBOARD_TEXT)} chars")
    return {"status": "ok", "text": _CLIPBOARD_TEXT}


# Quick Launcher Routes (ProjectOpener Integration)
@app.get("/api/launcher")
def get_launcher_bookmarks() -> dict[str, Any]:
    """Return categorized bookmarks and default workspace."""
    return {
        "categories": get_all_launcher_items(),
        "default": get_default_workspace(),
    }


@app.post("/api/launcher/open")
def open_launcher_item(payload: dict[str, str]) -> dict[str, Any]:
    """Trigger opening a URL, file, application, or directory on the host desktop."""
    target = payload.get("target", "")
    category = payload.get("category", "URLs")
    ok, msg = launch_target(target, category)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"status": "opened", "message": msg}


@app.post("/api/launcher/add")
def add_launcher_item(payload: dict[str, str]) -> dict[str, Any]:
    """Add a new bookmark from mobile or web."""
    cat = payload.get("category", "URLs")
    name = payload.get("name", "")
    target = payload.get("target", "")
    ok, msg = add_launcher_bookmark(cat, name, target)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"status": "added", "message": msg}


@app.delete("/api/launcher/remove")
def delete_launcher_item(payload: dict[str, str]) -> dict[str, Any]:
    """Remove a bookmark."""
    cat = payload.get("category", "URLs")
    name = payload.get("name", "")
    ok, msg = remove_launcher_bookmark(cat, name)
    if not ok:
        raise HTTPException(status_code=404, detail=msg)
    return {"status": "removed", "message": msg}


def run_api_server(host: str = DEFAULT_API_HOST, port: int = DEFAULT_API_PORT) -> uvicorn.Server:
    """Run FastAPI uvicorn server on a daemon thread."""
    global _SERVER_INSTANCE
    config = uvicorn.Config(app=app, host=host, port=port, log_level="warning")
    server = uvicorn.Server(config)
    _SERVER_INSTANCE = server

    def _serve():
        try:
            logger.info("Starting Phantom Companion API on %s:%d", host, port)
            server.run()
        except Exception as exc:
            logger.warning("FastAPI daemon error: %s", exc)

    thread = threading.Thread(target=_serve, daemon=True)
    thread.start()
    return server


def stop_api_server() -> None:
    """Gracefully stop running FastAPI companion server."""
    global _SERVER_INSTANCE
    if _SERVER_INSTANCE:
        _SERVER_INSTANCE.should_exit = True

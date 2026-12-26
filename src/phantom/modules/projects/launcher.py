import os
import shutil
import subprocess
from pathlib import Path

from phantom.core.database import get_setting, log_activity
from phantom.core.logging import get_logger

logger = get_logger("launcher")


def open_folder(path: str | Path) -> None:
    """Open the directory in Windows File Explorer."""
    p = Path(path).resolve()
    if not p.is_dir():
        raise ValueError(f"Directory not found: {p}")
    os.startfile(str(p))
    log_activity("Opened Explorer", f"Path: {p.name}")


def open_editor(path: str | Path, editor_preference: str = "auto") -> None:
    """Open the project directory in a code editor."""
    p = Path(path).resolve()
    if not p.is_dir():
        raise ValueError(f"Project directory not found: {p}")

    configured_path = get_setting("editor_path", "").strip()
    if configured_path and Path(configured_path).is_file():
        subprocess.Popen([configured_path, str(p)])
        log_activity("Opened Editor", f"{Path(configured_path).name} on {p.name}")
        return

    # Auto-detection order: VS Code -> Cursor -> Windsurf -> PyCharm
    executables = [
        ("code.cmd", "code"),
        ("cursor.cmd", "cursor"),
        ("windsurf.cmd", "windsurf"),
        ("pycharm64.exe", "pycharm"),
    ]

    for win_cmd, base_cmd in executables:
        found = shutil.which(win_cmd) or shutil.which(base_cmd)
        if found:
            subprocess.Popen([found, str(p)])
            log_activity("Opened Editor", f"{base_cmd} on {p.name}")
            return

    # Fallback to explorer if no editor command exists
    open_folder(p)
    raise ValueError(
        "No supported code editor CLI found in PATH (tried code, cursor, windsurf). "
        "Configure your custom editor executable in Phantom Settings."
    )


def open_terminal(path: str | Path) -> None:
    """Open a terminal session in the project directory."""
    p = Path(path).resolve()
    if not p.is_dir():
        raise ValueError(f"Project directory not found: {p}")

    preferred_term = get_setting("terminal_type", "auto").strip().lower()

    # 1. Windows Terminal if requested or available
    if preferred_term in ("wt", "terminal") or preferred_term == "auto":
        wt_path = shutil.which("wt.exe")
        if wt_path:
            subprocess.Popen([wt_path, "-d", str(p)])
            log_activity("Opened Terminal", f"Windows Terminal on {p.name}")
            return

    # 2. PowerShell
    if preferred_term == "powershell":
        pwsh = shutil.which("pwsh.exe") or shutil.which("powershell.exe")
        if pwsh:
            subprocess.Popen(
                [pwsh, "-NoExit"],
                cwd=str(p),
                creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
            log_activity("Opened Terminal", f"PowerShell on {p.name}")
            return

    # 3. Standard CMD
    subprocess.Popen(
        ["cmd.exe", "/K"],
        cwd=str(p),
        creationflags=subprocess.CREATE_NEW_CONSOLE,
    )
    log_activity("Opened Terminal", f"CMD on {p.name}")

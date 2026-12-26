import os
from pathlib import Path
import sys
from typing import Any

from phantom.core.database import get_setting, log_activity, set_setting
from phantom.core.logging import get_logger

logger = get_logger("startup")


def get_project_root() -> Path:
    """Resolve the absolute root directory of the Phantom project."""
    return Path(__file__).resolve().parent.parent.parent.parent


def get_pythonw_executable() -> Path:
    """Find pythonw.exe (windowless python) in the active venv or system."""
    root = get_project_root()
    venv_pythonw = root / ".venv" / "Scripts" / "pythonw.exe"
    if venv_pythonw.is_file():
        return venv_pythonw

    venv_python = root / ".venv" / "Scripts" / "python.exe"
    if venv_python.is_file():
        return venv_python

    # Fallback to sys.executable
    sys_exe = Path(sys.executable)
    sys_pythonw = sys_exe.parent / "pythonw.exe"
    if sys_pythonw.is_file():
        return sys_pythonw

    return sys_exe


def get_windows_startup_dir() -> Path:
    """Return the current user's Windows Startup directory."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        base = Path(appdata)
    else:
        base = Path.home() / "AppData" / "Roaming"

    startup_dir = base / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    startup_dir.mkdir(parents=True, exist_ok=True)
    return startup_dir


def get_windows_desktop_dir() -> Path:
    """Return the current user's Desktop directory."""
    userprofile = os.environ.get("USERPROFILE")
    if userprofile:
        desktop_dir = Path(userprofile) / "Desktop"
    else:
        desktop_dir = Path.home() / "Desktop"
    desktop_dir.mkdir(parents=True, exist_ok=True)
    return desktop_dir


def get_windows_programs_dir() -> Path:
    """Return the current user's Start Menu Programs directory."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        base = Path(appdata)
    else:
        base = Path.home() / "AppData" / "Roaming"

    prog_dir = base / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    prog_dir.mkdir(parents=True, exist_ok=True)
    return prog_dir


def generate_vbs_script_content() -> str:
    """Generate windowless VBScript launcher content for Phantom."""
    root = get_project_root()
    py_bin = get_pythonw_executable()
    entrypoint = root / "src" / "phantom" / "main.py"

    return (
        f"' Phantom Personal Developer Cockpit — Background App Launcher\n"
        f'Set WshShell = CreateObject("WScript.Shell")\n'
        f'WshShell.CurrentDirectory = "{root}"\n'
        f'WshShell.Run """{py_bin}"" ""{entrypoint}""", 0, False\n'
    )


def is_startup_enabled() -> bool:
    """Check if Phantom is configured to start on Windows boot."""
    target_vbs = get_windows_startup_dir() / "Phantom.vbs"
    target_bat = get_windows_startup_dir() / "Phantom.bat"
    return target_vbs.is_file() or target_bat.is_file()


def enable_windows_startup() -> tuple[bool, str]:
    """Register Phantom in Windows Startup so it starts silently when turning on the laptop."""
    try:
        startup_dir = get_windows_startup_dir()
        target_vbs = startup_dir / "Phantom.vbs"
        content = generate_vbs_script_content()

        target_vbs.write_text(content, encoding="utf-8")
        set_setting("start_on_boot", "1")
        log_activity("Enabled Windows Startup", f"Registered {target_vbs}")
        logger.info("Phantom auto-start registered at %s", target_vbs)
        return True, f"Phantom will now automatically start when your laptop boots ({target_vbs.name})."
    except Exception as exc:
        logger.error("Failed to enable Windows startup: %s", exc)
        return False, f"Could not enable Windows startup: {exc}"


def disable_windows_startup() -> tuple[bool, str]:
    """Remove Phantom from Windows Startup."""
    try:
        startup_dir = get_windows_startup_dir()
        target_vbs = startup_dir / "Phantom.vbs"
        target_bat = startup_dir / "Phantom.bat"

        removed = False
        if target_vbs.is_file():
            target_vbs.unlink()
            removed = True
        if target_bat.is_file():
            target_bat.unlink()
            removed = True

        set_setting("start_on_boot", "0")
        log_activity("Disabled Windows Startup", "Removed from Startup folder")
        logger.info("Phantom auto-start removed from startup folder")
        return True, "Phantom auto-start on laptop boot has been disabled."
    except Exception as exc:
        logger.error("Failed to disable Windows startup: %s", exc)
        return False, f"Could not disable Windows startup: {exc}"


def create_desktop_shortcut() -> tuple[bool, str, Path | None]:
    """Create a silent launcher on the user's Desktop."""
    try:
        desktop_dir = get_windows_desktop_dir()
        target_vbs = desktop_dir / "Phantom.vbs"
        content = generate_vbs_script_content()

        target_vbs.write_text(content, encoding="utf-8")
        log_activity("Created Desktop Shortcut", str(target_vbs))
        return True, f"Desktop shortcut created at {target_vbs}", target_vbs
    except Exception as exc:
        logger.error("Failed creating desktop shortcut: %s", exc)
        return False, str(exc), None


def create_start_menu_shortcut() -> tuple[bool, str, Path | None]:
    """Create a shortcut in the Windows Start Menu."""
    try:
        prog_dir = get_windows_programs_dir()
        target_vbs = prog_dir / "Phantom.vbs"
        content = generate_vbs_script_content()

        target_vbs.write_text(content, encoding="utf-8")
        log_activity("Created Start Menu Shortcut", str(target_vbs))
        return True, f"Start Menu shortcut created at {target_vbs}", target_vbs
    except Exception as exc:
        logger.error("Failed creating Start Menu shortcut: %s", exc)
        return False, str(exc), None


def sync_startup_on_app_start() -> None:
    """Ensure startup registration matches the user setting on launch."""
    setting_val = get_setting("start_on_boot", "1")
    if setting_val == "1" and not is_startup_enabled():
        enable_windows_startup()
    elif setting_val == "0" and is_startup_enabled():
        disable_windows_startup()

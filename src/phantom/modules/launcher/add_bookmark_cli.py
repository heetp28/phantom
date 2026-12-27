"""CLI entrypoint invoked by the Windows Explorer 'Add to Phantom' context menu."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

# Ensure src/ is importable when invoked directly via pythonw.exe.
_SRC_DIR = Path(__file__).resolve().parents[2]
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from phantom.core.database import initialize_database
from phantom.modules.launcher.manager import add_launcher_bookmark


def _notify(title: str, message: str, icon: int = 0x40) -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.user32.MessageBoxW(None, message, title, icon)
        except Exception:
            pass


def main() -> int:
    if len(sys.argv) < 2 or not sys.argv[1].strip():
        _notify("Add to Phantom", "No folder path was provided.", icon=0x30)
        return 1

    raw_path = sys.argv[1].strip().strip('"')
    target = Path(raw_path).resolve()
    if not target.exists():
        _notify("Add to Phantom", f"Path does not exist:\n{target}", icon=0x10)
        return 1

    name = target.name or str(target)
    initialize_database()
    ok, msg = add_launcher_bookmark("Files", name, str(target))
    if ok:
        _notify("Added to Phantom", f"'{name}' was added to your Phantom tray bookmarks!\n\n{target}")
        return 0
    _notify("Add to Phantom Failed", msg, icon=0x10)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

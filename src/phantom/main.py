from pathlib import Path
import sys

# Ensure src/ is importable even when running main.py directly without pip install -e .
_SRC_DIR = str(Path(__file__).resolve().parents[1])
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from phantom.core.config import APP_NAME, APP_VERSION
from phantom.core.database import initialize_database, log_activity
from phantom.core.logging import get_logger, setup_logging
from phantom.modules.controller.manager import controller_manager
from phantom.modules.servers.manager import server_manager
from phantom.ui.main_window import PhantomMainWindow

logger = get_logger("main")


def main() -> None:
    """Phantom Desktop entry point."""
    setup_logging()
    logger.info("Starting %s v%s...", APP_NAME, APP_VERSION)

    # 1. Initialize persistent SQLite database & FTS5 tables
    initialize_database()
    log_activity("Started Phantom", f"Session launched (v{APP_VERSION})")

    # 2. Launch Wireless Controller server (TCP 47500 / UDP 47501 / Discovery 47502)
    try:
        controller_manager.start()
    except Exception as exc:
        logger.warning("Could not launch controller server: %s", exc)

    # 3. Initialize PySide6 Desktop GUI
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("PhantomHub")

    # Resolve app icon in both source runs and PyInstaller frozen builds
    icon_candidates = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            icon_candidates.append(Path(meipass) / "assets" / "file.ico")
        icon_candidates.append(Path(sys.executable).resolve().parent / "assets" / "file.ico")
    icon_candidates.append(Path(__file__).resolve().parents[2] / "assets" / "file.ico")
    for icon_path in icon_candidates:
        if icon_path.is_file():
            app.setWindowIcon(QIcon(str(icon_path)))
            break

    # Prevent closing child/overlay windows (like Blackboard or Quick Notes) or minimizing to tray from terminating Phantom
    app.setQuitOnLastWindowClosed(False)

    window = PhantomMainWindow()
    window.show()

    # 4. Clean teardown on application exit
    exit_code = app.exec()

    logger.info("Shutting down Phantom...")
    controller_manager.stop()
    server_manager.stop_all()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()

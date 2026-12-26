import sys
from PySide6.QtWidgets import QApplication

from phantom.api.routes import run_api_server, stop_api_server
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

    # 2. Launch Local Companion API daemon on localhost:8765
    try:
        run_api_server()
    except Exception as exc:
        logger.warning("Could not launch companion API daemon: %s", exc)

    # 2b. Launch Wireless Controller server (TCP 47500 / UDP 47501 / Discovery 47502)
    try:
        controller_manager.start()
    except Exception as exc:
        logger.warning("Could not launch controller server: %s", exc)

    # 3. Initialize PySide6 Desktop GUI
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("PhantomHub")
    # Prevent closing child/overlay windows (like Blackboard or Scratchpad) or minimizing to tray from terminating Phantom
    app.setQuitOnLastWindowClosed(False)

    window = PhantomMainWindow()
    window.show()

    # 4. Clean teardown on application exit
    exit_code = app.exec()

    logger.info("Shutting down Phantom...")
    controller_manager.stop()
    server_manager.stop_all()
    stop_api_server()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()

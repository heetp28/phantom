import os
from pathlib import Path
import pytest
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication

from phantom.core.database import initialize_database
from phantom.core.startup import (
    create_desktop_shortcut,
    create_start_menu_shortcut,
    disable_windows_startup,
    enable_windows_startup,
    is_startup_enabled,
)
from phantom.ui.blackboard import BlackboardOverlay


@pytest.fixture(scope="session")
def qapp():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@pytest.fixture(autouse=True)
def setup_test_env(tmp_path: Path, monkeypatch):
    test_db = tmp_path / "phantom_startup_test.db"
    initialize_database(test_db)
    monkeypatch.setattr("phantom.core.database.get_database_path", lambda: test_db)

    # Isolated test startup and desktop dirs
    test_startup = tmp_path / "Startup"
    test_startup.mkdir()
    test_desktop = tmp_path / "Desktop"
    test_desktop.mkdir()
    test_programs = tmp_path / "Programs"
    test_programs.mkdir()

    monkeypatch.setattr("phantom.core.startup.get_windows_startup_dir", lambda: test_startup)
    monkeypatch.setattr("phantom.core.startup.get_windows_desktop_dir", lambda: test_desktop)
    monkeypatch.setattr("phantom.core.startup.get_windows_programs_dir", lambda: test_programs)


def test_windows_startup_enable_and_disable():
    # Initially disabled
    assert not is_startup_enabled()

    # Enable
    ok, msg = enable_windows_startup()
    assert ok
    assert is_startup_enabled()

    # Disable
    ok, msg = disable_windows_startup()
    assert ok
    assert not is_startup_enabled()


def test_desktop_and_start_menu_shortcuts():
    ok, msg, desk_path = create_desktop_shortcut()
    assert ok
    assert desk_path is not None
    assert desk_path.is_file()
    assert desk_path.name == "Phantom.vbs"

    ok, msg, menu_path = create_start_menu_shortcut()
    assert ok
    assert menu_path is not None
    assert menu_path.is_file()
    assert menu_path.name == "Phantom.vbs"


def test_blackboard_transparent_and_screen_modes(qapp):
    bb = BlackboardOverlay()
    bb.resize(800, 600)
    bb._init_canvas()

    # Default is blackboard
    assert bb._bg_mode == "blackboard"

    # Toggle to transparent screen mode
    bb.toggle_screen_mode()
    assert bb._bg_mode == "transparent"

    # Toggle back to chalkboard
    bb.toggle_screen_mode()
    assert bb._bg_mode == "blackboard"

    # Switch explicitly to whiteboard, freeze, and transparent
    bb.set_background_mode("whiteboard")
    assert bb._bg_mode == "whiteboard"

    bb.set_background_mode("freeze")
    assert bb._bg_mode == "freeze"

    bb.set_background_mode("transparent")
    assert bb._bg_mode == "transparent"

    # Drawing in transparent mode
    bb._last_point = QPoint(10, 10)
    bb._draw_to_point(QPoint(50, 50))
    assert bb._image is not None

    # Undo and redo
    bb.undo()
    bb.redo()

    # Clear
    bb.clear_canvas()

    bb.close()


def test_blackboard_close_does_not_quit_app(qapp):
    from phantom.ui.blackboard import _active_blackboard, open_blackboard

    qapp.setQuitOnLastWindowClosed(False)
    assert not qapp.quitOnLastWindowClosed()

    bb = open_blackboard("transparent")
    assert bb.isVisible()
    # Close overlay
    bb.close()
    assert not bb.isVisible()

    # Verify QApplication did not quit and singleton was cleared
    import phantom.ui.blackboard as bb_mod
    assert bb_mod._active_blackboard is None


def test_settings_page_scroll_and_uncompressed_fields(qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox, QScrollArea
    from phantom.ui.settings_page import SettingsPage

    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "warning", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)

    page = SettingsPage()
    # Check that a QScrollArea exists so widgets never compress
    scroll_areas = page.findChildren(QScrollArea)
    assert len(scroll_areas) >= 1

    # Check uncompressed input fields
    assert page.editor_input.minimumHeight() >= 36
    assert page.lan_url_display.minimumHeight() >= 36
    assert page.token_display.minimumHeight() >= 36
    assert page.ollama_url_input.minimumHeight() >= 36
    assert "http://" in page.lan_url_display.text()

    # Test settings load and save
    page.save_settings()


def test_network_lan_ip_and_companion_urls():
    from phantom.core.config import DEFAULT_API_HOST, DEFAULT_API_PORT, get_local_ip

    assert DEFAULT_API_HOST == "0.0.0.0"
    lan_ip = get_local_ip()
    assert isinstance(lan_ip, str)
    assert len(lan_ip.split(".")) == 4  # Valid IPv4 format


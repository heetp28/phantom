import os
from pathlib import Path
import pytest
from PySide6.QtWidgets import QApplication

from phantom.core.database import initialize_database
from phantom.ui.main_window import PhantomMainWindow


@pytest.fixture(scope="session")
def qapp():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_main_window_pages_instantiation(qapp, tmp_path: Path, monkeypatch):
    test_db = tmp_path / "phantom_ui_test.db"
    initialize_database(test_db)
    monkeypatch.setattr("phantom.core.database.get_database_path", lambda: test_db)

    window = PhantomMainWindow()
    assert window.pages.count() == 7

    # Lazy loading: only Dashboard should be instantiated before visiting other pages
    assert list(window._loaded_pages.keys()) == [0]

    # Switch across all pages and verify no runtime exceptions
    for i in range(7):
        window.show_page(i)
        assert window.pages.currentIndex() == i
        assert i in window._loaded_pages

    # Verify merged Projects & Servers tabs
    assert window.page_projects.tabs.count() == 2


def test_launcher_dialogs_instantiation(qapp, tmp_path: Path, monkeypatch):
    test_db = tmp_path / "phantom_dialogs_test.db"
    initialize_database(test_db)
    monkeypatch.setattr("phantom.core.database.get_database_path", lambda: test_db)

    from phantom.ui.blackboard import BlackboardOverlay
    from phantom.ui.launcher_dialogs import BookmarksManagerDialog, NewFileDialog, NewProjectDialog

    dlg_proj = NewProjectDialog()
    assert dlg_proj.name_edit is not None
    dlg_proj.close()

    dlg_file = NewFileDialog()
    assert dlg_file.name_edit is not None
    dlg_file.close()

    dlg_bm = BookmarksManagerDialog()
    assert dlg_bm.items_list is not None

    # Test Files mode -> selects folder
    dlg_bm.cat_list.setCurrentRow(1)  # Files
    assert "Folder" in dlg_bm.btn_browse_target.text()
    assert not dlg_bm.btn_browse_file.isHidden()

    # Test Apps mode -> selects runnables
    dlg_bm.cat_list.setCurrentRow(2)  # Apps
    assert "Runnable" in dlg_bm.btn_browse_target.text()
    assert dlg_bm.btn_browse_file.isHidden()

    # Test URLs mode -> disabled
    dlg_bm.cat_list.setCurrentRow(0)  # URLs
    assert not dlg_bm.btn_browse_target.isEnabled()

    dlg_bm.close()

    bb = BlackboardOverlay()
    assert bb.toolbar is not None
    bb.close()


def test_dashboard_page_scroll_and_uncompressed_layout(qapp, tmp_path: Path, monkeypatch):
    test_db = tmp_path / "phantom_dashboard_test.db"
    initialize_database(test_db)
    monkeypatch.setattr("phantom.core.database.get_database_path", lambda: test_db)

    from PySide6.QtWidgets import QScrollArea
    from phantom.ui.dashboard import DashboardPage

    page = DashboardPage()
    # Check that a QScrollArea exists so widgets never shrink
    scroll_areas = page.findChildren(QScrollArea)
    assert len(scroll_areas) >= 1

    # Check uncompressed heights for projects and activity list
    assert page.projects_list.minimumHeight() >= 240
    assert page.activity_list.minimumHeight() >= 200

    page.refresh_data()
    page.close()


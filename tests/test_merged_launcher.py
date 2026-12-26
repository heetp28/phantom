from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from phantom.api.routes import app
from phantom.core.database import initialize_database
from phantom.modules.launcher.manager import (
    add_launcher_bookmark,
    get_all_launcher_items,
    get_default_workspace,
    remove_launcher_bookmark,
    set_default_workspace,
)
from phantom.modules.projects.manager import get_projects
from phantom.modules.projects.scaffolder import (
    scaffold_new_file,
    scaffold_project,
    validate_project_name,
)

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path: Path, monkeypatch):
    test_db = tmp_path / "phantom_launcher_test.db"
    initialize_database(test_db)
    monkeypatch.setattr("phantom.core.database.get_database_path", lambda: test_db)
    monkeypatch.setattr(
        "phantom.modules.launcher.manager.get_directory_json_path",
        lambda: tmp_path / "directory.json",
    )


def test_validate_project_name():
    # Valid names
    ok, _ = validate_project_name("MyProject")
    assert ok
    ok, _ = validate_project_name("app-v2_final")
    assert ok

    # Invalid names with forbidden Windows characters
    for bad in ("proj/1", "bad:name", "test?", "star*", "quote\"", "pipe|"):
        ok, msg = validate_project_name(bad)
        assert not ok
        assert "cannot contain" in msg


def test_scaffold_project(tmp_path: Path):
    base_dir = tmp_path / "workspaces"
    base_dir.mkdir()

    success, msg, proj_path = scaffold_project(
        base_path=base_dir,
        project_name="DemoApp",
        project_type="Python",
        create_src=True,
        create_public=False,
        create_docs=True,
        create_data=True,
        create_test=True,
        create_readme=True,
        create_env=True,
        init_git=True,
        register_in_phantom=True,
        open_in_explorer=False,
    )

    assert success
    assert proj_path is not None
    assert proj_path.is_dir()
    assert (proj_path / "src" / "main.py").is_file()
    assert (proj_path / "docs").is_dir()
    assert (proj_path / "data").is_dir()
    assert (proj_path / "test").is_dir()
    assert (proj_path / "README.md").is_file()
    assert (proj_path / ".env").is_file()
    assert (proj_path / ".git").is_dir()

    # Check that it auto-registered in Phantom projects
    projects = get_projects()
    registered_names = [p["name"] for p in projects]
    assert "DemoApp" in registered_names


def test_scaffold_file(tmp_path: Path):
    dir_path = tmp_path / "files_dir"
    dir_path.mkdir()

    ok, msg, file_path = scaffold_new_file(dir_path, "quick_notes.txt", open_after=False)
    assert ok
    assert file_path is not None
    assert file_path.is_file()
    assert file_path.name == "quick_notes.txt"


def test_launcher_bookmarks_crud():
    # Add items
    ok, _ = add_launcher_bookmark("URLs", "DuckDuckGo", "https://duckduckgo.com")
    assert ok
    ok, _ = add_launcher_bookmark("Apps", "Calculator", "calc.exe")
    assert ok

    # Retrieve
    items = get_all_launcher_items()
    assert "DuckDuckGo" in items["URLs"]
    assert items["URLs"]["DuckDuckGo"] == "https://duckduckgo.com"
    assert "Calculator" in items["Apps"]

    # Remove
    ok, _ = remove_launcher_bookmark("URLs", "DuckDuckGo")
    assert ok

    # Verify removal
    items_after = get_all_launcher_items()
    assert "DuckDuckGo" not in items_after["URLs"]


def test_default_workspace():
    set_default_workspace("D:/MyProjects")
    assert get_default_workspace() == "D:/MyProjects"


def test_api_launcher_routes():
    # 1. Get launcher data
    resp = client.get("/api/launcher")
    assert resp.status_code == 200
    data = resp.json()
    assert "categories" in data
    assert "default" in data

    # 2. Add bookmark via API
    resp = client.post(
        "/api/launcher/add",
        json={"category": "URLs", "name": "PythonDocs", "target": "https://docs.python.org"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "added"

    # Verify it appears in GET
    resp = client.get("/api/launcher")
    assert "PythonDocs" in resp.json()["categories"]["URLs"]

    # 3. Open non-existent target should fail
    resp = client.post(
        "/api/launcher/open",
        json={"category": "Files", "target": "Z:/NonExistentPath/File.txt"},
    )
    assert resp.status_code == 400

    # 4. Remove bookmark via API
    resp = client.request(
        "DELETE",
        "/api/launcher/remove",
        json={"category": "URLs", "name": "PythonDocs"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "removed"

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from phantom.api.routes import app
from phantom.core.database import initialize_database
from phantom.modules.projects.detector import (
    detect_available_scripts,
    get_git_commit_history,
)
from phantom.modules.projects.manager import add_project
from phantom.modules.servers.profiles import (
    auto_generate_profiles_for_project,
    get_launch_profiles,
)
from phantom.modules.system.processes import free_port


client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path: Path, monkeypatch):
    test_db = tmp_path / "phantom_new_features_test.db"
    initialize_database(test_db)
    monkeypatch.setattr("phantom.core.database.get_database_path", lambda: test_db)


def test_free_port_validation():
    # Test non-positive port
    success, msg = free_port(0)
    assert not success
    assert "Invalid port" in msg

    # Test unused port
    success, msg = free_port(59999)
    assert not success
    assert "No active process" in msg


def test_detect_available_scripts_node(tmp_path: Path):
    proj_dir = tmp_path / "node_full_app"
    proj_dir.mkdir()
    (proj_dir / "package.json").write_text(
        '{"name": "full-app", "scripts": {"dev": "next dev", "build": "next build"}}',
        encoding="utf-8",
    )

    scripts = detect_available_scripts(proj_dir)
    assert len(scripts) == 2
    names = [s["name"] for s in scripts]
    assert "npm run dev" in names
    assert "npm run build" in names

    dev_script = next(s for s in scripts if s["name"] == "npm run dev")
    assert dev_script["port"] == 3000


def test_detect_available_scripts_python(tmp_path: Path):
    proj_dir = tmp_path / "py_cli_app"
    proj_dir.mkdir()
    (proj_dir / "main.py").write_text("print('cli')", encoding="utf-8")
    tests_dir = proj_dir / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_dummy.py").write_text("def test_ok(): pass", encoding="utf-8")

    scripts = detect_available_scripts(proj_dir)
    names = [s["name"] for s in scripts]
    assert "Run main.py" in names
    assert "Run Pytest Suite" in names


def test_auto_generate_profiles(tmp_path: Path):
    proj_dir = tmp_path / "auto_proj"
    proj_dir.mkdir()
    (proj_dir / "package.json").write_text(
        '{"name": "vite-app", "scripts": {"dev": "vite"}}',
        encoding="utf-8",
    )

    proj_id = add_project(proj_dir)
    assert proj_id > 0

    generated = auto_generate_profiles_for_project(proj_id)
    assert len(generated) == 1
    assert generated[0]["name"] == "npm run dev"
    assert generated[0]["port"] == 5173

    # Check database persistence
    profiles = get_launch_profiles(proj_id)
    assert len(profiles) == 1
    assert profiles[0]["command"] == "npm run dev"

    # Running a second time should not duplicate
    second_pass = auto_generate_profiles_for_project(proj_id)
    assert len(second_pass) == 0


def test_get_git_commit_history_non_git(tmp_path: Path):
    proj_dir = tmp_path / "no_git_dir"
    proj_dir.mkdir()
    history = get_git_commit_history(proj_dir)
    assert history == []


def test_api_server_and_port_routes():
    # Test profiles endpoint
    resp = client.get("/api/profiles")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)

    # Test free port endpoint with invalid port
    resp = client.post("/api/ports/0/free")
    assert resp.status_code == 400

    # Test free port endpoint with unused port
    resp = client.post("/api/ports/59999/free")
    assert resp.status_code == 400
    assert "No active process" in resp.json()["detail"]

    # Test stopping inactive/nonexistent server
    resp = client.post("/api/servers/99999/stop")
    assert resp.status_code == 200
    assert resp.json()["status"] == "stopped"

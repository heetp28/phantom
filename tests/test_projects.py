from pathlib import Path
import pytest

from phantom.core.database import initialize_database
from phantom.modules.projects.detector import detect_project_technologies, get_git_info
from phantom.modules.projects.manager import (
    add_project,
    get_project,
    get_projects,
    refresh_project_metadata,
    remove_project,
    scan_directory_for_projects,
    update_project,
)


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path: Path, monkeypatch):
    test_db = tmp_path / "phantom_test.db"
    initialize_database(test_db)
    monkeypatch.setattr("phantom.core.database.get_database_path", lambda: test_db)


def test_tech_detection_python(tmp_path: Path):
    proj_dir = tmp_path / "my_py_app"
    proj_dir.mkdir()
    (proj_dir / "pyproject.toml").write_text("[project]\nname='app'", encoding="utf-8")
    (proj_dir / "main.py").write_text("print('hello')", encoding="utf-8")

    tech = detect_project_technologies(proj_dir)
    assert tech["language"] == "Python"
    assert tech["entry_point"] == "main.py"


def test_tech_detection_javascript(tmp_path: Path):
    proj_dir = tmp_path / "my_node_app"
    proj_dir.mkdir()
    (proj_dir / "package.json").write_text('{"name": "app", "dependencies": {"react": "^18.0"}}', encoding="utf-8")
    (proj_dir / "index.js").write_text("console.log('hi')", encoding="utf-8")

    tech = detect_project_technologies(proj_dir)
    assert tech["language"] == "JavaScript"
    assert tech["framework"] == "React"


def test_projects_crud(tmp_path: Path):
    proj_dir = tmp_path / "crud_project"
    proj_dir.mkdir()
    (proj_dir / "main.py").write_text("print(1)", encoding="utf-8")

    proj_id = add_project(proj_dir)
    assert proj_id > 0

    # Retrieve
    proj = get_project(proj_id)
    assert proj is not None
    assert proj["name"] == "crud_project"
    assert proj["language"] == "Python"

    # Update
    update_project(proj_id, notes="Important project note")
    updated = get_project(proj_id)
    assert updated["notes"] == "Important project note"

    # List
    all_projs = get_projects()
    assert len(all_projs) >= 1

    # Remove
    remove_project(proj_id)
    assert get_project(proj_id) is None


def test_scan_directory_for_projects(tmp_path: Path):
    parent = tmp_path / "workspace"
    parent.mkdir()

    p1 = parent / "proj_alpha"
    p1.mkdir()
    (p1 / "package.json").write_text("{}", encoding="utf-8")

    p2 = parent / "proj_beta"
    p2.mkdir()
    (p2 / "pyproject.toml").write_text("{}", encoding="utf-8")

    ignored = parent / "node_modules"
    ignored.mkdir()
    (ignored / "package.json").write_text("{}", encoding="utf-8")

    discovered = scan_directory_for_projects(parent)
    discovered_names = {d.name for d in discovered}

    assert "proj_alpha" in discovered_names
    assert "proj_beta" in discovered_names
    assert "node_modules" not in discovered_names

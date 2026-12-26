from pathlib import Path
import time
import pytest

from phantom.core.database import initialize_database
from phantom.modules.projects.manager import add_project
from phantom.modules.servers.manager import is_port_in_use, server_manager
from phantom.modules.servers.profiles import (
    add_launch_profile,
    delete_launch_profile,
    get_launch_profile,
    get_launch_profiles,
    update_launch_profile,
)


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path: Path, monkeypatch):
    test_db = tmp_path / "phantom_servers_test.db"
    initialize_database(test_db)
    monkeypatch.setattr("phantom.core.database.get_database_path", lambda: test_db)


def test_launch_profiles_crud(tmp_path: Path):
    proj_dir = tmp_path / "profile_proj"
    proj_dir.mkdir()
    proj_id = add_project(proj_dir)

    prof_id = add_launch_profile(
        project_id=proj_id,
        name="Dev Server",
        command="python -m http.server 9999",
        port=9999,
    )
    assert prof_id > 0

    prof = get_launch_profile(prof_id)
    assert prof is not None
    assert prof["name"] == "Dev Server"
    assert prof["port"] == 9999

    update_launch_profile(prof_id, name="Renamed Server", port=8888)
    updated = get_launch_profile(prof_id)
    assert updated["name"] == "Renamed Server"
    assert updated["port"] == 8888

    profiles = get_launch_profiles(proj_id)
    assert len(profiles) == 1

    delete_launch_profile(prof_id)
    assert get_launch_profile(prof_id) is None


def test_server_process_start_stop(tmp_path: Path):
    proj_dir = tmp_path / "live_srv_proj"
    proj_dir.mkdir()
    proj_id = add_project(proj_dir)

    prof_id = add_launch_profile(
        project_id=proj_id,
        name="Echo Test",
        command="python -c \"import time; print('Server started'); time.sleep(2)\"",
        port=0,
    )

    ok, msg = server_manager.start_server(prof_id)
    assert ok is True

    # Check status
    time.sleep(0.5)
    st = server_manager.get_server_status(prof_id)
    assert st["status"] in ("running", "stopped")
    assert any("Server started" in line for line in st["logs"])

    # Stop
    server_manager.stop_server(prof_id)
    st2 = server_manager.get_server_status(prof_id)
    assert st2["status"] == "stopped"

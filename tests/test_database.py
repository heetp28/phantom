from pathlib import Path
import tempfile
import pytest

from phantom.core.database import (
    db_session,
    get_connection,
    get_recent_activity,
    get_setting,
    initialize_database,
    log_activity,
    set_setting,
)


@pytest.fixture
def temp_db(tmp_path: Path):
    db_file = tmp_path / "test_phantom.db"
    initialize_database(db_file)
    return db_file


def test_initialize_database(temp_db: Path):
    with db_session(temp_db) as conn:
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
        names = {row["name"] for row in tables}

        assert "projects" in names
        assert "project_tags" in names
        assert "launch_profiles" in names
        assert "settings" in names
        assert "activity_log" in names
        assert "launcher_items" in names
        assert "controller_trusted_devices" in names
        assert "knowledge_documents" in names
        assert "knowledge_chunks" in names
        assert "file_search_index" in names
        assert "knowledge_fts" in names


def test_settings_crud(temp_db: Path):
    set_setting("test_key", "test_value", db_path=temp_db)
    val = get_setting("test_key", db_path=temp_db)
    assert val == "test_value"

    # Update existing setting
    set_setting("test_key", "updated_value", db_path=temp_db)
    val2 = get_setting("test_key", db_path=temp_db)
    assert val2 == "updated_value"

    # Default fallback
    assert get_setting("non_existent", "fallback", db_path=temp_db) == "fallback"


def test_activity_logging(temp_db: Path):
    log_activity("Action 1", "Details 1", db_path=temp_db)
    log_activity("Action 2", "Details 2", db_path=temp_db)

    recent = get_recent_activity(limit=10, db_path=temp_db)
    assert len(recent) == 2
    assert recent[0]["action"] == "Action 2"
    assert recent[1]["action"] == "Action 1"


def test_pairing_manager_sqlite_and_legacy_migration(tmp_path: Path, monkeypatch):
    import json
    from phantom.core.database import delete_trusted_device, get_trusted_devices
    from phantom.modules.controller.pairing import PairingManager

    test_db = tmp_path / "pairing_test.db"
    initialize_database(test_db)
    monkeypatch.setattr("phantom.core.database.get_database_path", lambda: test_db)

    legacy_json = tmp_path / "controller_trusted_devices.json"
    legacy_json.write_text(
        json.dumps({
            "dev-1": {
                "device_name": "Pixel 9",
                "token": "tok-legacy-123",
                "paired_at": 1700000000.0,
            }
        }),
        encoding="utf-8",
    )

    pm = PairingManager(store_path=legacy_json, pairing_code="123456", use_db=True)
    devices = pm.list_devices()
    assert len(devices) == 1
    assert devices[0].device_id == "dev-1"
    assert devices[0].device_name == "Pixel 9"

    # Verify it was migrated into SQLite
    db_rows = get_trusted_devices()
    assert len(db_rows) == 1
    assert db_rows[0]["token"] == "tok-legacy-123"

    # Pair a second device and confirm persistence
    dev2, created = pm.authenticate_or_pair("127.0.0.1", "dev-2", "Galaxy", pairing_code="123456")
    assert created
    assert len(get_trusted_devices()) == 2

    # Revoke removes from SQLite too
    assert pm.revoke_device("dev-1")
    assert len(get_trusted_devices()) == 1
    assert delete_trusted_device("dev-2")
    assert get_trusted_devices() == []

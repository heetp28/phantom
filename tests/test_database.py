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
        assert "backup_jobs" in names
        assert "backup_history" in names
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

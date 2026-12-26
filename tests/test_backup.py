from pathlib import Path
import pytest

from phantom.core.database import initialize_database
from phantom.modules.backup.manager import (
    create_backup_job,
    execute_backup,
    get_backup_history,
    get_backup_jobs,
    restore_backup,
)


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path: Path, monkeypatch):
    test_db = tmp_path / "phantom_backup_test.db"
    initialize_database(test_db)
    monkeypatch.setattr("phantom.core.database.get_database_path", lambda: test_db)


def test_backup_and_restore(tmp_path: Path):
    source = tmp_path / "important_project"
    source.mkdir()
    (source / "app.py").write_text("print('critical production data')", encoding="utf-8")
    (source / "config.json").write_text('{"env": "test"}', encoding="utf-8")

    # Folder to be ignored
    nm = source / "node_modules"
    nm.mkdir()
    (nm / "dummy.js").write_text("// ignore me", encoding="utf-8")

    dest = tmp_path / "backup_storage"
    dest.mkdir()

    job_id = create_backup_job("Test Backup", source, dest, retention_count=2)
    assert job_id > 0

    # Run backup
    summary = execute_backup(job_id)
    assert Path(summary["archive_path"]).is_file()
    assert summary["file_count"] == 2  # app.py and config.json (node_modules excluded)
    assert len(summary["checksum"]) == 64  # SHA256 hex length

    # Check history
    history = get_backup_history(job_id)
    assert len(history) == 1
    assert history[0]["status"] == "completed"

    # Restore into fresh directory
    restore_dest = tmp_path / "restored_dir"
    res = restore_backup(summary["archive_path"], restore_dest)
    assert res["files_restored"] == 2
    assert (restore_dest / "app.py").is_file()
    assert (restore_dest / "app.py").read_text(encoding="utf-8") == "print('critical production data')"
    assert not (restore_dest / "node_modules").exists()

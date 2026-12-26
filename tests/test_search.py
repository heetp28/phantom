from pathlib import Path
import pytest

from phantom.core.database import initialize_database
from phantom.modules.search.indexer import index_single_project
from phantom.modules.search.query import search_all


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path: Path, monkeypatch):
    test_db = tmp_path / "phantom_search_test.db"
    initialize_database(test_db)
    monkeypatch.setattr("phantom.core.database.get_database_path", lambda: test_db)


def test_fts5_indexing_and_search(tmp_path: Path):
    proj_dir = tmp_path / "sample_repo"
    proj_dir.mkdir()

    # Indexable code file
    (proj_dir / "calculator.py").write_text("""
class SuperCalculator:
    def add(self, a, b):
        return a + b
    def calculate_quantum_variance(self):
        return 42
    """, encoding="utf-8")

    # Sensitive file (should be ignored)
    (proj_dir / ".env").write_text("SECRET_KEY=super_secret_value", encoding="utf-8")

    # Index
    stats = index_single_project(proj_dir, "sample_repo")
    assert stats["files"] == 1

    # Search for term
    results = search_all("quantum_variance")
    assert len(results) == 1
    assert results[0]["title"] == "calculator.py"
    assert "quantum_variance" in results[0]["snippet"]

    # Search for sensitive secret (must NOT appear)
    sec_results = search_all("super_secret_value")
    assert len(sec_results) == 0

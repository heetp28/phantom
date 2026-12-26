from pathlib import Path
import pytest

from phantom.core.database import initialize_database
from phantom.modules.knowledge.importer import (
    delete_document,
    get_documents,
    import_document,
)
from phantom.modules.knowledge.retrieval import (
    generate_flashcards,
    generate_quiz,
    generate_study_summary,
    search_knowledge_chunks,
)


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path: Path, monkeypatch):
    test_db = tmp_path / "phantom_kno_test.db"
    initialize_database(test_db)
    monkeypatch.setattr("phantom.core.database.get_database_path", lambda: test_db)


def test_import_and_study_aids(tmp_path: Path):
    doc_file = tmp_path / "os_notes.md"
    doc_file.write_text("""# Operating Systems Chapter 1
Kernel: The core component of an operating system managing system resources.
Process: An instance of a program in execution.
Deadlock: A situation where two or more processes are unable to proceed because each is waiting for the other.
Virtual Memory: A memory management technique providing an idealized abstraction of storage resources.
""", encoding="utf-8")

    doc_id = import_document(doc_file, subject="CS204")
    assert doc_id > 0

    docs = get_documents()
    assert len(docs) == 1
    assert docs[0]["subject"] == "CS204"

    # Test Study Summary
    summary = generate_study_summary(doc_id)
    assert "Operating Systems" in summary["summary"] or len(summary["key_points"]) > 0

    # Test Flashcards
    flashcards = generate_flashcards(doc_id)
    assert len(flashcards) >= 1
    assert any("Kernel" in f["front"] or "Process" in f["front"] for f in flashcards)

    # Test Quiz
    quiz = generate_quiz(doc_id)
    assert len(quiz) >= 1

    # Test Knowledge FTS Search
    matches = search_knowledge_chunks("Deadlock")
    assert len(matches) >= 1
    assert "CS204" in matches[0]["subject"]

    # Delete
    delete_document(doc_id)
    assert len(get_documents()) == 0

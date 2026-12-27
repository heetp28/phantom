from pathlib import Path
import pytest

from phantom.core.database import db_session, initialize_database
from phantom.modules.ai.provider import (
    check_ollama_status,
    clear_ollama_status_cache,
    generate_offline_response,
    stream_ai_chat,
)
from phantom.modules.ai.tools import build_knowledge_context, build_projects_context
from phantom.modules.projects.manager import add_project


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path: Path, monkeypatch):
    test_db = tmp_path / "phantom_ai_test.db"
    initialize_database(test_db)
    monkeypatch.setattr("phantom.core.database.get_database_path", lambda: test_db)
    clear_ollama_status_cache()


def test_offline_diagnostic_fallback():
    resp = generate_offline_response("list my projects and git branches", context={})
    assert "Project Analysis" in resp

    resp_sys = generate_offline_response("check system cpu load", context={})
    assert "System Diagnostics" in resp_sys

    resp_srv = generate_offline_response("what dev servers are running on my ports?", context={})
    assert "Server Status" in resp_srv

    resp_err = generate_offline_response("how to fix EADDRINUSE port error?", context={})
    assert "Diagnostic Assistant" in resp_err

    resp_doc = generate_offline_response(
        "summarize this document",
        context={"knowledge": "Focused Document: OS Notes\n• [OS Notes · Page 1]: Virtual memory paging."},
    )
    assert "Document Search Results" in resp_doc
    assert "Virtual memory paging" in resp_doc


def test_stream_ai_chat_offline():
    messages = [{"role": "user", "content": "Hello Phantom"}]
    chunks = list(stream_ai_chat(messages, model_name=None))
    full_text = "".join(chunks)
    assert len(full_text) > 0
    assert "Phantom" in full_text


def test_ollama_status_cache(monkeypatch):
    calls = {"count": 0}

    def fake_get(url, timeout):
        calls["count"] += 1
        raise ConnectionError("offline")

    monkeypatch.setattr("phantom.modules.ai.provider.requests.get", fake_get)

    assert check_ollama_status(force_refresh=True) == (False, [])
    assert check_ollama_status(force_refresh=False) == (False, [])
    assert calls["count"] == 1  # Second call served from cache


def test_focused_project_and_document_context(tmp_path: Path):
    proj_dir = tmp_path / "sample_repo"
    proj_dir.mkdir()
    (proj_dir / "README.md").write_text("# Sample Repo\nFast local helper app.", encoding="utf-8")
    proj_id = add_project(proj_dir)

    proj_ctx = build_projects_context(project_id=proj_id)
    assert "Focused Project: sample_repo" in proj_ctx
    assert "Fast local helper app." in proj_ctx

    with db_session() as conn:
        cur = conn.execute(
            "INSERT INTO knowledge_documents (file_path, title, subject, file_type, page_count, chunk_count) VALUES (?, ?, ?, ?, ?, ?)",
            (str(tmp_path / "notes.pdf"), "OS Lecture", "CS101", "pdf", 1, 1),
        )
        doc_id = cur.lastrowid
        conn.execute(
            "INSERT INTO knowledge_chunks (doc_id, page_number, content, tags) VALUES (?, ?, ?, ?)",
            (doc_id, 2, "Deadlock requires mutual exclusion, hold and wait, no preemption, and circular wait.", "os"),
        )

    doc_ctx = build_knowledge_context(doc_id=doc_id)
    assert "[OS Lecture · Page 2]" in doc_ctx
    assert "circular wait" in doc_ctx

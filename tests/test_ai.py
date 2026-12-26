from pathlib import Path
import pytest

from phantom.core.database import initialize_database
from phantom.modules.ai.provider import generate_offline_response, stream_ai_chat


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path: Path, monkeypatch):
    test_db = tmp_path / "phantom_ai_test.db"
    initialize_database(test_db)
    monkeypatch.setattr("phantom.core.database.get_database_path", lambda: test_db)


def test_offline_diagnostic_fallback():
    # 1. Project query
    resp = generate_offline_response("list my projects and git branches", context={})
    assert "Project Analysis" in resp

    # 2. System query
    resp_sys = generate_offline_response("check system cpu load", context={})
    assert "System Diagnostics" in resp_sys

    # 3. Server query
    resp_srv = generate_offline_response("what dev servers are running on my ports?", context={})
    assert "Server Status" in resp_srv

    # 4. Error query
    resp_err = generate_offline_response("how to fix EADDRINUSE port error?", context={})
    assert "Diagnostic Assistant" in resp_err


def test_stream_ai_chat_offline():
    messages = [{"role": "user", "content": "Hello Phantom"}]
    chunks = list(stream_ai_chat(messages, model_name=None))
    full_text = "".join(chunks)
    assert len(full_text) > 0
    assert "Phantom" in full_text

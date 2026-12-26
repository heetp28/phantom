from fastapi.testclient import TestClient

from phantom.api.routes import app


client = TestClient(app)


def test_api_companion_page():
    response = client.get("/")
    assert response.status_code == 200
    assert "Phantom Mobile Companion" in response.text


def test_api_status_endpoint():
    response = client.get("/api/status")
    assert response.status_code == 200
    data = response.json()
    assert "cpu_percent" in data
    assert "ram_percent" in data
    assert "version" in data


def test_api_clipboard():
    post_resp = client.post("/api/clipboard", json={"text": "Test phone note"})
    assert post_resp.status_code == 200

    get_resp = client.get("/api/clipboard")
    assert get_resp.status_code == 200
    assert get_resp.json()["text"] == "Test phone note"

import pytest
from fastapi.testclient import TestClient

from app import store
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "DB", tmp_path / "d" / "t.db")
    monkeypatch.setenv("LLM_PROVIDER", "demo")


def start(name="Asha"):
    return client.post("/api/calls", json={"name": name}).json()


def say(c, text):
    return client.post(f"/api/calls/{c['id']}/turn", json={"text": text, "step": c["step"], "stage": c["stage"]}).json()


def test_repeated_request_is_not_a_second_answer():
    c = say(start(), "yes")
    first, again = say(c, "I teach"), say(c, "I teach")
    assert first["step"] == again["step"] == 1
    assert len(client.get("/api/leads").json()[0]["answers"]) == 1


def test_unknown_call():
    assert client.post("/api/calls/nope/turn", json={"text": "hi", "step": 0, "stage": "consent"}).status_code == 404


def test_blank_name_and_language_are_checked():
    assert client.post("/api/calls", json={"name": " "}).status_code == 422
    assert client.post("/api/calls", json={"name": "A", "lang": "fr"}).status_code == 422


def test_csv_is_excel_friendly_and_safe():
    c = say(start("=cmd()"), "yes")
    say(c, "मैं टीचर हूँ")
    raw = client.get("/api/leads.csv").content
    assert raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    assert "'=cmd()" in text and "मैं टीचर हूँ" in text


def test_hangup_and_delete():
    c = start()
    client.post(f"/api/calls/{c['id']}/hangup")
    assert client.get("/api/leads").json()[0]["stage"] == "stopped"
    client.delete(f"/api/leads/{c['id']}")
    assert client.get("/api/leads").json() == []


def test_other_hosts_are_refused():
    assert client.get("/api/leads", headers={"host": "evil.example"}).status_code == 400

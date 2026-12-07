"""Online mode: private workspace per browser, no SMTP, the Groq client, and no fetching of private addresses."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app import config, llm, web
from app.main import app


@pytest.fixture
def online(monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_MODE", True)


def test_each_browser_gets_its_own_workspace(online):
    a, b = TestClient(app), TestClient(app)
    r = a.get("/api/health")
    assert "ieys_ws=" in r.headers["set-cookie"] and "HttpOnly" in r.headers["set-cookie"]
    a.put("/api/settings", json={"my_addresses": "a@example.com"})
    assert a.get("/api/settings").json()["my_addresses"] == ["a@example.com"]
    assert b.get("/api/settings").json()["my_addresses"] == []           # b never sees a's data
    assert a.get("/api/settings").json()["my_addresses"] == ["a@example.com"]   # and a keeps it


def test_online_never_sends(online):
    c = TestClient(app)
    assert c.put("/api/settings", json={"send_mode": "send"}).status_code == 400
    c.put("/api/settings", json={"smtp_host": "smtp.example.com", "smtp_user": "x", "smtp_pass": "y"})
    s = c.get("/api/settings").json()
    assert s["send_mode"] == "dry" and s["smtp_host"] == "" and s["password_set"] is False and s["public"] is True
    assert c.post("/api/settings/check-smtp").json()["ok"] is False


def test_private_addresses_are_not_fetched():
    for url in ("http://127.0.0.1/", "http://localhost:8000/", "http://169.254.169.254/latest/meta-data/",
                "http://10.0.0.5/", "file:///etc/passwd", "ftp://example.com/"):
        assert web.public_host(url) is False, url


class _Resp:
    def __init__(self, status, data=None):
        self.status_code, self._data, self.headers = status, data or {}, {}

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("err", request=httpx.Request("POST", "https://x"), response=httpx.Response(self.status_code))


def test_groq_falls_back_to_json_mode_and_never_records_the_key(monkeypatch):
    monkeypatch.setattr(config, "LLM_ENABLED", "auto")
    monkeypatch.setattr(config, "LLM_PROVIDER", "auto")
    monkeypatch.setattr(config, "GROQ_API_KEY", "gsk_test_secret")
    sent = []

    def fake_post(url, json=None, headers=None, timeout=None):
        sent.append(dict(json))                 # httpx serialises at call time; keep what was sent
        if len(sent) == 1:
            return _Resp(400)                     # structured output refused: retry in plain JSON mode
        return _Resp(200, {"choices": [{"message": {"content": '{"subject": "hi"}'}}],
                           "usage": {"prompt_tokens": 10, "completion_tokens": 3}})

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    assert llm.provider() == "groq" and llm.model_name() == config.GROQ_MODEL
    out, run = llm.generate_json("write it", {"type": "object"}, "draft pitch")
    assert out == {"subject": "hi"} and run["ok"] == 1
    assert sent[0]["response_format"]["type"] == "json_schema" and sent[0]["response_format"]["json_schema"]["name"] == "draft_pitch"
    assert sent[1]["response_format"] == {"type": "json_object"} and "reasoning_effort" not in sent[1]
    assert "gsk_test_secret" not in str(run)


def test_compose_address_rebuilds_only_exact_masks():
    import sqlite3
    from app import matching
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT)")
    con.execute("INSERT INTO people VALUES (1, 'Asha Rao')")
    ok = {"address": "a***@ex.ai", "pattern": "first"}
    assert matching.compose_address(con, 1, ok) == "asha@ex.ai"
    assert matching.compose_address(con, 1, {"address": "a*****@ex.ai", "pattern": "first"}) is None   # length differs
    assert matching.compose_address(con, 1, {"address": "a***@ex.ai", "pattern": None}) is None
    assert matching.compose_address(con, 1, {"address": "founders@ex.ai", "pattern": None}) == "founders@ex.ai"


def test_mailhost_knows_webmail_and_rejects_junk():
    from fastapi.testclient import TestClient
    from app.main import app
    t = TestClient(app)
    assert t.get("/api/mailhost", params={"email": "me@gmail.com"}).json()["provider"] == "google"
    assert t.get("/api/mailhost", params={"email": "me@hotmail.com"}).json()["provider"] == "outlook"
    assert t.get("/api/mailhost", params={"email": "not an email"}).status_code == 400

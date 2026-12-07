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


def test_online_hides_the_operator_workbench(online):
    c = TestClient(app)
    for path in ("/api/data", "/api/hiring", "/api/runs", "/api/runs/1", "/api/drafts/1/trace", "/api/voice"):
        assert c.get(path).status_code == 404, path
    assert c.post("/api/voice/suggestions/1", json={}).status_code == 404
    assert c.get("/api/health").json()["public"] is True


def _confirm(c):
    from tests.conftest import ANSWERS, DEMO_CV, PREFS
    facts = c.post("/api/profile/parse", data={"text": DEMO_CV}).json()["facts"]
    assert c.post("/api/profile/confirm", json={"facts": facts, "answers": ANSWERS, "prefs": PREFS,
                                                "source_name": "demo_cv.txt"}).status_code == 200


def test_a_new_instance_restores_the_draft_instead_of_writing_again(online):
    a, b = TestClient(app), TestClient(app)          # b stands in for a fresh server instance with an empty /tmp
    _confirm(a)
    pid = a.get("/api/people").json()["people"][0]["person_id"]
    sid = a.get(f"/api/people/{pid}").json()["startup"]["id"]
    brief = a.get(f"/api/research/{sid}").json()
    d = a.post("/api/drafts", json={"person_id": pid, "pitch": True}).json()["current"]

    _confirm(b)
    assert b.get(f"/api/people/{pid}").json()["draft_id"] is None
    r = b.post("/api/drafts/restore", json={"person_id": pid, "subject": d["subject"], "body": d["body"] + " edited",
                                           "claims": d["claims"], "brief": brief}).json()
    assert r["current"]["origin"] == "restored" and r["current"]["body"] == d["body"] + " edited"
    assert "errors" in r["current"]["report"]
    assert b.get(f"/api/people/{pid}").json()["draft_id"] == r["id"]
    assert b.get(f"/api/research/{sid}").json()["cached"] is True        # no second research
    again = b.post("/api/drafts/restore", json={"person_id": pid, "subject": "x", "body": "y"}).json()
    assert again["id"] == r["id"] and again["current"]["subject"] == d["subject"]   # never overwrites a live draft


def test_a_lost_server_workspace_comes_back_from_the_browsers_copy(online):
    """Vercel can route the next request to an instance whose /tmp is empty: the tracker said 'nothing tracked yet'
    with seven drafts written. Every write now returns the browser a copy; a behind instance asks for it."""
    import shutil
    c = TestClient(app)
    c.get("/api/health")
    pid = 1                                     # any seeded founder
    r = c.post(f"/api/outreach/{pid}/events", json={"kind": "note", "detail": "met at a meetup"})
    assert r.status_code == 200
    snap = r.json()["_sync"]
    assert snap["rev"] >= 1 and any(e["detail"] == "met at a meetup" for e in snap["tables"]["outreach_events"])
    assert not any("pass" in s["key"] for s in snap["tables"]["settings"])
    assert all(f["profile_version_id"] for f in snap["tables"]["facts"])      # only your rows travel

    shutil.rmtree(config.BASE_RUNTIME / "ws" / c.cookies["ieys_ws"])           # the instance is recycled
    behind = c.get("/api/outreach", headers={"x-ieys-rev": str(snap["rev"])})
    assert behind.status_code == 409 and behind.json()["sync"] is True

    assert c.post("/api/sync/import", json=snap).json()["restored"] is True
    rows = c.get("/api/outreach", headers={"x-ieys-rev": str(snap["rev"])}).json()["rows"]
    assert any("met at a meetup" in r["notes"] for r in rows)
    assert c.post("/api/sync/import", json=snap).json()["restored"] is False    # never rolls a newer copy back

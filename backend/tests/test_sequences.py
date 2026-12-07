"""Campaigns: bulk drafts, a review gate, follow-ups on a schedule, and opt-in sending to founders."""
import smtplib
from datetime import timedelta

import pytest

from app import campaigns, db, delivery


def people(client):
    return client.get("/api/people").json()["people"]


def new_campaign(client, pids, name="test", steps=(0, 4, 10)):
    c = client.post("/api/campaigns", json={"name": name, "person_ids": pids, "steps": list(steps)}).json()
    for pid in pids:
        r = client.post(f"/api/campaigns/{c['id']}/members/{pid}/prepare")
        assert r.status_code == 200, r.text
    return client.get(f"/api/campaigns/{c['id']}").json()


@pytest.fixture
def founder_sending(client):
    """Turn founder sending on with a fake SMTP server; restore everything afterwards."""
    sent = []

    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self): pass
        def login(self, *a): pass
        def send_message(self, msg): sent.append(msg)

    old = smtplib.SMTP
    smtplib.SMTP = FakeSMTP
    client.put("/api/settings", json={"founder_sending": "on", "send_mode": "send", "smtp_host": "smtp.example.test",
                                      "smtp_user": "me@example.test", "smtp_pass": "x", "daily_limit": "1"})
    yield sent
    smtplib.SMTP = old
    client.put("/api/settings", json={"founder_sending": "off", "send_mode": "dry", "daily_limit": "20"})


def test_bulk_drafts_and_follow_ups_pass_the_same_checks(client, confirmed):
    pids = [p["person_id"] for p in people(client)[:3]]
    c = new_campaign(client, pids)
    assert c["stats"]["founders"] == 3 and c["stats"]["written"] == 3
    for m in c["members"]:
        assert [x["step"] for x in m["messages"]] == [0, 1, 2]
        for x in m["messages"]:
            assert x["body"] and x["ok"], (x["step"], x["errors"])
        assert m["messages"][1]["subject"].startswith("re: ")
    r = client.post(f"/api/campaigns/{c['id']}/approve").json()
    assert r == {"approved": 9, "held_back": 0}


def test_nothing_goes_out_unapproved_and_follow_ups_wait_for_the_first_email(client, confirmed):
    pid = people(client)[3]["person_id"]
    c = new_campaign(client, [pid])
    assert client.post(f"/api/campaigns/{c['id']}/send-due").json()["results"] == []      # all pending
    client.post(f"/api/campaigns/{c['id']}/approve")
    r = client.post(f"/api/campaigns/{c['id']}/send-due").json()
    assert not r["live"] and [x["result"] for x in r["results"]] == ["exported"]           # step 0 only, as .eml
    again = client.post(f"/api/campaigns/{c['id']}/send-due").json()["results"]
    assert again == []                                                                      # step 1 not due yet
    m0 = client.get(f"/api/campaigns/{c['id']}").json()["members"][0]["messages"][0]
    client.post(f"/api/campaigns/messages/{m0['id']}/mark-sent")
    with db.tx() as con:
        later = campaigns._now() + timedelta(days=5)
        res = campaigns.send_due(con, c["id"], now=later)["results"]
    assert [(x["step"], x["result"]) for x in res] == [(1, "exported")]
    row = next(r for r in client.get("/api/outreach").json()["rows"] if r["id"] == pid)
    assert row["contacted"]                                                                 # mark-sent counts


def test_a_reply_stops_the_rest(client, confirmed):
    pid = people(client)[4]["person_id"]
    c = new_campaign(client, [pid])
    client.post(f"/api/campaigns/{c['id']}/approve")
    client.post(f"/api/outreach/{pid}/events", json={"kind": "replied"})
    client.post(f"/api/campaigns/{c['id']}/send-due")
    m = client.get(f"/api/campaigns/{c['id']}").json()["members"][0]
    assert m["stopped"] == "replied" and {x["status"] for x in m["messages"]} == {"stopped"}


def test_founder_sending_is_off_by_default_and_never_online(client, confirmed, monkeypatch):
    ok, why = delivery.founder_sending_ready()
    assert not ok and "off" in why
    monkeypatch.setattr(delivery.config, "PUBLIC_MODE", True)
    with pytest.raises(ValueError):
        delivery.save_settings({"founder_sending": "on"})


def test_the_guard_only_lets_the_looked_up_address_through(client, confirmed, founder_sending):
    msg = delivery.founder_message("a question", "hi", "someone-else@example.com")
    with pytest.raises(delivery.SendGuardError):
        delivery.send_to_founder(msg, "akhil@emergent.sh")
    assert founder_sending == []


def test_live_send_goes_to_published_addresses_threaded_with_opt_out_and_a_daily_limit(client, confirmed, founder_sending):
    hn = [p for p in people(client) if p["contact"]["label"] == "published_for_applicants"][:2]
    assert len(hn) == 2
    c = new_campaign(client, [p["person_id"] for p in hn], steps=(0, 3))
    client.post(f"/api/campaigns/{c['id']}/approve")
    r = client.post(f"/api/campaigns/{c['id']}/send-due").json()
    assert r["live"]
    assert [x["result"] for x in r["results"]] == ["sent", "waiting"]                     # daily limit is 1
    assert "daily limit" in r["results"][1]["detail"]
    msg = founder_sending[0]
    member = next(m for m in client.get(f"/api/campaigns/{c['id']}").json()["members"] if m["messages"][0]["status"] == "sent")
    assert msg["To"] == member["contact"]["compose_to"]
    assert delivery.OPT_OUT in msg.get_content() and msg["List-Unsubscribe"]
    # the follow-up threads under the first email
    client.put("/api/settings", json={"daily_limit": "5"})
    with db.tx() as con:
        campaigns.send_due(con, c["id"], now=campaigns._now() + timedelta(days=4))
    follow = [m for m in founder_sending if m["In-Reply-To"]]
    assert follow and follow[0]["In-Reply-To"] == msg["Message-ID"] and follow[0]["Subject"].startswith("re: ")

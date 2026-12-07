"""End to end on the real sample: confirmed profile -> ranked founder -> draft -> edit -> .eml -> tracker."""


def _people(client):
    return client.get("/api/people").json()["people"]


def test_full_journey_without_a_model(client, confirmed):
    assert client.get("/api/health").json()["llm"] is False
    target = next(p for p in _people(client) if p["company"] == "Bolna AI")
    contacted_before = client.get("/api/outreach").json()["stats"]["founders_contacted"]
    d = client.post("/api/drafts", json={"person_id": target["person_id"]}).json()
    cur = d["current"]
    assert cur["origin"] == "template" and cur["report"]["ok"], cur["report"]
    assert any(c["side"] == "them" and c["url"] for c in cur["claims"])

    edited = cur["body"].replace("would a short call next week be useful?", "open to a short chat about it?")
    saved = client.put(f"/api/drafts/{d['id']}", json={"subject": cur["subject"], "body": edited}).json()
    assert saved["saved"] and saved["current"]["origin"] == "user_edit"

    sent = client.post(f"/api/drafts/{d['id']}/send").json()
    assert sent["kind"] == "previewed" and sent["eml_path"].endswith(".eml")

    rows = client.get("/api/outreach").json()
    row = next(r for r in rows["rows"] if r["id"] == target["person_id"])
    assert row["status"] == "previewed"
    assert rows["stats"]["founders_contacted"] == contacted_before          # a preview is not contact

    client.post(f"/api/drafts/{d['id']}/mark-sent", json={"kind": "marked_sent", "detail": "sent from gmail"})
    row = next(r for r in client.get("/api/outreach").json()["rows"] if r["id"] == target["person_id"])
    assert row["status"] == "marked_sent" and row["follow_up_due"]
    client.post(f"/api/outreach/{target['person_id']}/events", json={"kind": "replied", "detail": "said yes"})
    row = next(r for r in client.get("/api/outreach").json()["rows"] if r["id"] == target["person_id"])
    assert row["status"] == "replied"
    csv = client.get("/api/outreach.csv").text
    assert "Bolna AI" in csv and "replied" in csv


def test_an_edit_that_breaks_a_rule_blocks_the_test_email(client, confirmed):
    target = _people(client)[0]
    d = client.post("/api/drafts", json={"person_id": target["person_id"]}).json()
    bad = d["current"]["body"].replace("hi ", "Hi ", 1)
    client.put(f"/api/drafts/{d['id']}", json={"subject": d["current"]["subject"], "body": bad})
    r = client.post(f"/api/drafts/{d['id']}/send")
    assert r.status_code == 422


def test_editing_one_draft_leaves_every_other_draft_unchanged(client, confirmed):
    people = _people(client)[:4]
    ids = [client.post("/api/drafts", json={"person_id": p["person_id"]}).json()["id"] for p in people]
    first = client.get(f"/api/drafts/{ids[0]}").json()["current"]
    before = {i: client.get(f"/api/drafts/{i}").json()["current"]["body_hash"] for i in ids[1:]}
    res = client.put(f"/api/drafts/{ids[0]}", json={"subject": first["subject"], "body": first["body"] + "\n"}).json()
    after = {i: client.get(f"/api/drafts/{i}").json()["current"]["body_hash"] for i in ids[1:]}
    assert res["isolation"]["unchanged"] is True and res["isolation"]["checked"] >= 3
    assert before == after


def test_follow_up_clock_and_self_tests():
    from datetime import datetime, timedelta
    from app.outreach import status_for
    t0 = datetime(2026, 12, 1, 10, 0)
    ev = [{"id": 1, "kind": "test_sent", "at": t0.isoformat()},
          {"id": 2, "kind": "marked_sent", "at": (t0 + timedelta(hours=1)).isoformat()}]
    assert status_for(ev[:1], now=t0)["contacted"] is False
    assert status_for(ev, now=t0 + timedelta(days=2))["status"] == "marked_sent"
    assert status_for(ev, now=t0 + timedelta(days=6))["status"] == "follow_up_due"
    ev.append({"id": 3, "kind": "bounced", "at": (t0 + timedelta(days=3)).isoformat()})
    assert status_for(ev, now=t0 + timedelta(days=6))["status"] == "bounced"


def test_voice_rule_is_suggested_after_three_edits_and_waits_for_me(client, confirmed):
    # three drafts that end with the same closing question, and I delete it every time
    people = [p for p in _people(client)[8:] if p["person_id"] % 3 == 0][:3]
    for p in people:
        d = client.post("/api/drafts", json={"person_id": p["person_id"]}).json()
        body = d["current"]["body"]
        close = next(l for l in body.splitlines() if l.endswith("?") and l.startswith(("would", "is this", "open to")))
        client.put(f"/api/drafts/{d['id']}", json={"subject": d["current"]["subject"],
                                                    "body": body.replace(close, "thanks.")})
    sugg = [s for s in client.get("/api/voice").json()["suggestions"] if s["status"] == "pending"]
    assert sugg, "three similar edits should produce a pending suggestion"
    assert all(s["value"] not in client.get("/api/voice").json()["voice"]["banned_phrases"] for s in sugg)

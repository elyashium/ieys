"""The chat bot runs the same flow as the web app, and its channels refuse anything unsigned or unknown."""
import base64
import hashlib
import hmac

from conftest import DEMO_CV


def say(client, text):
    return "\n".join(client.post("/api/chat", json={"text": text}).json()["replies"])


def test_whole_flow_by_chat(client):
    client.delete("/api/chat")
    assert "paste your cv" in say(client, "hi").lower()
    read = say(client, DEMO_CV)
    assert "worked on SKYDRA" in read and "reply *yes*" in read          # team project is not claimed as solo work
    assert "1/3" in say(client, "yes")
    say(client, "grew up in Delhi, studying in Greater Noida")
    say(client, "drones and voice agents")
    assert "saved as profile" in say(client, "a small team building agents")

    top = say(client, "matches")
    assert "*1." in top and "/100" in top
    assert "why them" in say(client, "1")
    draft = say(client, "draft 1")
    assert "*subject:*" in draft and "passes all checks" in draft and "never email the founder" in draft

    bad = say(client, "edit hi there — this has a dash and Capitals")
    assert "✗" in bad and "blocked" in bad
    assert "not sent" in say(client, "send")                              # the failing revision cannot go out

    did = client.get("/api/drafts").json()["drafts"][0]["id"]
    revs = client.get(f"/api/drafts/{did}").json()["revisions"]        # the edit landed on the draft the web app shows
    original = next(r for r in revs if r["origin"] == "template")
    assert "✓" in say(client, "edit " + original["body"])


def test_send_is_the_guarded_test_send_and_sent_starts_follow_up(client):
    say(client, "matches")
    say(client, "draft 2")
    sent = say(client, "send")
    assert "dry mode" in sent and "nothing left this machine" in sent
    assert "follow-up in 5 days" in say(client, "sent")
    assert "contacted 1" in say(client, "status") or "contacted" in say(client, "status")


def test_unknown_text_gets_help_not_a_guess(client):
    assert "help" in say(client, "what's the weather")


# --- channels ---------------------------------------------------------------------------------------------------
def _twilio_sig(token, url, params):
    payload = url + "".join(k + params[k] for k in sorted(params))
    return base64.b64encode(hmac.new(token.encode(), payload.encode(), hashlib.sha1).digest()).decode()


def test_twilio_is_off_without_a_token(client, monkeypatch):
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    assert client.post("/webhooks/twilio", data={"From": "+911", "Body": "hi"}).status_code == 503


def test_twilio_rejects_a_bad_signature(client, monkeypatch):
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "secret")
    monkeypatch.setenv("CHAT_ALLOWED_SENDERS", "+91 99999 00000")
    r = client.post("/webhooks/twilio", data={"From": "+919999900000", "Body": "hi"},
                    headers={"X-Twilio-Signature": "forged"})
    assert r.status_code == 403


def test_twilio_answers_only_allowed_senders(client, monkeypatch):
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "secret")
    monkeypatch.setenv("CHAT_ALLOWED_SENDERS", "+91 99999 00000")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://example.test")
    url = "https://example.test/webhooks/twilio"
    for sender, expect_reply in (("whatsapp:+919999900000", True), ("+15550001111", False)):
        params = {"From": sender, "Body": "help"}
        r = client.post("/webhooks/twilio", data=params, headers={"X-Twilio-Signature": _twilio_sig("secret", url, params)})
        assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
        assert ("<Message>" in r.text) is expect_reply


def test_whatsapp_cloud_verify_and_signature(client, monkeypatch):
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "v")
    ok = client.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "v", "hub.challenge": "42"})
    assert ok.text == "42"
    assert client.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "x"}).status_code == 403
    for k in ("WHATSAPP_APP_SECRET", "WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID"):
        monkeypatch.setenv(k, "s")
    assert client.post("/webhooks/whatsapp", json={"entry": []}, headers={"X-Hub-Signature-256": "sha256=0"}).status_code == 403


def test_chat_finds_by_name_filters_and_returns_cards(client):
    r = client.post("/api/chat", json={"text": "matches in bengaluru"}).json()
    card = r["cards"][0]
    assert card["type"] == "matches" and card["items"] and "Bengaluru" in card["filter"]
    assert all("bengaluru" in (i["city"] or "").lower() for i in card["items"])
    assert "draft 1" in r["chips"]

    first = card["items"][0]
    by_name = client.post("/api/chat", json={"text": f"about {first['company']}"}).json()["cards"][0]
    assert by_name["type"] == "founder" and by_name["company"] == first["company"] and by_name["n"] == 1

    brief = client.post("/api/chat", json={"text": "research"}).json()["cards"][0]
    assert brief["type"] == "brief" and brief["company"] == first["company"] and brief["product"]

    d = client.post("/api/chat", json={"text": f"draft {first['name'].split()[0]}"}).json()
    draft = next(c for c in d["cards"] if c)
    assert draft["type"] == "draft" and draft["name"] == first["name"] and draft["subject"] and draft["body"]
    assert "rewrite" in d["chips"]
    assert any(c and c["type"] == "sms_only" for c in d["cards"])          # the text-only instructions, hidden on the web

    me = client.post("/api/chat", json={"text": "what do you know about me"}).json()["cards"][0]
    assert me["type"] == "me" and any(g["label"] == "built" for g in me["groups"])
    assert client.post("/api/chat", json={"text": "status"}).json()["cards"][0]["type"] == "status"

    hist = client.get("/api/chat").json()["messages"]                   # cards survive a reload
    assert any(m.get("card") and m["card"]["type"] == "brief" for m in hist)
    assert all(m["card"] is None or m["card"].get("type") for m in hist)       # plain replies carry no card


def test_chat_never_guesses_a_name(client):
    assert "couldn't find" in say(client, "draft zzqx nobody")
    assert "didn't get that" in say(client, "blorp")                     # no model in tests: honest fallback


def test_a_drones_query_returns_drone_companies_not_all_robotics(client, confirmed):
    r = client.post("/api/chat", json={"text": "matches drones"}).json()
    card = next(c for c in r["cards"] if c and c["type"] == "matches")
    assert card["items"] and all("drone" in (it.get("why", "") + it["company"]).lower() or it["company"] in
                                 ("Kalam Labs", "FlytBase", "Garuda Aerospace") for it in card["items"])


def test_send_finds_a_draft_written_outside_the_chat(client, confirmed):
    pid = client.get("/api/people").json()["people"][-1]["person_id"]
    assert client.post("/api/drafts", json={"person_id": pid}).status_code == 200    # written on the founder page
    client.delete("/api/chat")                                                         # the chat never opened it
    sent = say(client, "send")
    assert "nothing to send" not in sent and "no draft yet" not in sent

"""Research keeps only cited points, offers must quote your own fact, and the proof sentence is never model text."""
import pytest

from app import delivery, drafting, research, social

SNIPS = [{"id": "S1", "url": "https://x.test", "kind": "their site", "text": "we ship voice agents for indian calls"}]
MINE = [{"id": "M1", "fact_id": 7, "kind": "project", "phrasing": "i built nerv, an ai mock-interview platform",
         "text": "I built NERV: AI mock-interview platform with realtime voice", "url": "https://nerv.test"}]


def test_uncited_points_and_ungrounded_offers_are_dropped():
    brief = {"product": "p", "customers": "c",
             "signals": [{"point": "ships voice agents", "source": "S1"}, {"point": "raised 10m", "source": "S9"}],
             "challenges": [{"point": "code switching", "source": "nowhere"}],
             "offers": [{"offer": "a latency eval harness", "because": "built a realtime voice mock-interview platform", "my_fact": "M1"},
                        {"offer": "rebuild their stack", "because": "i am great", "my_fact": "M1"},
                        {"offer": "anything", "because": "realtime voice", "my_fact": "M7"}]}
    out, dropped = research._check(brief, SNIPS, MINE)
    assert [s["point"] for s in out["signals"]] == ["ships voice agents"]
    assert out["challenges"] == []
    assert [o["offer"] for o in out["offers"]] == ["a latency eval harness"]
    assert len(dropped) == 4


def test_proof_sentence_comes_from_the_confirmed_project_not_the_model():
    claims = [{"id": "m7", "side": "me", "kind": "project", "phrasing": "i built nerv, an ai mock-interview platform", "url": "https://nerv.test"},
              {"id": "ro1", "side": "me", "kind": "offer", "phrasing": "a latency eval harness", "proof_id": "m7"}]
    assert drafting.proof_line(claims, "m999") == "i built nerv, an ai mock-interview platform (https://nerv.test)."
    assert drafting.normalize_style("Bolna — Ships Fast") == "bolna, ships fast"


def test_social_links_never_fetch_linkedin_or_x():
    found = social.classify_links(["linkedin.com/in/someone", "https://x.com/someone", "github.com/octo/repo", "me.dev"])
    assert found["github"] == ["octo"] and found["site"] == ["https://me.dev"] and len(found["skipped"]) == 2


def test_custom_send_only_reaches_my_own_addresses(monkeypatch):
    monkeypatch.setattr(delivery, "_settings", lambda: {"my_addresses": "me@a.test, me@b.test"})
    monkeypatch.setattr(delivery.config, "TEST_RECIPIENT", "")
    ok = delivery.build_message("s", "b", "Founder (Co)", to="me@b.test")
    delivery.guard(ok)
    bad = delivery.build_message("s", "b", "Founder (Co)", to="founder@startup.in")
    with pytest.raises(delivery.SendGuardError):
        delivery.guard(bad)

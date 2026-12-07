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


def test_offers_need_a_project_that_fits_not_a_job_title():
    """The two cases a reviewer caught: 'add unit tests' backed only by 'i worked at acme labs', and an
    OpenTelemetry guide for an observability company backed by an unrelated knowledge-graph project."""
    snips = [{"id": "S1", "url": "https://o.test", "kind": "their site",
              "text": "open source observability: traces, metrics and logs on opentelemetry"}]
    mine = [{"id": "M1", "fact_id": 1, "kind": "experience", "phrasing": "i worked at acme labs",
             "text": "Software Engineer at Acme Labs", "url": None},
            {"id": "M2", "fact_id": 2, "kind": "project", "phrasing": "i built scg, a symbiotic cognitive graph",
             "text": "I built SCG: a symbiotic cognitive knowledge graph for notes", "url": None}]
    brief = {"product": "p", "customers": "c", "signals": [], "challenges": [],
             "offers": [{"offer": "add unit tests to their sdk", "because": "software engineer at acme labs", "my_fact": "M1"},
                        {"offer": "a quick-start guide for opentelemetry sdks", "because": "symbiotic cognitive knowledge graph", "my_fact": "M2"}]}
    out, dropped = research._check(brief, snips, mine)
    assert out["offers"] == []
    assert any("job title" in d for d in dropped) and any("matches" in d for d in dropped)


def test_marketing_copy_never_becomes_the_opening_signal():
    brief = {"product": "p", "customers": "c", "challenges": [], "offers": [],
             "signals": [{"point": "90% faster emergency response for fortune500 teams", "source": "S1"},
                         {"point": "ships voice agents for indian calls", "source": "S1"}]}
    out, _ = research._check(brief, SNIPS, MINE)
    assert [s["point"] for s in out["signals"]] == ["ships voice agents for indian calls"]
    assert research.is_marketing("trusted by 200+ teams") and not research.is_marketing("an open source apm")


def test_a_sourced_draft_with_no_overlapping_project_is_labelled_thin():
    startup = {"themes_json": '["observability"]'}
    thin = drafting.link_strength([{"side": "me", "kind": "project", "text": "a knowledge graph for notes", "themes": []}], startup)
    strong = drafting.link_strength([{"side": "me", "kind": "project", "text": "an otel tracing demo", "themes": ["observability"]}], startup)
    assert thin["level"] == "thin" and "none of your projects" in thin["why"]
    assert strong["level"] == "strong"


def test_github_repos_merge_into_the_cv_project_not_beside_it():
    from app import profile, social
    cv = [profile._fact("project", {"name": "SCG", "details": "graph tool"}, 1, "projects", "SCG"),
          profile._fact("project", {"name": "voice agent", "url": "https://github.com/someone/va"}, 1, "projects", "voice agent")]
    gh = [profile._fact("project", {"name": "scg-engine", "repo": "https://github.com/someone/scg-engine"}, None, "github", "x", origin="github"),
          profile._fact("project", {"name": "va-bot", "repo": "https://github.com/someone/va.git"}, None, "github", "y", origin="github"),
          profile._fact("project", {"name": "voice cloner"}, None, "github", "z", origin="github")]
    out, _ = social.merge(cv, gh)
    names = [f["value"]["name"] for f in out if f["kind"] == "project"]
    assert names == ["SCG", "voice agent", "voice cloner"]      # same name start or same repo link: one project

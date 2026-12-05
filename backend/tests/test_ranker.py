def test_ranking_is_explained_and_sourced(client, confirmed):
    people = client.get("/api/people").json()["people"]
    assert len(people) >= 30
    assert people == sorted(people, key=lambda p: -p["score"])
    top = people[0]
    assert 1 <= len(top["reasons"]) <= 3
    assert sum(c["points"] for c in top["components"]) == top["score"] <= 100
    for reason in top["reasons"]:
        assert reason["evidence"], "every reason chip must open evidence"


def test_voice_company_is_matched_through_the_voice_project(client, confirmed):
    """Tuning regression (DECISIONS.md #7): Bolna used to be matched through an unrelated project."""
    bolna = next(p for p in client.get("/api/people").json()["people"] if p["company"] == "Bolna AI")
    skills = next(c for c in bolna["components"] if c["key"] == "skills_stack")
    assert "nerv" in skills["reason"]


def test_missing_facts_stay_unknown_and_earn_nothing(client, confirmed):
    people = client.get("/api/people").json()["people"]
    no_pay = [p for p in people if "pay" in p["unknowns"]]
    assert no_pay
    for p in no_pay:
        fit = next(c for c in p["components"] if c["key"] == "startup_fit")
        assert "pay above" not in fit["reason"]


def test_profile_view_separates_founder_and_company_facts(client, confirmed):
    pid = client.get("/api/people").json()["people"][0]["person_id"]
    v = client.get(f"/api/people/{pid}").json()
    assert all(f["about"] == "founder" for f in v["founder_facts"])
    assert all(f["about"] == "company" for f in v["company_facts"])
    assert all(f["source_url"] for f in v["company_facts"])

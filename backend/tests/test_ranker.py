def test_ranking_is_explained_and_sourced(client, confirmed):
    people = client.get("/api/people").json()["people"]
    assert len(people) >= 30
    assert people == sorted(people, key=lambda p: (p["outside_cities"], -p["score"]))   # your cities first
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


def test_skill_points_separate_founders_instead_of_saturating(client, confirmed):
    """Before the theme-coverage + stack split, 40 of 64 founders all sat at the 25-point cap."""
    people = client.get("/api/people").json()["people"]
    pts = [next(c for c in p["components"] if c["key"] == "skills_stack")["points"] for p in people]
    assert sum(1 for x in pts if x == 25) <= len(pts) // 10
    assert len(set(pts)) >= 10


def test_shared_stack_is_sourced_on_both_sides(client, confirmed):
    """Kalam Labs' job post names PX4/ArduPilot and ROS; SKYDRA used MAVLink and ROS."""
    kalam = next(p for p in client.get("/api/people").json()["people"] if p["company"] == "Kalam Labs")
    skills = next(c for c in kalam["components"] if c["key"] == "skills_stack")
    assert "flight control" in skills["detail"]["shared_stack"] and "ros" in skills["detail"]["shared_stack"]
    them = [e for e in skills["evidence"] if e["side"] == "them" and "mentions" in e["text"]]
    assert them and all(e["url"] and e["excerpt"] for e in them)
    assert any("skydra" in e["text"].lower() for e in skills["evidence"] if e["side"] == "me")


def test_rare_theme_outweighs_common_one(client, confirmed):
    """Covering 'drones and robotics' (few companies) beats covering only 'agents' (most of them)."""
    people = {p["company"]: p for p in client.get("/api/people").json()["people"]}
    theme = lambda c: next(x for x in people[c]["components"] if x["key"] == "skills_stack")["detail"]["theme_points"]  # noqa: E731
    assert theme("Kalam Labs") > theme("Lab0")


def test_stack_words_need_the_tool_spelling_on_company_pages():
    from app.vocab import tech_in, tech_of_skill
    assert "ros" not in tech_in("18% increase in ROs across our stores")       # repair orders, not ROS
    assert "ros" in tech_in("experience with ROS (Robot Operating System)")
    assert "react" not in tech_in("we react to incidents fast")
    assert tech_of_skill("react") == ["react"] and tech_of_skill("go") == ["go"]   # my CV, lowercased, still counts


def test_no_pay_floor_means_pay_is_never_a_reason():
    """A reviewer saw 'stated pay above my floor' without having set one: the profile used to default it to 25,000."""
    from app import matching, profile
    kernel = profile.compile_kernel([], {}, {"themes": [], "cities": []})
    assert kernel["preferences"]["pay_floor_month"] == 0
    assert matching.pay_monthly_inr("Backend Engineer: 20-40 lakh/yr (full-time)") == 166_666
    assert matching.pay_monthly_inr("Account Manager: $30k-$50k/yr") == 212_500
    assert matching.pay_monthly_inr("intern pay not stated") is None


def test_founders_outside_your_cities_rank_after_the_ones_inside(client, confirmed):
    people = client.get("/api/people").json()["people"]
    outside = [i for i, p in enumerate(people) if p["outside_cities"]]
    inside = [i for i, p in enumerate(people) if not p["outside_cities"]]
    assert outside and inside and max(inside) < min(outside)
    assert all(p["city"] not in ("Bengaluru", "New Delhi") for p in people if p["outside_cities"])

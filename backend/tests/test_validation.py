from app.validation import validate

KERNEL = {"name": "Ashish Singh", "phone": "", "portfolio": "https://ashishh.site"}
VOICE = {"lowercase": True, "max_words": 90, "min_questions": 1, "max_questions": 2, "no_dashes": True,
         "banned_phrases": ["passionate", "i came across"], "banned_subject_words": ["internship", "role"],
         "footer": ["{name}", "{portfolio}"]}
CLAIMS = [
    {"id": "t1", "side": "them", "kind": "product", "text": "Bolna AI: Voice AI to enable India's next billion",
     "phrasing": "bolna ai is building voice agents for indian calls", "url": "https://www.ycombinator.com/companies/bolna-ai"},
    {"id": "m1", "side": "me", "kind": "project", "text": "I built NERV: AI mock-interview platform",
     "phrasing": "i built nerv, an ai mock-interview platform", "url": "https://nerv-theta.vercel.app/"},
]
GOOD = ("hi maitreya,\n\nbolna ai is building voice agents for indian calls. how do you handle a caller switching "
        "languages mid sentence?\n\ni built nerv, an ai mock-interview platform (https://nerv-theta.vercel.app/).\n\n"
        "would a short call next week be useful?\n\nAshish Singh\nhttps://ashishh.site")


def v(body=GOOD, subject="a question about code switching on calls", entities=None):
    return validate(subject, body, CLAIMS, KERNEL, VOICE, entities or ["Bolna AI", "Composio", "NERV"])


def codes(rep):
    return {e["code"] for e in rep["errors"]}


def test_good_draft_passes():
    rep = v()
    assert rep["ok"], rep["errors"]
    assert all(s["supported"] for s in rep["sentences"])


def test_length_dash_case_banned_and_subject():
    assert "length" in codes(v(GOOD.replace("i built", " ".join(["word"] * 90) + " i built")))
    assert "dash" in codes(v(GOOD.replace("languages mid", "languages \u2014 mid")))
    assert "case" in codes(v(GOOD.replace("hi maitreya", "Hi Maitreya")))
    assert "banned" in codes(v(GOOD.replace("i built", "i am passionate and i built")))
    assert "subject" in codes(v(subject="internship application"))


def test_case_sensitive_urls_are_not_flagged_as_capitals():
    claims_url = "https://github.com/elyashium/SCG-Symbiotic-Cognitive-Graph"
    body = GOOD.replace("https://nerv-theta.vercel.app/", claims_url)
    CLAIMS[1]["url"] = claims_url
    try:
        assert "case" not in codes(v(body))
    finally:
        CLAIMS[1]["url"] = "https://nerv-theta.vercel.app/"


def test_invented_number_and_unsupported_entity_are_errors():
    assert "number" in codes(v(GOOD.replace("i built nerv", "i built nerv for 5000 users and")))
    assert "entity" in codes(v(GOOD.replace("i built nerv", "i used composio to build nerv")))


def test_question_rules_and_must_use_their_fact():
    assert "question" in codes(v(GOOD.replace("?", ".")))
    no_fact = GOOD.replace("bolna ai is building voice agents for indian calls.", "")
    assert "no_fact" in codes(v(no_fact))


def test_unsupported_claim_about_the_founder_is_highlighted():
    rep = v(GOOD.replace("i built nerv", "you personally built drones at tesla. i built nerv"))
    flagged = [s["text"] for s in rep["sentences"] if not s["supported"]]
    assert any("drones at tesla" in s for s in flagged)

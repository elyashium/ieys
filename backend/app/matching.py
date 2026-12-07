"""Rank founders for the confirmed profile with an explainable 100-point score.

Each component returns points, a one-line reason and the evidence on BOTH sides (my fact, their fact),
so the UI can open the source behind every reason chip. Missing data is reported as unknown and earns
nothing; it is never guessed. Weights live in config/weights.yaml.
"""
from __future__ import annotations

import math
import re
import sqlite3
from collections import Counter

from . import emailfind, config, db
from .vocab import norm, same_city, tech_in, tech_of_skill

THEME_LABEL = {"agents": "agents", "voice": "voice ai", "rag": "rag and retrieval", "knowledge-graph": "knowledge graphs",
               "evals": "evals", "vision": "computer vision", "robotics": "robotics", "drones": "drones",
               "infra": "infra", "observability": "observability", "devtools": "developer tools",
               "automation": "automation", "video": "video", "enterprise": "enterprise software", "llm": "llms",
               "research": "research"}
GENERIC = {"infra", "devtools"}
WORKED_ON = 0.85        # a team project I "worked on" is weaker proof than one I built
LISTED_ONLY = 0.7       # a tool I only list under skills is weaker proof than one a project used


def corpus(con: sqlite3.Connection) -> dict:
    """How many startups carry each theme and name each tool. Rare overlaps say more than common ones:
    sharing "drones" with 3 companies is a stronger signal than sharing "agents" with 35."""
    startups = db.rows(con, "SELECT id, themes_json FROM startups")
    themes = Counter(t for s in startups for t in set(db.unj(s["themes_json"])))
    tech = Counter(r["phrasing"] for r in db.rows(con, "SELECT DISTINCT startup_id, phrasing FROM facts WHERE kind='stack'"))
    return {"n": len(startups), "themes": themes, "tech": tech}


def theme_weight(t: str, cp: dict) -> float:
    w = math.log((cp["n"] + 1) / (cp["themes"].get(t, 0) + 1)) + 1
    return w * (0.5 if t in GENERIC else 1.0)


def tech_weight(t: str, cp: dict) -> float:
    """0..1: about 0.8 for a tool one company names, about 0.4 for one a sixth of them name."""
    return math.log((cp["n"] + 1) / (cp["tech"].get(t, 0) + 1)) / math.log(cp["n"] + 1)


def my_stack(me: list[dict]) -> dict[str, tuple[dict, float]]:
    """{tool: (my fact that shows it, strength)}. A project that used the tool beats a line in my skills."""
    out: dict[str, tuple[dict, float]] = {}
    for f in me:
        if f["kind"] == "project":
            v = db.unj(f.get("value_json"), {}) or {}
            text = " ".join([v.get("name", ""), v.get("summary", ""), " ".join(v.get("details") or []), f["text"]])
            terms = set(tech_in(text, strict=False)) | {t for item in v.get("stack") or [] for t in tech_of_skill(item)}
            strength = WORKED_ON if v.get("role") == "worked on" else 1.0
            for t in terms:
                if t not in out or out[t][1] < strength:
                    out[t] = (f, strength)
        elif f["kind"] == "skill":
            for t in tech_of_skill(f.get("phrasing") or ""):
                out.setdefault(t, (f, LISTED_ONLY))
    return out


def _me(f: dict) -> dict:
    return {"side": "me", "fact_id": f["id"], "text": f["text"], "source": f.get("source_ref") or "", "url": f.get("source_url")}


def _them(f: dict) -> dict:
    return {"side": "them", "fact_id": f["id"], "text": f["text"], "url": f.get("source_url"), "excerpt": f.get("excerpt")}


def profile_facts(con: sqlite3.Connection, pv_id: int) -> list[dict]:
    return db.rows(con, "SELECT * FROM facts WHERE profile_version_id=?", pv_id)


def compose_address(con: sqlite3.Connection, person_id: int, cand: dict) -> str | None:
    """The full address to put in the user's own mail draft. The committed data masks guessed addresses
    (l******@lab0.ai), so rebuild it from the founder's name and the stored pattern, and use it only if
    it masks back to exactly the stored value. Anything we cannot rebuild stays None."""
    addr = cand.get("address") or ""
    if "@" not in addr:
        return None
    if "*" not in addr:
        return addr
    person = db.rows(con, "SELECT name FROM people WHERE id=?", person_id)
    if not person or not cand.get("pattern"):
        return None
    local = emailfind.apply_pattern(cand["pattern"], person[0]["name"])
    if not local:
        return None
    full = f"{local}@{addr.split('@', 1)[1]}"
    return full if emailfind.mask(full) == addr else None


def best_contact(con: sqlite3.Connection, person_id: int) -> dict:
    rows = db.rows(con, """SELECT c.*, k.status, k.reason, k.provider, k.catch_all FROM email_candidates c
                           LEFT JOIN email_checks k ON k.candidate_id=c.id WHERE c.person_id=?""", person_id)
    order = {"verified": 0, "catch_all": 1, "unknown": 2, "not_checked": 3, "invalid": 4, None: 5}
    rows.sort(key=lambda r: (r["method"] != "published_for_applicants", order.get(r["status"], 5), r["method"] != "published_named"))
    if not rows:
        return {"label": "none", "status": None, "method": None}
    b = rows[0]
    if b["method"] == "published_for_applicants":      # they asked applicants to write here: the best route there is
        label = "published_for_applicants"
    elif b["status"] == "verified":
        label = "verified"
    elif b["method"] == "published_named":
        label = "published_named"
    elif b["status"] == "catch_all":
        label = "catch_all"
    elif b["status"] == "invalid":
        label = "invalid"
    elif b["method"] == "pattern_supported":
        label = "pattern_supported"
    else:
        label = b["status"] or "pattern_guess"
    return {"label": label, "status": b["status"], "method": b["method"], "address": b["address"],
            "compose_to": compose_address(con, person_id, b), "address_public": b["address_public"], "reason": b["reason"], "provider": b["provider"],
            "candidates": rows}


def score_person(con: sqlite3.Connection, person: dict, startup: dict, me: list[dict], kernel: dict, w: dict,
                 cp: dict | None = None) -> dict:
    W = w["components"]
    them_p = db.rows(con, "SELECT * FROM facts WHERE person_id=?", person["id"])
    them_s = db.rows(con, "SELECT * FROM facts WHERE startup_id=?", startup["id"])
    product = next((f for f in them_s if f["kind"] == "product"), None)
    s_themes = set(db.unj(startup["themes_json"]))
    prefs = kernel.get("preferences", {})
    comps, unknowns = [], []

    # 1. skills and product stack, in two parts.
    #    themes: how much of what the company does my projects cover, rare themes weighted up and
    #            generic ones (infra, devtools) down. For each theme take the project that shares the
    #            MOST themes with this company, not the first one in my list.
    #    stack:  tools named on their own pages or job posts that my projects (or, weaker, my skills) use.
    cp = cp or corpus(con)
    S = w.get("skills_split", {"themes": 15, "stack": 10})
    projects = [f for f in me if f["kind"] == "project"]
    comp_themes = sorted(s_themes - {"llm"}, key=lambda t: -theme_weight(t, cp))
    hits = []
    for t in comp_themes:
        cands = [p for p in projects if t in db.unj(p.get("themes_json"))]
        if cands:
            best = max(cands, key=lambda p: (len(s_themes & set(db.unj(p.get("themes_json")))),
                                             (db.unj(p["value_json"], {}) or {}).get("role") != "worked on", -p["id"]))
            role = (db.unj(best["value_json"], {}) or {}).get("role")
            hits.append((t, best, WORKED_ON if role == "worked on" else 1.0))
    total_w = sum(theme_weight(t, cp) for t in comp_themes)
    floor = 2 * theme_weight("agents", cp)          # one matched theme out of one is not a full match
    coverage = sum(theme_weight(t, cp) * k for t, _, k in hits) / max(total_w, floor) if hits and product else 0.0
    theme_pts = round(S["themes"] * min(1.0, coverage))

    mine_stack = cp["mine"] if "mine" in cp else my_stack(me)       # rank() computes it once for everyone
    their_stack = {f["phrasing"]: f for f in them_s if f["kind"] == "stack"}
    shared_tech = sorted(set(mine_stack) & set(their_stack),
                         key=lambda t: (-tech_weight(t, cp) * mine_stack[t][1], t))
    stack_strength = sum(tech_weight(t, cp) * mine_stack[t][1] for t in shared_tech)
    stack_pts = round(S["stack"] * min(1.0, stack_strength / 1.6))

    pts = min(W["skills_stack"], theme_pts + stack_pts)
    if pts:
        parts, ev = [], []
        if theme_pts:
            names = ", ".join(dict.fromkeys(db.unj(h[1]["value_json"], {}).get("name", "a project").lower() for h in hits[:2]))
            parts.append(f"{' and '.join(THEME_LABEL[h[0]] for h in hits[:2])}: your {names}")
            ev += [_me(h[1]) for h in hits[:2]] + [_them(product)]
        if stack_pts:
            parts.append(f"same stack: {', '.join(shared_tech[:3])}")
            seen = {e["fact_id"] for e in ev if e["side"] == "me"}
            for t in shared_tech[:2]:
                f = mine_stack[t][0]
                if f["id"] not in seen:
                    seen.add(f["id"])
                    ev.append(_me(f))
                ev.append(_them(their_stack[t]))
        comps.append({"key": "skills_stack", "points": pts, "max": W["skills_stack"], "reason": "; ".join(parts),
                      "evidence": ev, "detail": {"themes_covered": [h[0] for h in hits], "themes": comp_themes,
                                                 "theme_points": theme_pts, "shared_stack": shared_tech,
                                                 "stack_points": stack_pts}})
    else:
        comps.append({"key": "skills_stack", "points": 0, "max": W["skills_stack"], "reason": "", "evidence": []})

    # 2. shared company or organisation
    mine = {norm(x.get("company", "")): f for f in me if f["kind"] == "experience"
            for x in [db.unj(f.get("value_json") or "{}", {})]}
    shared = [(f, mine[norm(c)]) for f in them_p if f["kind"] == "past_company"
              for c in [f["phrasing"] or ""] if norm(c) in mine and norm(c)]
    if shared:
        comps.append({"key": "shared_org", "points": W["shared_org"], "max": W["shared_org"],
                      "reason": f"you both worked at {shared[0][0]['phrasing']}",
                      "evidence": [_me(shared[0][1]), _them(shared[0][0])]})
    else:
        comps.append({"key": "shared_org", "points": 0, "max": W["shared_org"], "reason": "", "evidence": []})

    # 3. startup fit: would I want to work here?
    F = w["startup_fit"]
    fit, fit_notes, fit_ev = 0, [], []
    pref_themes = set(prefs.get("themes") or []) or set(kernel.get("interests") or [])
    sec = sorted(pref_themes & s_themes)
    if sec:
        fit += F["sector"]
        fit_notes.append(f"works on {', '.join(THEME_LABEL.get(t, t) for t in sec[:2])}")
        if product:
            fit_ev.append(_them(product))
    if startup["team_size"] is None:
        unknowns.append("team size")
    elif startup["team_size"] <= prefs.get("max_team_size", 50):
        fit += F["team_size"]
        fit_notes.append(f"team of {startup['team_size']}")
        ts = next((f for f in them_s if f["kind"] == "team_size"), None)
        if ts:
            fit_ev.append(_them(ts))
    cities = prefs.get("cities") or []
    in_city = bool(startup["city"] and any(same_city(startup["city"], c) for c in cities))
    remote = bool(startup["remote_signal"] and prefs.get("remote_ok", True))
    if in_city:
        fit += F["location"]
        fit_notes.append(f"in {startup['city']}")
    elif remote:
        fit += F["location"]
        fit_notes.append("remote roles listed")
    elif not startup["city"]:
        unknowns.append("location")
    # you picked cities and this one is elsewhere: it ranks after every founder where you want to be
    outside = bool(cities and startup["city"] and not in_city and not remote)
    floor = int(prefs.get("pay_floor_month") or 0)
    if floor:                                   # no floor set means pay is not part of your match at all
        monthly = pay_monthly_inr(startup.get("pay_signal") or "")
        if monthly is None:
            unknowns.append("pay")
        elif monthly >= floor:
            fit += F["pay"]
            fit_notes.append(f"stated pay above your ₹{floor:,}/month floor (full-time post)")
            pf = next((f for f in them_s if f["kind"] == "pay"), None)
            if pf:
                fit_ev.append(_them(pf))
    comps.append({"key": "startup_fit", "points": fit, "max": W["startup_fit"],
                  "reason": "; ".join(fit_notes), "evidence": fit_ev})

    # 4. shared school or place
    E = w["education_place"]
    my_schools = {norm(x): f for f in me if f["kind"] == "education" for x in [f["phrasing"] or ""] if x}
    their_schools = [(f, norm(f["phrasing"] or "")) for f in them_p if f["kind"] == "education"]
    school = next(((f, my_schools[s]) for f, s in their_schools if s in my_schools), None)
    places = [f for f in me if f["kind"] == "place"]
    place = next((p for p in places if startup["city"] and same_city(startup["city"], p["phrasing"] or "")), None)
    if school:
        comps.append({"key": "education_place", "points": E["same_school"], "max": W["education_place"],
                      "reason": f"you both studied at {school[0]['phrasing']}", "evidence": [_me(school[1]), _them(school[0])]})
    elif place:
        comps.append({"key": "education_place", "points": E["same_city"], "max": W["education_place"],
                      "reason": f"they are in {startup['city']}, where you are", "evidence": [_me(place)]})
    else:
        if not their_schools:
            unknowns.append("founder education")
        comps.append({"key": "education_place", "points": 0, "max": W["education_place"], "reason": "", "evidence": []})

    # 5. interests: what I said I care about meets what they build
    # only what I said I care about (answers); project evidence is already counted in skills_stack
    # what you said (answers) and what you picked ("what do you want to work on?") both count; rare themes weigh more,
    # so a company in the one niche you asked for beats one that only shares generic infra
    ints = [f for f in me if f["kind"] == "interest" and (f.get("source_ref") or "").startswith("answer")]
    ihits = [f for f in ints if (f["phrasing"] or "") in s_themes and f["phrasing"] not in GENERIC | {"llm"}]
    picked = sorted((set(prefs.get("themes") or []) & s_themes) - {"llm"} - {f["phrasing"] for f in ihits},
                    key=lambda t: -theme_weight(t, cp))
    said = [f["phrasing"] for f in ihits] + picked
    if said:
        wanted = (set(prefs.get("themes") or []) | {f["phrasing"] for f in ints}) - {"llm"}
        top = max(theme_weight(t, cp) for t in wanted | set(said))         # your rarest wish scores in full
        strength = sum(theme_weight(t, cp) * (1.0 if t in {f["phrasing"] for f in ihits} else 0.7) for t in said[:2]) / (1.4 * top)
        comps.append({"key": "interests", "points": max(1, round(W["interests"] * min(1.0, strength))), "max": W["interests"],
                      "reason": f"you asked for {' and '.join(THEME_LABEL.get(t, t) for t in said[:2])}",
                      "evidence": [_me(f) for f in ihits[:2]] + ([_them(product)] if product else [])})
    else:
        comps.append({"key": "interests", "points": 0, "max": W["interests"], "reason": "", "evidence": []})

    # 6. reachability
    contact = best_contact(con, person["id"])
    rpts = w["reachability"].get(contact["label"], 0)
    comps.append({"key": "reachability", "points": rpts, "max": W["reachability"],
                  "reason": {"verified": "address verified", "published_named": "address published by the company",
                             "published_for_applicants": "address they published for applicants (HN job post)",
                             "catch_all": "catch-all domain, address unproven", "pattern_supported": "address from the company's pattern",
                             "unknown": "address could not be checked", "invalid": "guessed addresses rejected",
                             "none": "no contact route"}.get(contact["label"], contact["label"]),
                  "evidence": []})

    total = sum(c["points"] for c in comps)
    reasons = sorted([c for c in comps if c["points"] > 0 and c["reason"] and c["key"] != "reachability"],
                     key=lambda c: -c["points"])[:3]
    P = w["planner"]
    company_facts = sum(1 for f in them_s if f["kind"] == "product")
    if company_facts < P["min_company_facts"]:
        depth, why = "skip", "no sourced company fact to write about"
    elif total < P["skip_below_score"]:
        depth, why = "skip", f"score {total} below {P['skip_below_score']}: too little in common to personalise"
    elif total >= P["full_draft_min_score"]:
        depth, why = "full", f"score {total}: strong, well sourced match"
    else:
        depth, why = "light", f"score {total}: template draft, no model time spent"
    return {"person_id": person["id"], "score": total, "components": comps, "reasons": reasons,
            "unknowns": unknowns, "contact": {k: v for k, v in contact.items() if k != "candidates"},
            "plan": {"depth": depth, "why": why}, "outside_cities": outside}


def pay_monthly_inr(signal: str) -> int | None:
    """The low end of a stated full-time salary, per month in rupees: '20-40 lakh/yr' -> 166,666; '$30k-$50k/yr' -> ~2.1 lakh.
    None when no figure is stated. Dollars use a fixed, rounded rate; this only decides 'at or above your floor'."""
    s = signal.lower().replace(",", "")
    if m := re.search(r"(\d+(?:\.\d+)?)\s*(?:-\s*\d+(?:\.\d+)?\s*)?(lakh|lpa|l\b)", s):
        return int(float(m.group(1)) * 100_000 / 12)
    if m := re.search(r"\$\s*(\d+(?:\.\d+)?)\s*k", s):
        return int(float(m.group(1)) * 1000 * 85 / 12)
    if m := re.search(r"₹\s*(\d+)\s*(?:/\s*mo|per month|/month)", s):
        return int(m.group(1))
    return None


def rank(con: sqlite3.Connection, pv_id: int, kernel: dict) -> list[dict]:
    w = config.weights()
    me = profile_facts(con, pv_id)
    people = db.rows(con, """SELECT p.*, s.id AS sid FROM people p JOIN startups s ON s.id=p.startup_id
                            WHERE p.confirmed=1""")
    startups = {s["id"]: s for s in db.rows(con, "SELECT * FROM startups")}
    cp = corpus(con) | {"mine": my_stack(me)}
    out = []
    for p in people:
        s = startups[p["sid"]]
        r = score_person(con, p, s, me, kernel, w, cp)
        r.update({"name": p["name"], "role": p["role"], "is_founder": bool(p["is_founder"]), "company": s["name"], "startup_id": s["id"], "city": s["city"],
                  "one_liner": s["one_liner"], "themes": db.unj(s["themes_json"]), "team_size": s["team_size"]})
        out.append(r)
    out.sort(key=lambda r: (r["outside_cities"], -r["score"], r["company"], r["name"]))
    for i, r in enumerate(out, 1):
        r["rank"] = i
    return out

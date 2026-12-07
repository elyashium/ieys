"""Step 3 of sourcing: build data/seed.db from committed inputs only. No network.

Inputs:  data/startups.csv          reviewed list + my editorial columns
         data/founders_manual.csv   founders for the non-YC leads (must be confirmed on their own site)
         data/sources.json          what each public page said, from fetch_sources.py
         data/email_study.json      (optional) results of email_study.py, addresses masked
         data/hn_leads.json         (optional) HN "Who is hiring?" posts with a published address, from hn_hiring.py
Output:  data/seed.db               rebuilt from scratch every run, so two runs give identical rows

Usage: python backend/scripts/seed_startups.py
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import db  # noqa: E402
from app.config import DATA, SEED_DB  # noqa: E402
from app.vocab import TECH, tech_in, tech_of_skill  # noqa: E402
from app.emailfind import ROLE  # noqa: E402

INTERN_FLOOR_RS_MONTH = 25_000
MAX_STACK_FACTS = 12
# Reviewed by hand after the first build: words the bio regex catches that are not employers.
NOT_EMPLOYERS = {"The", "A", "An", "I", "He", "She", "HFT", "Google Scholar"}

SCHOOLS = r"(IIT[ -]?(?:Bombay|Delhi|Madras|Kanpur|Kharagpur|Roorkee|Guwahati|Hyderabad|BHU|\w+)|IIIT[ -]?\w+|BITS Pilani|IIM[ -]?\w+|IISc|NIT \w+|Plaksha University|Georgia Tech|Harvard|Duke|Stanford|CMU|Carnegie Mellon|Claremont McKenna(?: College)?|KAIST|MIT\b|University of [A-Z]\w+(?: [A-Z]\w+)?)"
PAST = r"(?:ex[- ]|Ex[- ]|previously (?:\w+ )*?at |worked at |built and scaled |prev[- .]+|before \w+, i built [^.]*? at )([A-Z][\w&.]*(?: [A-Z][\w&.]*)?(?:(?:, | & | and )[A-Z][\w&.]*(?: [A-Z][\w&.]*)?)*)"


def parse_salary(s: str) -> tuple[float, float, str] | None:
    """'₹2.4M - ₹4.8M INR' -> (240000, 480000, 'INR'); '$30K - $60K' -> (30000, 60000, 'USD')."""
    if not s:
        return None
    cur = "INR" if "₹" in s or "INR" in s else "USD" if "$" in s else ""
    nums = []
    for v, unit in re.findall(r"([\d.]+)\s*([KkMm]?)", s):
        try:
            x = float(v)
        except ValueError:
            continue
        x *= {"k": 1e3, "m": 1e6}.get(unit.lower(), 1)
        nums.append(x)
    if len(nums) < 2 or not cur:
        return None
    return nums[0], nums[1], cur


def lakh(x: float) -> str:
    return f"{x / 1e5:.0f}" if x >= 1e5 else f"{x:,.0f}"


def pay_signal(jobs: list[dict]) -> tuple[str | None, int | None]:
    """Best stated pay. Intern pay is almost never stated, so we label this as full-time pay."""
    best = None
    for jb in jobs:
        sal = parse_salary(jb.get("salary_range", ""))
        if not sal:
            continue
        lo, hi, cur = sal
        if cur == "INR" and lo < 50_000:          # e.g. "₹15 - ₹40": unit missing, unusable
            continue
        lo_inr = lo if cur == "INR" else lo * 85
        if best is None or lo_inr > best[0]:
            label = f"{lakh(lo)}-{lakh(hi)} lakh/yr" if cur == "INR" else f"${lo / 1e3:.0f}k-${hi / 1e3:.0f}k/yr"
            best = (lo_inr, f"{jb['title']}: {label} (full-time, YC job post; intern pay not stated)")
    if not best:
        return None, None
    return best[1], int(best[0] >= INTERN_FLOOR_RS_MONTH * 12)


def bio_facts(bio: str) -> tuple[list[str], list[str]]:
    schools = sorted({m.strip() for m in re.findall(SCHOOLS, bio or "")})
    past: set[str] = set()
    for grp in re.findall(PAST, bio or ""):
        for name in re.split(r", | and ", grp):
            name = name.strip(" .")
            if name and name not in NOT_EMPLOYERS and len(name) > 1:
                past.add(name)
    return schools, sorted(past)


def stack_mentions(yc: dict, yc_url: str | None, pages: list[dict]) -> list[tuple[str, str, str, str]]:
    """Tools and techniques the company names itself: [(term, where, url, excerpt)], most trusted source first.
    A job post's skills list beats its description, which beats the company description and then the site."""
    texts: list[tuple[str, str, str]] = []
    for jb in yc.get("jobs", []):
        url = "https://www.ycombinator.com" + jb["url"] if jb.get("url") else yc_url
        if jb.get("skills"):
            texts.append((f"{jb['title']} job post (skills)", url, ", ".join(jb["skills"])))
        if jb.get("description"):
            texts.append((f"{jb['title']} job post", url, jb["description"]))
    if yc.get("long_description"):
        texts.append(("YC company page", yc_url, yc["long_description"]))
    for pg in pages:     # home and careers only: about/team/contact pages carry founder bios and customer quotes
        if not re.search(r"/(about|about-us|team|company|contact)/?$", pg["url"]):
            texts.append((pg["url"], pg["url"], " ".join([pg.get("description") or "", pg.get("text") or ""])))
    found: dict[str, tuple[str, str, str, str]] = {}
    for where, url, text in texts:
        spans = tech_in(text)
        if where.endswith("(skills)"):           # a skills list: also take exact names ("Go")
            pos = 0
            for item in text.split(", "):
                for term in tech_of_skill(item, strict=True):
                    spans.setdefault(term, (pos, pos + len(item)))
                pos += len(item) + 2
        for term, (a, b) in spans.items():
            if term not in found:
                found[term] = (term, where, url, text[max(0, a - 120): b + 120].strip())
    order = list(TECH)
    return sorted(found.values(), key=lambda x: order.index(x[0]))[:MAX_STACK_FACTS]


# HN leads, reviewed by hand. Skipped: not a startup, or the post is not an engineering job in India.
HN_SKIP = {"Oaktree Capital": "large investment firm, not a startup",
           "Microcom": "IT services firm founded 1992, not a startup",
           "Irash Tech": "commission-only sales role", "JigsawStack": "growth role, not engineering",
           "Ziva.sh": "remote contract, not India based",
           "DoShare Labs": "the post lists requirements but says nothing about the product"}
# my own topic and hard question per HN company, written after reading the post (as for every other startup)
HN_TOPIC = {
    "Jurisphere.ai": ("legal ai for law firms", "how do you check a legal ai's answer before a lawyer relies on it?"),
    "Emergent AI": ("production grade agents", "what makes an agent observable enough that a business trusts it?"),
    "Zenskar": ("revenue automation", "how do you handle a contract whose pricing terms fit no template?"),
    "Logen.io": ("an ai app builder for production apps", "how do you keep a generated app editable after the user changes it by hand?"),
    "DocsDocs Technologies": ("dental insurance automation", "how do you handle an insurer portal that changes its layout without notice?"),
    "Stpkr Technologies": ("wearable devices", "what is the hardest part of the software on a wearable that runs all day?"),
    "Zigment": ("ai agents for customer journeys", "how do you keep an enterprise agent on script across a long customer journey?"),
    "MyLegalPal": ("contract drafting and review", "how do you flag a risky clause without drowning a founder in warnings?"),
    "PingIntel": ("ml tools for property insurance", "how do you score a property when its records disagree with each other?"),
    "Infystrat": ("open digital infrastructure", "how do you keep a population scale service private and still easy to audit?"),
    "I3W": ("ai products for real world problems", "what is the first hard problem the person you hire would own?"),
    "Runable": ("an ai suite for documents and decks", "how do you keep a generated deck on brand when the prompt is vague?"),
    "Mosaic Wellness": ("internal product tools", "which internal tool would a new product engineer own first?"),
}
# where the post's own product sentence sits in the header, not the body
HN_ABOUT = {"Zigment": "Zigment is a customer journey platform. We make it super simple to build AI agents for enterprises."}
HN_RENAME = {"Senior Software Engineer": "PingIntel"}      # the parser took the role as the company name
CITY = re.compile(r"\b(bengaluru|bangalore|mumbai|new delhi|delhi|gurugram|gurgaon|noida|hyderabad|pune|chennai|kolkata)\b", re.I)


def hn_rows(path) -> list[dict]:
    """HN job posts that published an address, as startups with one hiring contact each. The poster asked
    applicants to write to that address, so it is the one contact route in this database that was offered."""
    if not path.exists():
        return []
    out = []
    for lead in json.loads(path.read_text(encoding="utf-8"))["leads"]:
        name = HN_RENAME.get(lead["company"], lead["company"])
        if not lead["emails"] or lead["company"] in HN_SKIP or lead["big_company"]:
            continue
        email = lead["emails"][0]
        domain = email.split("@")[1]
        website = lead["site"].split("?")[0] if lead["site"] and domain.split(".")[0] in lead["site"] else f"https://{domain}"
        city = next((m.group(1) for loc in lead["location"] for m in [CITY.search(loc)] if m), None)
        city = {"bangalore": "Bengaluru", "gurgaon": "Gurugram"}.get((city or "").lower(), city.title() if city else None)
        local = email.split("@")[0]
        inbox = (local in ROLE or not re.fullmatch(r"[a-z]+(?:[._][a-z]+)?", local)
                 or re.search(r"hiring|talent|recruit|people|careers?|jobs?", local))
        person = "Hiring team" if inbox else " ".join(w.capitalize() for w in re.split(r"[._]", local))
        out.append({"slug": "hn-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"), "name": name, "lead": lead,
                    "email": email, "domain": domain, "website": website, "city": city, "person": person, "inbox": inbox})
    return out


def main() -> None:
    startups = list(csv.DictReader((DATA / "startups.csv").open(encoding="utf-8")))
    manual = list(csv.DictReader((DATA / "founders_manual.csv").open(encoding="utf-8")))
    sources = json.loads((DATA / "sources.json").read_text(encoding="utf-8"))
    study_path = DATA / "email_study.json"
    study = json.loads(study_path.read_text(encoding="utf-8")) if study_path.exists() else None

    if SEED_DB.exists():
        SEED_DB.unlink()
    con = db.connect(SEED_DB)
    db.init(con)
    person_ids: dict[tuple[str, str], int] = {}

    for row in startups:
        src = sources.get(row["slug"], {})
        yc = (src.get("yc") or {}).get("data") or {}
        yc_url = (src.get("yc") or {}).get("url")
        pages = [p for p in src.get("pages", []) if p.get("status") == 200]
        home = next((p for p in src.get("pages", []) if p["url"].rstrip("/") == (src.get("website") or "").rstrip("/")), None)
        site_robots = sorted({p["robots"] for p in src.get("pages", [])})
        note = (f"ycombinator.com robots: {(src.get('yc') or {}).get('robots')}; " if yc_url else "") + \
               f"company site robots: {', '.join(site_robots) or 'not fetched'}; {len(pages)} pages read; " \
               f"fetched {(src.get('yc') or {}).get('fetched_at') or (home or {}).get('fetched_at', '')}"
        jobs = yc.get("jobs", [])
        pay, pay_ok = pay_signal(jobs)
        remote = "remote roles listed" if any("remote" in (jb.get("location") or "").lower() for jb in jobs) else None
        desc = yc.get("long_description") or (home or {}).get("description") or ""
        one_liner = yc.get("one_liner") or (home or {}).get("description") or ""
        city = (yc.get("location") or "").replace(", India", "") or None
        cur = con.execute(
            """INSERT INTO startups(slug,name,domain,website,city,country,one_liner,description,themes_json,tags_json,batch,
               founded_year,team_size,hiring,pay_signal,pay_floor_ok,remote_signal,subject_topic,hard_question,why_i_want_this,
               discovery,source_url,source_note,added_on) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,date('now'))""",
            (row["slug"], yc.get("name") or row["name"], src.get("domain"), src.get("website"), city, yc.get("country"),
             one_liner.strip(), desc.strip(), db.j(row["themes"].split(";")), db.j(yc.get("tags", [])), yc.get("batch"),
             yc.get("year_founded"), yc.get("team_size"), int(bool(jobs)), pay, pay_ok, remote, row["subject_topic"],
             row["hard_question"], row["why_i_want_this"], row["discovery"], yc_url or src.get("website"), note))
        sid = cur.lastrowid

        # company facts: each with the URL and the words that support it
        product_src = yc_url if yc.get("one_liner") else (home or {}).get("url")
        if one_liner:
            con.execute("INSERT INTO facts(startup_id,kind,about,text,phrasing,source_url,excerpt) VALUES(?,?,?,?,?,?,?)",
                        (sid, "product", "company", f"{row['name']}: {one_liner.strip()}", one_liner.strip().lower().rstrip("."),
                         product_src, (desc or one_liner)[:300]))
        if jobs:
            titles = "; ".join(sorted({jb["title"] for jb in jobs})[:5])
            con.execute("INSERT INTO facts(startup_id,kind,about,text,phrasing,source_url,excerpt) VALUES(?,?,?,?,?,?,?)",
                        (sid, "hiring", "company", f"{row['name']} lists open roles on its YC page: {titles}",
                         "you are hiring", yc_url, titles))
        if pay:
            con.execute("INSERT INTO facts(startup_id,kind,about,text,source_url,excerpt) VALUES(?,?,?,?,?,?)",
                        (sid, "pay", "company", pay, yc_url, pay))
        if yc.get("team_size"):
            con.execute("INSERT INTO facts(startup_id,kind,about,text,source_url,excerpt) VALUES(?,?,?,?,?,?)",
                        (sid, "team_size", "company", f"team size {yc['team_size']} (YC listing)", yc_url, f"Team Size: {yc['team_size']}"))
        for term, where, url, excerpt in stack_mentions(yc, yc_url, pages):
            con.execute("INSERT INTO facts(startup_id,kind,about,text,phrasing,source_url,excerpt) VALUES(?,?,?,?,?,?,?)",
                        (sid, "stack", "company", f"{row['name']} mentions {term} ({where})", term, url, excerpt[:320]))
        con.execute("INSERT INTO search_fts(kind,ref_id,name,body) VALUES('startup',?,?,?)",
                    (sid, row["name"], " ".join([one_liner, desc, row["themes"].replace(";", " "), city or ""])))

        # founders: YC lists them publicly with a bio; manual leads must appear on the company's own pages
        founders = [{"name": f["name"], "role": f.get("title") or "Founder", "bio": f.get("bio") or "",
                     "linkedin_url": f.get("linkedin_url"), "twitter_url": f.get("twitter_url"),
                     "confirm_url": yc_url} for f in yc.get("founders", [])]
        for m in manual:
            if m["startup_slug"] == row["slug"]:
                founders.append({"name": m["name"], "role": m["role"], "bio": "", "confirm_url": None})
        for f in founders:
            site_hit = next(((p["url"], p["name_hits"][f["name"]]) for p in pages if f["name"] in (p.get("name_hits") or {})), None)
            confirm_url = f["confirm_url"] or (site_hit[0] if site_hit else None)
            sources_list = [u for u in [f["confirm_url"], site_hit[0] if site_hit else None] if u]
            schools, past = bio_facts(f["bio"])
            name = re.sub(r"\b([a-z])", lambda m: m.group(1).upper(), f["name"]) if f["name"].islower() else f["name"]
            cur = con.execute(
                """INSERT INTO people(startup_id,name,role,bio,education_json,past_companies_json,linkedin_url,twitter_url,
                   confirmed,confirm_url,source_urls_json) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (sid, name, f["role"], f["bio"], db.j(schools), db.j(past), f.get("linkedin_url"), f.get("twitter_url"),
                 int(bool(confirm_url)), confirm_url, db.j(sources_list)))
            pid = cur.lastrowid
            person_ids[(row["slug"], f["name"].lower())] = pid
            if f["bio"]:
                con.execute("INSERT INTO facts(person_id,kind,about,text,source_url,excerpt) VALUES(?,?,?,?,?,?)",
                            (pid, "founder_bio", "founder", f["bio"], f["confirm_url"], f["bio"][:300]))
            for s in schools:
                con.execute("INSERT INTO facts(person_id,kind,about,text,phrasing,source_url,excerpt) VALUES(?,?,?,?,?,?,?)",
                            (pid, "education", "founder", f"{name} studied at {s}", s.lower(), f["confirm_url"], f["bio"][:300]))
            for c in past:
                con.execute("INSERT INTO facts(person_id,kind,about,text,phrasing,source_url,excerpt) VALUES(?,?,?,?,?,?,?)",
                            (pid, "past_company", "founder", f"{name} previously worked at {c}", c.lower(), f["confirm_url"], f["bio"][:300]))
            if site_hit:
                con.execute("INSERT INTO facts(person_id,kind,about,text,source_url,excerpt) VALUES(?,?,?,?,?,?)",
                            (pid, "listed_on_site", "founder", f"{name} is named on {site_hit[0]}", site_hit[0], site_hit[1][:320]))
            con.execute("INSERT INTO search_fts(kind,ref_id,name,body) VALUES('person',?,?,?)", (pid, name, f["bio"]))

    # hiring now: HN posts that asked applicants to write to a published address
    for h in hn_rows(DATA / "hn_leads.json"):
        lead = h["lead"]
        if con.execute("SELECT 1 FROM startups WHERE slug=? OR lower(name)=lower(?)", (h["slug"], h["name"])).fetchone():
            continue                                    # already in the main list
        themes = lead["fit"] or [t for t in lead["themes"] if t != "llm"]
        roles = "; ".join(lead["roles"]) or "engineers"
        remote = "remote roles listed" if any("remote" in l.lower() for l in lead["location"]) else None
        about = HN_ABOUT.get(h["name"]) or lead["excerpt"] or lead["header"]
        topic, question = HN_TOPIC.get(h["name"], (f"what {h['name'].lower()} is building",
                                                    "what is the first hard problem the person you hire would own?"))
        cur = con.execute(
            """INSERT INTO startups(slug,name,domain,website,city,country,one_liner,description,themes_json,tags_json,
               team_size,hiring,remote_signal,subject_topic,hard_question,why_i_want_this,discovery,source_url,source_note,added_on)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?,?,?,?,date('now'))""",
            (h["slug"], h["name"], h["domain"], h["website"], h["city"], "India", about[:200], about, db.j(themes), db.j([]),
             lead["team"], remote, topic, question,
             "they posted on hacker news and asked people to write to them", f"hn: {lead['thread']}", lead["hn_url"],
             f"HN job post by {lead['author']}, {lead['posted']}; posted in {len(lead['months'])} month(s)"))
        sid = cur.lastrowid
        con.execute("INSERT INTO facts(startup_id,kind,about,text,phrasing,source_url,excerpt) VALUES(?,?,?,?,?,?,?)",
                    (sid, "product", "company", f"{h['name']}: {about[:240]}", about[:160].lower().rstrip("."), lead["hn_url"], about[:300]))
        con.execute("INSERT INTO facts(startup_id,kind,about,text,phrasing,source_url,excerpt) VALUES(?,?,?,?,?,?,?)",
                    (sid, "hiring", "company", f"{h['name']} posted on Hacker News ({lead['posted']}) hiring: {roles}",
                     "you are hiring", lead["hn_url"], lead["header"][:300]))
        text = lead["header"] + " " + lead["excerpt"]
        for term, (a, b) in sorted(tech_in(text).items(), key=lambda kv: list(TECH).index(kv[0]))[:MAX_STACK_FACTS]:
            con.execute("INSERT INTO facts(startup_id,kind,about,text,phrasing,source_url,excerpt) VALUES(?,?,?,?,?,?,?)",
                        (sid, "stack", "company", f"{h['name']} mentions {term} (HN job post)", term, lead["hn_url"],
                         text[max(0, a - 120): b + 120].strip()[:320]))
        con.execute("INSERT INTO search_fts(kind,ref_id,name,body) VALUES('startup',?,?,?)",
                    (sid, h["name"], " ".join([text, " ".join(themes), h["city"] or ""])))
        role = "hiring inbox (from their HN post)" if h["inbox"] else "posted the job on HN"
        pid = con.execute("""INSERT INTO people(startup_id,name,role,is_founder,bio,confirmed,confirm_url,source_urls_json)
                             VALUES(?,?,?,0,'',1,?,?)""", (sid, h["person"], role, lead["hn_url"], db.j([lead["hn_url"]]))).lastrowid
        con.execute("INSERT INTO facts(person_id,kind,about,text,source_url,excerpt) VALUES(?,?,?,?,?,?)",
                    (pid, "listed_on_site", "founder", f"{h['email']} was published in {h['name']}'s HN job post for applicants",
                     lead["hn_url"], lead["header"][:300]))
        cid = con.execute("""INSERT INTO email_candidates(person_id,startup_id,address,address_public,method,source_url,discovered_at)
                             VALUES(?,?,?,1,'published_for_applicants',?,?)""", (pid, sid, h["email"], lead["hn_url"], lead["posted"])).lastrowid
        chk = (lead.get("email_checks") or {}).get(h["email"])
        if chk:
            con.execute("""INSERT INTO email_checks(candidate_id,provider,status,reason,checked_at) VALUES(?,?,?,?,?)""",
                        (cid, chk.get("provider"), chk["status"], chk.get("reason"), (lead.get("posted") or "")))

    if study:
        for r in study["rows"]:
            sid = con.execute("SELECT id FROM startups WHERE slug=?", (r["slug"],)).fetchone()[0]
            pid = person_ids.get((r["slug"], (r.get("person") or "").lower()))
            for c in r["candidates"]:
                cur = con.execute(
                    """INSERT INTO email_candidates(person_id,startup_id,address,address_public,method,pattern,source_url,discovered_at)
                       VALUES(?,?,?,?,?,?,?,?)""",
                    (pid if c["method"] != "role_inbox" else None, sid, c["address"], int(c["public"]), c["method"],
                     c.get("pattern"), c.get("source_url"), study["ran_at"]))
                ch = c.get("check")
                if ch:
                    con.execute(
                        """INSERT INTO email_checks(candidate_id,syntax_ok,mx_ok,mx_host,provider,is_role,is_disposable,catch_all,
                           smtp_code,status,reason,seconds,checked_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (cur.lastrowid, ch.get("syntax_ok"), ch.get("mx_ok"), ch.get("mx_host"), ch.get("provider"),
                         ch.get("is_role"), ch.get("is_disposable"), ch.get("catch_all"), ch.get("smtp_code"),
                         ch["status"], ch.get("reason"), ch.get("seconds"), study["ran_at"]))

    con.commit()
    counts = {k: con.execute(sql).fetchone()[0] for k, sql in {
        "startups": "SELECT COUNT(*) FROM startups",
        "people": "SELECT COUNT(*) FROM people",
        "confirmed_founders": "SELECT COUNT(*) FROM people WHERE confirmed=1 AND is_founder=1",
        "hiring_contacts": "SELECT COUNT(*) FROM people WHERE is_founder=0",
        "with_bio": "SELECT COUNT(*) FROM people WHERE bio<>''",
        "facts": "SELECT COUNT(*) FROM facts",
        "stack_facts": "SELECT COUNT(*) FROM facts WHERE kind='stack'",
        "email_candidates": "SELECT COUNT(*) FROM email_candidates",
        "hiring_now": "SELECT COUNT(*) FROM startups WHERE discovery LIKE 'hn:%'",
    }.items()}
    print(" ".join(f"{k}={v}" for k, v in counts.items()))
    con.execute("VACUUM")
    con.close()


if __name__ == "__main__":
    main()

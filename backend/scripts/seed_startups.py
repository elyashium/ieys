"""Step 3 of sourcing: build data/seed.db from committed inputs only. No network.

Inputs:  data/startups.csv          reviewed list + my editorial columns
         data/founders_manual.csv   founders for the non-YC leads (must be confirmed on their own site)
         data/sources.json          what each public page said, from fetch_sources.py
         data/email_study.json      (optional) results of email_study.py, addresses masked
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

INTERN_FLOOR_RS_MONTH = 25_000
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
        "confirmed_founders": "SELECT COUNT(*) FROM people WHERE confirmed=1",
        "with_bio": "SELECT COUNT(*) FROM people WHERE bio<>''",
        "facts": "SELECT COUNT(*) FROM facts",
        "email_candidates": "SELECT COUNT(*) FROM email_candidates",
    }.items()}
    print(" ".join(f"{k}={v}" for k, v in counts.items()))
    con.execute("VACUUM")
    con.close()


if __name__ == "__main__":
    main()

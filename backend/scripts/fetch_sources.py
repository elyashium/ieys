"""Step 2 of sourcing (the only step that touches the network).

For every startup in data/startups.csv:
  * YC company page (allowed by ycombinator.com/robots.txt): company facts, founders
    with their public bios, and public job postings (pay and location signals)
  * up to 4 of those job pages: description and listed skills (the stack the ranker matches on)
  * the company's own site: home, about, team, contact and careers pages, only where
    robots.txt allows. We keep title, meta description, a short text excerpt and any
    published email addresses.

Output: data/sources.json, a compact record of what each URL said and when. The seed
build reads only this file, so a reviewer can rebuild the database offline.

Usage: python backend/scripts/fetch_sources.py [--only slug1,slug2] [--no-cache]
"""
from __future__ import annotations

import csv
import html
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import DATA  # noqa: E402
from app.web import PoliteFetcher  # noqa: E402

OUT = DATA / "sources.json"
SITE_PATHS = ["", "/about", "/about-us", "/team", "/company", "/contact", "/careers"]
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
MAX_JOBS = 4                      # job pages read per company
ASSET_EXT = (".png", ".jpg", ".jpeg", ".svg", ".webp", ".gif", ".js", ".css")


def visible_text(h: str) -> str:
    h = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def meta(h: str, name: str) -> str:
    m = re.search(rf'<meta[^>]+(?:name|property)=["\']{name}["\'][^>]+content=["\']([^"\']*)', h, re.I) or \
        re.search(rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]+(?:name|property)=["\']{name}["\']', h, re.I)
    return html.unescape(m.group(1)).strip() if m else ""


def emails_in(h: str, domain: str) -> list[str]:
    found = set()
    h = re.sub(r"\\u00([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), h)  # JSON-escaped <, >, &
    for e in EMAIL_RE.findall(html.unescape(h)):
        e = e.strip(".").lower()
        if e.endswith(ASSET_EXT) or "@2x" in e or "sentry" in e or "example." in e:
            continue
        found.add(e)
    # keep addresses on the company's own domain, plus any gmail-style ones a founder published
    root = ".".join(domain.split(".")[-2:])
    return sorted(e for e in found if e.split("@")[1].endswith(root) or e.split("@")[1] in ("gmail.com",))


def parse_yc(h: str) -> dict | None:
    m = re.search(r'data-page="([^"]+)"', h)
    if not m:
        return None
    props = json.loads(html.unescape(m.group(1))).get("props", {})
    c = props.get("company") or {}

    def lst(v):
        if isinstance(v, list):
            return v
        try:
            import ast
            return ast.literal_eval(v) if v else []
        except Exception:
            return []

    founders = [{
        "name": f.get("full_name"), "title": f.get("title"), "bio": (f.get("founder_bio") or "").strip(),
        "linkedin_url": f.get("linkedin_url") or "", "twitter_url": f.get("twitter_url") or "",
    } for f in lst(c.get("founders")) if f.get("full_name")]
    jobs = [{
        "title": j.get("title"), "location": j.get("location"), "type": j.get("type"),
        "salary_range": j.get("salary_range") or j.get("salaryRange") or "", "url": j.get("url") or "",
        "role": j.get("role") or "", "min_experience": j.get("min_experience") or j.get("minExperience") or "",
    } for j in props.get("jobPostings") or []]
    return {
        "name": c.get("name"), "website": c.get("website"), "batch": c.get("batch_name") or c.get("batch"),
        "one_liner": c.get("one_liner"), "long_description": c.get("long_description"),
        "team_size": c.get("team_size"), "year_founded": c.get("year_founded"),
        "location": c.get("location"), "city": c.get("city"), "country": c.get("country"),
        "tags": lst(c.get("tags")), "github_url": c.get("github_url") or "", "founders": founders, "jobs": jobs,
    }


def parse_yc_job(h: str) -> dict | None:
    """A YC job page: the markdown description (trimmed) and the listed skills."""
    m = re.search(r'data-page="([^"]+)"', h or "")
    if not m:
        return None
    job = json.loads(html.unescape(m.group(1))).get("props", {}).get("job") or {}
    skills = job.get("skills")
    if isinstance(skills, str):
        try:
            skills = json.loads(skills)
        except ValueError:
            skills = []
    desc = re.sub(r"\(https?://[^)]*\)", "", job.get("description") or "")      # drop link targets, keep link text
    desc = re.sub(r"[#*_`>]+", " ", desc)
    return {"description": re.sub(r"\s+", " ", desc).strip()[:4000],
            "skills": [s if isinstance(s, str) else (s or {}).get("name", "") for s in skills or []]}


def name_hits(text: str, names: list[str]) -> dict[str, str]:
    """Excerpt (+-160 chars) around the first mention of each founder name on a page."""
    hits = {}
    for n in names:
        parts = [re.escape(x) for x in n.split()]
        m = re.search(r"\b" + r"[\s.]*".join(parts) + r"\b", text, re.I)
        if m:
            hits[n] = text[max(0, m.start() - 160): m.end() + 160]
    return hits


def fetch_one(f: PoliteFetcher, row: dict, use_cache: bool, manual_names: list[str]) -> dict:
    rec: dict = {"slug": row["slug"], "pages": []}
    t0 = time.time()
    website = row.get("website") or ""
    if row.get("yc_slug"):
        url = f"https://www.ycombinator.com/companies/{row['yc_slug']}"
        p = f.get(url, use_cache)
        yc = parse_yc(p.text) if p.status == 200 else None
        rec["yc"] = {"url": url, "status": p.status, "robots": p.robots, "fetched_at": p.fetched_at, "data": yc}
        if yc and not website:
            website = yc.get("website") or ""
        # job posts carry the real stack (description + skills); read a few, same host, same throttle
        for jb in (yc or {}).get("jobs", [])[:MAX_JOBS]:
            if not jb.get("url"):
                continue
            jp = f.get("https://www.ycombinator.com" + jb["url"], use_cache)
            detail = parse_yc_job(jp.text) if jp.status == 200 else None
            if detail:
                jb.update(detail)
    website = website.split("?")[0].rstrip("/")
    if website and not website.startswith("http"):
        website = "https://" + website
    rec["website"] = website
    if website:
        domain = re.sub(r"^www\.", "", website.split("//", 1)[1].split("/")[0].lower())
        rec["domain"] = domain
        names = manual_names + [x["name"] for x in ((rec.get("yc") or {}).get("data") or {}).get("founders", [])]
        for path in SITE_PATHS:
            p = f.get(website + path, use_cache)
            entry = {"url": p.url, "status": p.status, "robots": p.robots, "fetched_at": p.fetched_at}
            if p.status == 200 and p.text:
                text = visible_text(p.text)
                entry.update({
                    "title": (re.search(r"(?is)<title[^>]*>(.*?)</title>", p.text) or [None, ""])[1].strip()[:200],
                    "description": meta(p.text, "description") or meta(p.text, "og:description"),
                    "emails": emails_in(p.text, domain),
                    "text": text[:3000],
                    "name_hits": name_hits(text, names),
                })
            rec["pages"].append(entry)
            if path == "" and p.status in (0,) and p.robots != "allowed":
                break           # robots says no for the whole site: stop here
    rec["seconds"] = round(time.time() - t0, 1)
    return rec


def main() -> None:
    use_cache = "--no-cache" not in sys.argv
    only = None
    if "--only" in sys.argv:
        only = set(sys.argv[sys.argv.index("--only") + 1].split(","))
    rows = list(csv.DictReader((DATA / "startups.csv").open(encoding="utf-8")))
    if only:
        rows = [r for r in rows if r["slug"] in only]
    existing = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    manual: dict[str, list[str]] = {}
    for m in csv.DictReader((DATA / "founders_manual.csv").open(encoding="utf-8")):
        manual.setdefault(m["startup_slug"], []).append(m["name"])
    f = PoliteFetcher()
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=8) as ex:      # different hosts in parallel, each host throttled
        for rec in ex.map(lambda r: fetch_one(f, r, use_cache, manual.get(r["slug"], [])), rows):
            existing[rec["slug"]] = rec
            yc = (rec.get("yc") or {}).get("data") or {}
            ok = sum(1 for p in rec["pages"] if p.get("status") == 200)
            print(f"{rec['slug']:<28} yc_founders={len(yc.get('founders', [])):<2} site_pages_ok={ok}/{len(rec['pages'])} {rec['seconds']}s")
    OUT.write_text(json.dumps(existing, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {OUT.relative_to(DATA.parent)} ({len(existing)} startups) in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()

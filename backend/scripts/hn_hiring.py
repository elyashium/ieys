"""Hiring leads from Hacker News "Who is hiring?" threads.

Source: the public HN Search API by Algolia (https://hn.algolia.com/api), which is
built for programs. One request per monthly thread, 1 s apart, cached on disk.

Every top-level comment in a thread is a job post written by someone at the company.
We keep posts whose header or opening lines name India or an Indian city, and keep only
what the poster published: company, roles, location, links, and the email they asked
applicants to write to. Nothing is guessed, and no address is invented from a name.

    python backend/scripts/hn_hiring.py --months 6          -> data/hn_leads.json
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.vocab import themes_in  # noqa: E402

API = "https://hn.algolia.com/api/v1"
CACHE = ROOT / "data" / "cache" / "hn"
OUT = ROOT / "data" / "hn_leads.json"
UA = {"User-Agent": "ieys-research/0.2 (personal job search; one request per monthly thread)"}

INDIA = re.compile(r"\b(india|bangalore|bengaluru|mumbai|delhi|ncr|gurgaon|gurugram|noida|hyderabad|pune|chennai|"
                   r"kolkata|ahmedabad|jaipur|kochi|chandigarh|indore|coimbatore|mysore|mysuru|thiruvananthapuram)\b", re.I)
NOT_INDIA = re.compile(r"\b(no|not|excluding|except)\b[^.|\n]{0,25}\bindia\b", re.I)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
OBFUSCATED = re.compile(r"([A-Za-z0-9._%+-]+)\s*[\[({<]\s*at\s*[\])}>]\s*"
                        r"([A-Za-z0-9-]+(?:\s*(?:[\[({<]\s*dot\s*[\])}>]|\.)\s*[A-Za-z0-9-]+)+)", re.I)
DOT = re.compile(r"\s*(?:[\[({<]\s*dot\s*[\])}>]|\.)\s*", re.I)
HREF = re.compile(r'href="([^"]+)"')
BOARDS = re.compile(r"ashbyhq|lever\.co|greenhouse\.io|workable|wellfound|angel\.co|linkedin|workatastartup|"
                    r"ycombinator\.com|notion\.(site|so)|docs\.google|forms\.gle|typeform|breezy|recruitee|"
                    r"bamboohr|smartrecruiters|keka|zohorecruit|darwinbox|calendly|news\.ycombinator", re.I)
ROLE = re.compile(r"engineer|developer|scientist|designer|founding|intern|researcher|lead|architect|sde|ml\b|ai\b", re.I)
WORK = re.compile(r"remote|onsite|on-site|hybrid|in[- ]office|full[- ]time|part[- ]time|contract|visa", re.I)
YC = re.compile(r"\b(?:YC|Y Combinator)[\s(-]*([WSFX]\d{2}|(?:Winter|Summer|Fall|Spring)\s*20\d{2})", re.I)
STAGE = re.compile(r"\b(pre-seed|seed|series [a-d])\b", re.I)
TEAM = re.compile(r"\b(?:team of|we are|we're)\s+(\d{1,3})\b(?!\s*(?:years|%|x))", re.I)
SEEKER = re.compile(r"^\s*location\s*:|willing to relocate|r[ée]sum[ée]\s*/\s*cv", re.I)
FILLED = re.compile(r"position (?:is )?(?:now )?filled|no longer hiring|role (?:has been|is) filled", re.I)
BIG = re.compile(r"\b(tech mahindra|wipro|infosys|tcs|tata consultancy|accenture|cognizant|hcl|capgemini|ibm|oracle|"
                 r"microsoft|google|amazon|deloitte)\b", re.I)
# themes that match the kind of work in this profile; everything else is kept but ranked lower
CORE = {"agents", "voice", "evals", "vision", "robotics", "drones", "rag", "devtools", "automation", "video", "llm"}


def fetch(client: httpx.Client, path: str, name: str) -> dict:
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{name}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    r = client.get(f"{API}/{path}", headers=UA, timeout=60)
    r.raise_for_status()
    f.write_text(r.text, encoding="utf-8")
    time.sleep(1)
    return r.json()


def plain(h: str) -> str:
    h = re.sub(r"<p>", "\n\n", h or "")
    h = re.sub(r"<[^>]+>", "", h)
    return html.unescape(h).strip()


def emails_in(text: str) -> list[str]:
    found = EMAIL.findall(text)
    found += [f"{a}@{DOT.sub('.', b)}" for a, b in OBFUSCATED.findall(text)]
    out = []
    for e in found:
        e = e.strip(".").lower()
        if e not in out and not e.endswith(("example.com", ".png", ".jpg")):
            out.append(e)
    return out


def parse(post: dict, thread: dict) -> dict | None:
    raw = post.get("text") or ""
    text = plain(raw)
    if not text:
        return None
    paras = [p.strip() for p in text.split("\n\n") if p.strip()]
    header = paras[0][:400]
    opening = " ".join(paras[:3])[:900]
    if not INDIA.search(header) and not INDIA.search(opening):
        return None
    if SEEKER.search(header) or SEEKER.search(opening) or FILLED.search(opening):
        return None          # a job seeker posting in the wrong thread, or a role already filled
    if NOT_INDIA.search(opening) and not INDIA.search(header.replace("India", "")):
        return None
    parts = [p.strip() for p in re.split(r"\s*\|\s*|\s+[•·–—]\s+", header) if p.strip()]
    links = [html.unescape(u) for u in HREF.findall(raw)]
    site = next((u for u in links if not BOARDS.search(u)), "")
    apply = next((u for u in links if BOARDS.search(u) and "news.ycombinator" not in u), "")
    yc, stage, team = YC.search(text), STAGE.search(text), TEAM.search(text)
    themes = themes_in(text)
    company = re.split(r"\s+is hiring|\s+\(", parts[0] if parts else header, flags=re.I)[0].strip()[:80]
    if not company or INDIA.fullmatch(company):
        return None
    return {
        "company": company,
        "big_company": bool(BIG.search(company)),
        "header": header,
        "roles": [p for p in parts[1:] if ROLE.search(p) and not INDIA.search(p) and "http" not in p and "www." not in p][:4],
        "location": [p for p in parts[1:] if INDIA.search(p) or WORK.search(p)][:3],
        "india_line": (INDIA.search(header) and header) or next((p for p in paras[:3] if INDIA.search(p)), ""),
        "site": site,
        "apply": apply,
        "emails": emails_in(text),
        "themes": themes,
        "fit": sorted(set(themes) & CORE),
        "yc": yc.group(1) if yc else "",
        "stage": stage.group(1).lower() if stage else "",
        "team": int(team.group(1)) if team and 1 < int(team.group(1)) < 500 else None,
        "author": post.get("author", ""),
        "posted": (post.get("created_at") or "")[:10],
        "thread": thread["title"],
        "hn_url": f"https://news.ycombinator.com/item?id={post['id']}",
        "excerpt": " ".join(paras[1:3])[:420],
    }


def key(company: str) -> str:
    return re.sub(r"[^a-z0-9]", "", company.lower().replace(".ai", "").replace("inc", ""))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--months", type=int, default=6)
    ap.add_argument("--check", action="store_true", help="run the DNS + SMTP mailbox check on published emails")
    a = ap.parse_args()
    client = httpx.Client(follow_redirects=True)
    stories = fetch(client, "search_by_date?tags=story,author_whoishiring&hitsPerPage=40", "stories")["hits"]
    threads = [s for s in stories if s["title"].startswith("Ask HN: Who is hiring?")][: a.months]
    posts, leads = 0, {}
    for t in threads:
        item = fetch(client, f"items/{t['objectID']}", f"item-{t['objectID']}")
        tops = [c for c in item.get("children", []) if c.get("text")]
        posts += len(tops)
        for c in tops:
            lead = parse(c, t)
            if not lead:
                continue
            k = key(lead["company"])
            if k in leads:   # threads are newest first, so the first post we saw is the latest
                leads[k]["months"].append(lead["posted"][:7])
                for e in lead["emails"]:
                    if e not in leads[k]["emails"]:
                        leads[k]["emails"].append(e)
                continue
            lead["months"] = [lead["posted"][:7]]
            leads[k] = lead
    big = [r["company"] for r in leads.values() if r["big_company"]]
    rows = sorted((r for r in leads.values() if not r["big_company"]),
                  key=lambda r: (-len(r["fit"]), -len(r["months"]), r["posted"]))
    if a.check:   # same DNS + SMTP RCPT check as the founder study; nothing is sent
        from app.emailfind import check_domain
        for r in rows:
            by_domain: dict[str, list[str]] = {}
            for e in r["emails"]:
                by_domain.setdefault(e.split("@")[1], []).append(e)
            r["email_checks"] = {}
            for dom, addrs in by_domain.items():
                for addr, res in check_domain(dom, addrs).items():
                    r["email_checks"][addr] = {"status": res["status"], "reason": res["reason"], "provider": res["provider"]}
    data = {
        "source": "Hacker News 'Who is hiring?' threads via the public HN Search API (hn.algolia.com/api)",
        "fetched": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "threads": [{"id": t["objectID"], "title": t["title"], "comments": t.get("num_comments")} for t in threads],
        "counts": {
            "job_posts_read": posts,
            "india_companies": len(rows),
            "with_published_email": sum(1 for r in rows if r["emails"]),
            "with_core_theme": sum(1 for r in rows if r["fit"]),
            "posted_in_2_or_more_months": sum(1 for r in rows if len(r["months"]) > 1),
            "large_companies_left_out": len(big),
        },
        "large_companies_left_out": big,
        "leads": rows,
    }
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(data["counts"], indent=1))
    for r in rows[:40]:
        print(f"- {r['company'][:34]:34} {','.join(r['fit'])[:34]:34} {len(r['months'])}m {r['emails'][:2]} {r['site'][:40]}")


if __name__ == "__main__":
    main()

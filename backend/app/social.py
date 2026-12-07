"""Profile ingestion beyond the CV: GitHub, a personal site, and pasted LinkedIn text.

Every fact keeps where it came from, and nothing is used until you confirm it, same as CV facts.
- GitHub: the public REST API (no token needed for 60 requests an hour). Repos you own and did not fork
  become projects you "built"; repos owned by an org become projects you "worked on".
- Personal site: fetched with the polite fetcher (robots.txt, rate limit, cache). A model, when present,
  pulls projects out of the text; every project it returns must quote text that is really on the page.
- LinkedIn and X: never fetched (their terms forbid it). Paste your LinkedIn "About"/experience text, or
  upload LinkedIn's own "Save to PDF" export as a CV.
"""
from __future__ import annotations

import base64
import re
from urllib.parse import urlparse

import httpx

from . import config, llm, profile
from .vocab import themes_in
from .web import UA, PoliteFetcher, links_in, visible_text

GH = "https://api.github.com"
SITE_HINTS = ("project", "work", "about", "portfolio", "build")


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def classify_links(urls: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"github": [], "site": [], "skipped": []}
    for u in urls:
        u = u.strip()
        if not u:
            continue
        if not u.startswith("http"):
            u = "https://" + u
        host = urlparse(u).netloc.lower().removeprefix("www.")
        if host == "github.com":
            parts = [p for p in urlparse(u).path.split("/") if p]
            if parts:
                out["github"].append(parts[0])
        elif any(h in host for h in ("linkedin.com", "x.com", "twitter.com", "instagram.com", "facebook.com")):
            out["skipped"].append(u)
        else:
            out["site"].append(u)
    return out


# --- GitHub ---------------------------------------------------------------------------------------------
def github(user: str, client: httpx.Client | None = None, max_repos: int = 6, prefer: list[str] | None = None) -> tuple[list[dict], list[str]]:
    auth = {"Authorization": f"Bearer {config.GITHUB_TOKEN}"} if config.GITHUB_TOKEN else {}
    c = client or httpx.Client(headers={"User-Agent": UA, "Accept": "application/vnd.github+json", **auth}, timeout=20)
    notes: list[str] = []
    u = c.get(f"{GH}/users/{user}")
    if u.status_code != 200:
        return [], [f"github: could not read @{user} ({u.status_code})"]
    me = u.json()
    repos = [r for r in c.get(f"{GH}/users/{user}/repos", params={"per_page": 100, "sort": "pushed"}).json()
             if isinstance(r, dict) and not r.get("fork") and not r.get("archived")]
    skip = re.compile(r"clone|practi[cs]e|algorithms?|leetcode|dsa|tutorial|assignment|test|demo|hello", re.I)
    wanted = {_norm(n) for n in (prefer or [])}
    first = [r for r in repos if _norm(r["name"]) in wanted]          # repos behind your CV projects come first
    rest = [r for r in repos if r not in first and r.get("description") and not skip.search(r["name"] + " " + r["description"])]
    rest.sort(key=lambda r: (-(r.get("stargazers_count") or 0), r.get("pushed_at") or ""), reverse=False)
    rest.sort(key=lambda r: r.get("pushed_at") or "", reverse=True)
    repos = first + rest
    facts: list[dict] = []
    if me.get("bio"):
        facts.append(profile._fact("interest", me["bio"][:120], None, "github bio", me["bio"], inferred=True, origin="github"))
    langs: dict[str, int] = {}
    for r in repos[:max_repos]:
        if r.get("language"):
            langs[r["language"]] = langs.get(r["language"], 0) + 1
        readme = ""
        rr = c.get(f"{GH}/repos/{user}/{r['name']}/readme")
        if rr.status_code == 200 and rr.json().get("content"):
            readme = base64.b64decode(rr.json()["content"]).decode("utf-8", "ignore")
            readme = re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>]+>|[#*`>]", " ", readme)
            readme = re.sub(r"\s+", " ", readme).strip()[:600]
        desc = (r.get("description") or "").strip()
        summary = desc or readme[:140]
        if not summary:
            continue
        topics = r.get("topics") or []
        facts.append(profile._fact("project", {
            "name": r["name"], "summary": summary, "url": r.get("homepage") or "", "repo": r["html_url"],
            "stack": ", ".join(([r["language"]] if r.get("language") else []) + topics[:4]),
            "details": readme, "themes": themes_in(" ".join([r["name"], desc, readme, " ".join(topics)])),
            "role": "built", "stars": r.get("stargazers_count") or 0,
        }, None, f"github {r['name']}", desc or readme[:200], origin="github"))
    for lang in sorted(langs, key=lambda k: -langs[k]):
        facts.append(profile._fact("skill", lang, None, "github languages", f"{lang} in {langs[lang]} of your top repos",
                                   origin="github"))
    notes.append(f"github @{user}: {len(repos)} own repos, read the top {min(len(repos), max_repos)}")
    return facts, notes


def github_orgs_from_links(facts: list[dict]) -> list[str]:
    """Org repos linked from the CV (e.g. github.com/Skydra-Drone) are team work: role stays 'worked on'."""
    out = []
    for f in facts:
        v = f.get("value") if isinstance(f.get("value"), dict) else {}
        for u in (v.get("url", ""), v.get("repo", "")):
            if "github.com/" in (u or ""):
                out.append(u)
    return out


# --- personal site ----------------------------------------------------------------------------------------
SITE_SCHEMA = {"type": "object", "properties": {"projects": {"type": "array", "items": {"type": "object", "properties": {
    "name": {"type": "string"}, "summary": {"type": "string"}, "quote": {"type": "string"}, "url": {"type": "string"}},
    "required": ["name", "summary", "quote"]}}}, "required": ["projects"]}


def site(url: str, fetcher: PoliteFetcher | None = None, max_pages: int = 3) -> tuple[list[dict], list[str], list[dict]]:
    f = fetcher or PoliteFetcher()
    home = f.get(url)
    if home.status != 200:
        return [], [f"site {url}: not fetched ({home.robots}, status {home.status})"], []
    pages = [(url, home.text)]
    for link in links_in(home.text, url):
        if len(pages) >= max_pages:
            break
        if any(h in link.lower() for h in SITE_HINTS) and link.rstrip("/") != url.rstrip("/"):
            p = f.get(link)
            if p.status == 200:
                pages.append((link, p.text))
    text = "\n\n".join(f"[{u}]\n{visible_text(h)[:3500]}" for u, h in pages)
    flat = re.sub(r"\s+", " ", text).lower()
    facts: list[dict] = []
    runs: list[dict] = []
    out, run = llm.generate_json(
        f"text from a person's portfolio site:\n\n{text[:9000]}\n\nlist the projects this person describes. for each, give the "
        f"name, a one-line summary in plain words, a short exact quote copied from the text that mentions it, and its link if shown.",
        SITE_SCHEMA, step="ingest_site", system="extract facts only. copy quotes exactly. do not invent projects.")
    runs.append(run)
    kept = 0
    for p in (out or {}).get("projects", [])[:8]:
        quote = (p.get("quote") or "").strip()
        if len(quote) < 8 or re.sub(r"\s+", " ", quote).lower() not in flat:
            continue                                   # grounding check: the quote must really be on the page
        kept += 1
        facts.append(profile._fact("project", {"name": p["name"].strip(), "summary": p["summary"].strip(),
                                               "url": p.get("url") or url, "repo": "", "stack": "", "details": quote,
                                               "themes": themes_in(p["summary"] + " " + quote), "role": "built"},
                                   None, f"site {urlparse(url).netloc}", quote, origin="site"))
    notes = [f"site {urlparse(url).netloc}: read {len(pages)} page(s)" +
             (f", {kept} projects quoted from the page" if out else ", no model: kept as a link only")]
    facts.append(profile._fact("link", {"label": "portfolio", "url": url}, None, "site", url, origin="site"))
    return facts, notes, runs


# --- merge ---------------------------------------------------------------------------------------------------
def _links(f: dict) -> set[str]:
    v = f["value"]
    return {re.sub(r"^https?://(www\.)?|\.git$|/+$", "", str(u).lower()) for u in (v.get("url"), v.get("repo")) if u}


def _same_link(f: dict, cands) -> dict | None:
    """The CV already links this repo: same project, whatever the names say."""
    mine = _links(f)
    return next((c for c in cands if mine & _links(c)), None) if mine else None


def _same_first_word(f: dict, cands) -> dict | None:
    """Short names like "SCG" never pass the 4-letter substring rule: match "SCG" to "scg-engine" or "SCG: graph tool"
    by their first word instead."""
    words = lambda n: re.findall(r"[a-z0-9]+", (n or "").lower()) or [""]
    a = words(f["value"]["name"])
    for c in cands:
        b = words(c["value"]["name"])
        # one name must be just that word, so "voice agent" and "voice cloner" stay two projects
        if len(a[0]) >= 3 and a[0] == b[0] and (len(a) == 1 or len(b) == 1):
            return c
    return None


def merge(cv_facts: list[dict], new: list[dict]) -> tuple[list[dict], list[str]]:
    """Attach a GitHub/site project to the CV project with the same name instead of duplicating it."""
    out = list(cv_facts)
    by_name = {_norm(f["value"]["name"]): f for f in out if f["kind"] == "project"}
    have_skills = {_norm(str(f["value"])) for f in out if f["kind"] == "skill"}
    notes = []
    for f in new:
        if f["kind"] == "project":
            key = _norm(f["value"]["name"])
            match = (by_name.get(key) or _same_link(f, by_name.values())
                     or next((v for k, v in by_name.items() if key and (key in k or k in key) and min(len(k), len(key)) >= 4), None)
                     or _same_first_word(f, by_name.values()))
            if match:
                mv = match["value"]
                for k in ("repo", "url", "stars"):
                    if f["value"].get(k) and not mv.get(k):
                        mv[k] = f["value"][k]
                if f["value"].get("details") and len(mv.get("details") or "") < 40:
                    mv["details"] = f["value"]["details"]
                mv["themes"] = sorted(set(mv.get("themes", [])) | set(f["value"].get("themes", [])))
                notes.append(f"matched {f['value']['name']} to your CV project {mv['name']}")
                continue
            by_name[key] = f
        elif f["kind"] == "skill" and _norm(str(f["value"])) in have_skills:
            continue
        out.append(f)
    return out, notes


def enrich(cv_facts: list[dict], links: list[str], linkedin_text: str = "") -> dict:
    found = classify_links(links)
    new, notes, runs = [], [], []
    cv_projects = [f["value"]["name"] for f in cv_facts if f["kind"] == "project"]
    for user in dict.fromkeys(found["github"]):
        f, n = github(user, prefer=cv_projects)
        new += f
        notes += n
    for u in found["site"][:2]:
        f, n, r = site(u)
        new += f
        notes += n
        runs += r
    if linkedin_text.strip():
        parsed = profile.parse([linkedin_text], [])
        li = [x for x in parsed["facts"] if x["kind"] in ("experience", "education", "project", "skill")]
        for x in li:
            x["origin"]["type"] = "linkedin (pasted)"
        new += li
        notes.append(f"linkedin text: {len(li)} facts")
    for u in found["skipped"]:
        notes.append(f"not fetched: {u} (that site's terms forbid automated reading; paste the text instead)")
    merged, mnotes = merge(cv_facts, new)
    return {"facts": merged, "added": len(merged) - len(cv_facts), "notes": notes + mnotes, "runs": runs}

"""The real-sample email study: find and check addresses for every confirmed founder.

1. Freeze the cohort first (data/email_cohort.json) so hard cases stay in the denominator.
2. Discover: published named address -> pattern supported by published staff addresses -> pattern guess.
   Role inboxes found on the site are recorded separately and never treated as a person.
3. Check: syntax, MX, role/disposable, catch-all probe, RCPT TO. One SMTP session per domain, no DATA.
4. Write results. Committed file data/email_study.json masks every address the company did not
   publish itself; the full version goes to .data/email_study_private.json (git-ignored).

Usage: python backend/scripts/email_study.py [--no-smtp]
Then:  python backend/scripts/seed_startups.py   (loads the results into seed.db)
"""
from __future__ import annotations

import collections
import json
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import emailfind as ef  # noqa: E402
from app.config import DATA, RUNTIME, SEED_DB  # noqa: E402


def control_port25() -> str:
    """Can this machine reach any MX on port 25? Needed before blaming a timeout on the network."""
    import socket
    try:
        s = socket.create_connection(("gmail-smtp-in.l.google.com", 25), timeout=10)
        banner = s.recv(80).decode(errors="ignore").strip()
        s.close()
        return f"open (control: gmail-smtp-in.l.google.com answered '{banner[:40]}')"
    except OSError as e:
        return f"blocked or filtered ({type(e).__name__}); every SMTP 'unknown' below may be our network"


def main() -> None:
    do_smtp = "--no-smtp" not in sys.argv
    sources = json.loads((DATA / "sources.json").read_text(encoding="utf-8"))
    con = sqlite3.connect(SEED_DB)
    con.row_factory = sqlite3.Row
    people = [dict(r) for r in con.execute(
        """SELECT p.id, p.name, p.role, s.slug, s.name AS company, s.domain FROM people p
           JOIN startups s ON s.id = p.startup_id WHERE p.confirmed = 1     -- HN contacts were published, not found
           AND COALESCE(s.discovery, '') NOT LIKE 'hn:%' ORDER BY s.id, p.id""")]

    cohort = [{"slug": p["slug"], "person": p["name"], "domain": p["domain"]} for p in people]
    (DATA / "email_cohort.json").write_text(json.dumps({"frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                                        "rule": "every founder confirmed on a public page",
                                                        "founders": cohort}, indent=1), encoding="utf-8")
    print(f"cohort frozen: {len(cohort)} founders at {len({c['slug'] for c in cohort})} startups")
    port25 = control_port25() if do_smtp else "not tested (--no-smtp)"
    print("port 25:", port25)

    # --- discovery -------------------------------------------------------------------------
    t_disc = time.time()
    published: dict[str, dict[str, str]] = {}       # slug -> {address: source_url}
    for slug, rec in sources.items():
        for p in rec.get("pages", []):
            for e in p.get("emails", []):
                published.setdefault(slug, {}).setdefault(e, p["url"])

    rows = []
    by_slug = collections.defaultdict(list)
    for p in people:
        by_slug[p["slug"]].append(p)
    for slug, group in by_slug.items():
        domain = group[0]["domain"]
        pub = {a: u for a, u in published.get(slug, {}).items() if domain and a.endswith("@" + domain)}
        # what pattern does the domain use? learn it from any published personal address
        learned = None
        for a in pub:
            local = a.split("@")[0]
            for p in group:
                learned = learned or ef.pattern_of(local, p["name"])
            learned = learned or ef.structural_pattern(local)
        for p in group:
            cands = []
            for a, url in pub.items():
                local = a.split("@")[0]
                if local not in ef.ROLE and ef.pattern_of(local, p["name"]):
                    cands.append({"address": a, "public": True, "method": "published_named",
                                  "pattern": ef.pattern_of(local, p["name"]), "source_url": url})
            if not cands and domain:
                if learned and ef.apply_pattern(learned, p["name"]):
                    cands.append({"address": f"{ef.apply_pattern(learned, p['name'])}@{domain}", "public": False,
                                  "method": "pattern_supported", "pattern": learned,
                                  "source_url": next(iter(pub.values()))})
                else:
                    for pat in ("first", "first.last"):
                        loc = ef.apply_pattern(pat, p["name"])
                        if loc:
                            cands.append({"address": f"{loc}@{domain}", "public": False, "method": "pattern_guess",
                                          "pattern": pat, "source_url": None})
            rows.append({"slug": slug, "person": p["name"], "company": p["company"], "domain": domain, "candidates": cands})
        roles = [{"address": a, "public": True, "method": "role_inbox", "pattern": None, "source_url": u}
                 for a, u in pub.items() if a.split("@")[0] in ef.ROLE]
        if roles:
            rows.append({"slug": slug, "person": None, "company": group[0]["company"], "domain": domain, "candidates": roles})
    disc_seconds = time.time() - t_disc

    # --- checks: one SMTP session per domain, domains in parallel -------------------------
    t_chk = time.time()
    by_domain = collections.defaultdict(list)
    for r in rows:
        for c in r["candidates"]:
            if r["domain"]:
                by_domain[r["domain"]].append(c["address"])

    def run(domain):
        return domain, ef.check_domain(domain, sorted(set(by_domain[domain])), do_smtp)

    with ThreadPoolExecutor(max_workers=6) as ex:
        checked = dict(ex.map(run, by_domain))
    for r in rows:
        for c in r["candidates"]:
            c["check"] = checked.get(r["domain"], {}).get(c["address"])
    chk_seconds = time.time() - t_chk

    # --- summary ---------------------------------------------------------------------------
    founder_rows = [r for r in rows if r["person"]]
    cand = [c for r in founder_rows for c in r["candidates"]]
    best = []
    rank = {"verified": 0, "catch_all": 1, "unknown": 2, "invalid": 3}
    for r in founder_rows:
        cs = sorted(r["candidates"], key=lambda c: rank.get((c.get("check") or {}).get("status", "unknown"), 2))
        best.append(cs[0] if cs else None)
    domains = {r["domain"] for r in founder_rows if r["domain"]}
    dom_checks = {d: next(iter(checked.get(d, {}).values()), {}) for d in domains}
    unknown_reasons = collections.Counter(
        (c.get("check") or {}).get("reason", "no candidate").split(" (")[0].split(":")[0]
        for c in cand if (c.get("check") or {}).get("status") == "unknown")
    summary = {
        "startups_in_cohort": len(by_slug), "founders_in_cohort": len(founder_rows),
        "founders_with_public_bio": con.execute("SELECT COUNT(*) FROM people WHERE confirmed=1 AND bio<>''").fetchone()[0],
        "discovery": {
            "published_named": sum(1 for r in founder_rows if any(c["method"] == "published_named" for c in r["candidates"])),
            "pattern_supported": sum(1 for r in founder_rows if r["candidates"] and r["candidates"][0]["method"] == "pattern_supported"),
            "pattern_guess_only": sum(1 for r in founder_rows if r["candidates"] and r["candidates"][0]["method"] == "pattern_guess"),
            "no_candidate": sum(1 for r in founder_rows if not r["candidates"]),
            "role_inboxes_found": sum(len(r["candidates"]) for r in rows if not r["person"]),
            "candidate_addresses_checked": len(cand),
        },
        "domains": {
            "total": len(domains),
            "mx_valid": sum(1 for d in domains if ef.mx_lookup(d)[0]),
            "catch_all": sum(1 for d in domains if dom_checks[d].get("catch_all") == 1),
            "not_catch_all": sum(1 for d in domains if dom_checks[d].get("catch_all") == 0),
            "catch_all_unknown": sum(1 for d in domains if dom_checks[d].get("catch_all") is None),
            "providers": dict(collections.Counter(dom_checks[d].get("provider") or "none" for d in domains)),
        },
        "best_status_per_founder": dict(collections.Counter((b.get("check") or {}).get("status", "none") if b else "no_candidate" for b in best)),
        "unknown_reasons": dict(unknown_reasons),
        "port25": port25,
        "seconds": {"discovery_total": round(disc_seconds, 2), "checks_total": round(chk_seconds, 1),
                    "per_address": round(chk_seconds / max(1, sum(len(v) for v in by_domain.values())), 2),
                    "note": "machine time only; founder curation time is logged separately in DECISIONS.md"},
    }
    ran_at = time.strftime("%Y-%m-%dT%H:%M:%S")
    RUNTIME.mkdir(parents=True, exist_ok=True)
    (RUNTIME / "email_study_private.json").write_text(json.dumps({"ran_at": ran_at, "summary": summary, "rows": rows},
                                                                 indent=1), encoding="utf-8")
    for r in rows:
        for c in r["candidates"]:
            if not c["public"]:
                c["address"] = ef.mask(c["address"])
    (DATA / "email_study.json").write_text(json.dumps({"ran_at": ran_at, "summary": summary, "rows": rows}, indent=1),
                                           encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()

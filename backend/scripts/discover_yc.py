"""Step 1 of sourcing: shortlist Indian startups from the open yc-oss dataset.

Source: https://yc-oss.github.io/api/companies/all.json (an MIT-licensed static mirror
of YC's public directory). We read it instead of YC's own /companies?query pages
because YC's robots.txt disallows those query URLs.

The filter is the one written in the methodology doc:
  India location, active, team <= 50, batch 2021+, and AI / dev tools / agents /
  infra / robotics in the description. It writes a candidate CSV that a human
  (me) reviews; the reviewed list lives in data/startups.csv.

Usage: python backend/scripts/discover_yc.py [--refresh]
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "yc_oss_all.json"
OUT = ROOT / "data" / "raw" / "yc_india_candidates.csv"
URL = "https://yc-oss.github.io/api/companies/all.json"

THEMES = {
    "agents": r"\bagent(s|ic)?\b|ai employee|ai coworker|autonomous",
    "voice": r"\bvoice\b|phone ai|calls?\b|speech",
    "devtools": r"developer|api\b|\bsdk\b|production|observability|debug|devops|open[- ]source",
    "infra": r"infrastructure|gpu|inference|compute|data ?cent",
    "evals": r"\beval|reinforcement learning|benchmark|annotation",
    "robotics": r"robot|drone|uav|physical ai|warehouse|factory|autonomous",
    "vision": r"camera|vision|video",
    "llm": r"\bllm|generative|\bai\b|machine learning|models?\b",
}
EXCLUDE = r"loan|lending|insurance|grocery|credit card|wealth|stocks|marriage|diagnostic|food"


def batch_year(batch: str | None) -> int:
    m = re.search(r"(\d{4})", batch or "")
    return int(m.group(1)) if m else 0


def themes_for(text: str) -> list[str]:
    return [k for k, pat in THEMES.items() if re.search(pat, text, re.I)]


def main() -> None:
    if "--refresh" in sys.argv or not RAW.exists():
        import httpx

        RAW.parent.mkdir(parents=True, exist_ok=True)
        RAW.write_text(httpx.get(URL, timeout=60).text, encoding="utf-8")
    companies = json.loads(RAW.read_text(encoding="utf-8"))
    rows = []
    for c in companies:
        loc = (c.get("all_locations") or "") + " " + " ".join(c.get("regions") or [])
        if c.get("status") != "Active" or not re.search(r"\bIndia\b", loc):
            continue
        size = c.get("team_size") or 0
        if size > 50 or batch_year(c.get("batch")) < 2021:
            continue
        text = " ".join([c.get("one_liner") or "", c.get("long_description") or "", " ".join(c.get("tags") or [])])
        if re.search(EXCLUDE, text, re.I):
            continue
        th = themes_for(text)
        core = [t for t in th if t != "llm"]
        if not core:
            continue
        rows.append({
            "slug": c["slug"], "name": c["name"], "batch": c.get("batch"), "team_size": size,
            "hiring": c.get("isHiring"), "locations": c.get("all_locations"), "website": c.get("website"),
            "one_liner": c.get("one_liner"), "themes": ";".join(th), "yc_url": c.get("url"),
        })
    rows.sort(key=lambda r: (-batch_year(r["batch"]), r["slug"]))
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(companies)} companies scanned, {len(rows)} candidates -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

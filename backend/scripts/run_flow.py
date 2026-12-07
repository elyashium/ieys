"""Run the whole flow through the real API and write a readable report: profile -> rank -> research -> pitch -> send.

Usage: python backend/scripts/run_flow.py --github elyashium --site https://ashishh.site --out report.md [--n 5]
Uses data/demo_cv.txt unless --cv is given. Sending stays in dry mode unless you set it in Settings.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient  # noqa: E402

from app.config import DATA  # noqa: E402
from app.main import app  # noqa: E402

ANSWERS = {"q1": "grew up in Delhi, studying in Greater Noida",
           "q2": "building drones and voice agents, hackathons",
           "q3": "a small team building agents, voice or developer tools"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cv", default=str(DATA / "demo_cv.txt"))
    ap.add_argument("--github", default="")
    ap.add_argument("--site", default="")
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--companies", default="", help="comma list of company names to write to (default: top ranked, one per company)")
    ap.add_argument("--to", default="me@example.com")
    ap.add_argument("--out", default="flow_report.md")
    a = ap.parse_args()
    c = TestClient(app)
    out: list[str] = []
    t0 = time.time()
    health = c.get("/api/health").json()
    out.append(f"# ieys run, {time.strftime('%Y-%m-%d %H:%M')}\n\nwriter: **{health['model']}** · send mode: {health['send_mode']}\n")

    cv = Path(a.cv)
    parsed = (c.post("/api/profile/parse", files={"file": (cv.name, cv.read_bytes(), "application/pdf")}) if cv.suffix == ".pdf"
              else c.post("/api/profile/parse", data={"text": cv.read_text(encoding="utf-8")})).json()
    links = [x for x in [a.github and f"github.com/{a.github}", a.site] if x]
    enriched = c.post("/api/profile/enrich", json={"facts": parsed["facts"], "links": links}).json()
    facts = enriched["facts"]
    out.append("## 1. what ieys read\n")
    out.append("\n".join(f"- {n}" for n in enriched["notes"]))
    for f in facts:
        if f["kind"] == "project":
            v = f["value"]
            out.append(f"- **{v['name']}** ({f['origin']['type']}, {v.get('role', 'built')}): {v['summary']}"
                       + (f" · {v.get('repo') or v.get('url')}" if (v.get('repo') or v.get('url')) else ""))
    pv = c.post("/api/profile/confirm", json={"facts": facts, "answers": ANSWERS, "source_name": cv.name, "prefs": {
        "themes": ["agents", "voice", "evals", "devtools", "drones", "robotics", "vision"],
        "cities": ["Bengaluru", "New Delhi"], "remote_ok": True, "max_team_size": 50, "pay_floor_month": 25000}}).json()
    out.append(f"\nconfirmed as profile v{pv['version']}.\n")

    people = c.get("/api/people").json()["people"]
    out.append(f"## 2. ranked: {len(people)} founders\n")
    out += [f"{p['rank']}. {p['name']}, {p['company']} ({p['score']}): {p['reasons'][0]['reason'] if p['reasons'] else ''}"
            for p in people[:10]]
    wanted = [x.strip().lower() for x in a.companies.split(",") if x.strip()]
    picks, seen = [], set()
    for p in people:
        if (wanted and p["company"].lower() not in wanted) or p["company"] in seen:
            continue
        seen.add(p["company"])
        picks.append(p)
        if len(picks) >= a.n:
            break

    c.put("/api/settings", json={"my_addresses": a.to})
    out.append("\n## 3. research and pitches\n")
    for p in picks:
        t = time.time()
        d = c.post("/api/drafts", json={"person_id": p["person_id"], "pitch": True}).json()
        r = c.get(f"/api/research/{p['startup_id']}").json()
        b = r["brief"]
        cur = d["current"]
        sn = {s["id"]: s for s in r["snippets"]}
        out.append(f"### {p['name']} · {p['company']} (score {p['score']})\n")
        out.append(f"research: {r['origin']} ({r['model']}), {r['pages_read']} sources, {r['seconds']}s"
                   + (f"; read {', '.join(n.replace('read ', '') for n in r['notes'] if n.startswith('read'))}" if r["notes"] else ""))
        out.append(f"\n- **product:** {b['product']}\n- **customers:** {b['customers'] or 'not stated'}")
        for key in ("signals", "challenges"):
            for it in b[key]:
                s = sn.get(it["source"])
                out.append(f"- *{key[:-1]}:* {it['point']} [{it['source']}{' · ' + s['url'] if s else ''}]")
        for o in b["offers"]:
            out.append(f"- *offer:* {o['offer']} (because {o['because']}; {o['my_fact']})")
        if r["dropped"]:
            out.append(f"- dropped {len(r['dropped'])} uncited point(s): " + "; ".join(r["dropped"][:3]))
        rep = cur["report"]
        out.append(f"\n**subject:** {cur['subject']}\n\n```\n{cur['body']}\n```\n")
        out.append(f"written by: {cur['origin']} · checks: {'pass' if rep['ok'] else 'FAIL ' + '; '.join(e['message'] for e in rep['errors'])}"
                   f" · {rep['words']} words · {round(time.time() - t, 1)}s")
        s = c.post(f"/api/drafts/{d['id']}/send", json={"to": a.to})
        out.append(f"\nsend: {s.json().get('detail') if s.status_code == 200 else s.json()}\n")
    out.append(f"\ntotal {round(time.time() - t0)}s")
    Path(a.out).write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {a.out} in {round(time.time() - t0)}s")


if __name__ == "__main__":
    main()

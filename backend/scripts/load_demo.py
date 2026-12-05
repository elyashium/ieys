"""Load a demo profile (data/demo_cv.txt) and a few drafts into the runtime DB, through the real API code.

For a reviewer who wants to click through without uploading a CV. It does exactly what the UI does:
parse -> confirm -> rank -> draft -> edit -> dry .eml -> tracker events. Nothing is sent anywhere.

Usage: python backend/scripts/load_demo.py      (uses .data/ or $RUNTIME_DIR)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient  # noqa: E402

from app.config import DATA  # noqa: E402
from app.main import app  # noqa: E402

PROJECT_LINKS = {"NERV": "https://nerv-theta.vercel.app/", "evaluator.ai": "https://evaluator-ai-coral.vercel.app/",
                 "SKYDRA": "https://github.com/Skydra-Drone", "SCOUT": "https://github.com/elyashium/SCOUT"}
ANSWERS = {"q1": "grew up in Delhi, studying in Greater Noida",
           "q2": "building drones and voice agents, hackathons",
           "q3": "a small team building agents or developer tools"}
PREFS = {"themes": ["agents", "voice", "evals", "devtools", "drones", "robotics"],
         "cities": ["Bengaluru", "Delhi", "Gurugram", "Noida"], "remote_ok": True,
         "max_team_size": 50, "pay_floor_month": 25000}


def main() -> None:
    c = TestClient(app)
    parsed = c.post("/api/profile/parse", data={"text": (DATA / "demo_cv.txt").read_text(encoding="utf-8")}).json()
    for f in parsed["facts"]:
        if f["kind"] == "project":
            f["value"]["url"] = PROJECT_LINKS.get(f["value"]["name"], "")
    pv = c.post("/api/profile/confirm", json={"facts": parsed["facts"], "answers": ANSWERS, "prefs": PREFS,
                                              "source_name": "demo_cv.txt"}).json()
    people = c.get("/api/people").json()["people"]
    print(f"profile v{pv['version']}: {len(people)} founders ranked")
    picks = [next(p for p in people if p["company"] == n) for n in ("Bolna AI", "Kalam Labs", "FlytBase", "Optifye.ai")]
    ids = [c.post("/api/drafts", json={"person_id": p["person_id"]}).json()["id"] for p in picks]
    d = c.get(f"/api/drafts/{ids[0]}").json()["current"]
    c.put(f"/api/drafts/{ids[0]}", json={"subject": d["subject"],
                                         "body": d["body"].replace("would a short call next week be useful?",
                                                                   "open to a short chat about it?")})
    c.post(f"/api/drafts/{ids[0]}/send")
    c.post(f"/api/drafts/{ids[1]}/send")
    c.post(f"/api/drafts/{ids[1]}/mark-sent", json={"kind": "marked_sent", "detail": "demo: sent from my own mail client"})
    print(f"drafts {ids}; tracker: {c.get('/api/outreach').json()['stats']}")


if __name__ == "__main__":
    main()

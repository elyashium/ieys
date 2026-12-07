"""Every test run gets a fresh runtime folder (copy of the committed seed), so tests never touch .data/."""
import os
import shutil
import sys
import tempfile
from pathlib import Path

RUNTIME = Path(tempfile.mkdtemp(prefix="ieys-test-"))
os.environ["RUNTIME_DIR"] = str(RUNTIME)
os.environ["LLM_ENABLED"] = "off"          # tests must be deterministic and must not need Ollama
os.environ["SEND_MODE"] = "dry"
os.environ["RESEARCH_LIVE"] = "off"       # research reads committed sources only; no network in tests
os.environ.pop("TEST_RECIPIENT", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DEMO_CV = (ROOT / "data" / "demo_cv.txt").read_text(encoding="utf-8")
ANSWERS = {"q1": "grew up in Delhi, studying in Greater Noida",
           "q2": "building drones and voice agents, hackathons",
           "q3": "a small team building agents or developer tools"}
PREFS = {"themes": ["agents", "voice", "evals", "devtools", "drones", "robotics"],
         "cities": ["Bengaluru", "Delhi", "Gurugram", "Noida"], "remote_ok": True,
         "max_team_size": 50, "pay_floor_month": 25000}


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app)


@pytest.fixture(scope="session")
def confirmed(client):
    parsed = client.post("/api/profile/parse", data={"text": DEMO_CV}).json()
    links = [{"id": "l1", "kind": "link", "value": {"label": "portfolio", "url": "https://ashishh.site"},
              "inferred": False, "origin": {"type": "cv", "page": 1, "section": "header", "excerpt": "ashishh.site"}}]
    facts = [f for f in parsed["facts"] if f["kind"] != "link"] + links
    for f in facts:     # give projects a link, as the user would on the confirm screen
        if f["kind"] == "project":
            f["value"]["url"] = "https://github.com/elyashium/" + f["value"]["name"].replace(".", "-")
    return client.post("/api/profile/confirm", json={"facts": facts, "answers": ANSWERS, "prefs": PREFS,
                                                     "source_name": "demo_cv.txt"}).json()

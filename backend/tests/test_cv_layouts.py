"""Real PDFs in the layouts students actually use, printed from tests/fixtures/cv_src/*.html.
The people in them are made up; the layouts are the point: a one-column LaTeX-style CV with "Name | stack" project
lines, a modern one with "Name – description" projects and unusual headings, an academic one with a table and
"Name: description" projects, and a two-column template whose headings come out letter-spaced ("W H AT  I ' V E")."""
from pathlib import Path

import pytest

from app import profile

FIX = Path(__file__).parent / "fixtures"


def _parse(name: str) -> dict:
    pdf = profile.read_pdf((FIX / f"{name}.pdf").read_bytes())
    return profile.parse(pdf["pages"], pdf["links"])


def _vals(p: dict, kind: str) -> list:
    return [f["value"] for f in p["facts"] if f["kind"] == kind]


@pytest.mark.parametrize("name,projects,company,institution", [
    ("jake", {"Saarthi", "Ledgerlens", "Drishti"}, "Northwind Analytics", "Vellore Institute of Technology"),
    ("modern", {"Shipwright", "Inboxzero bot", "Fieldnotes"}, "Brightpath Logistics", "Pune Institute of Computer Technology"),
    ("academic", {"Autonomous Quadcopter Landing", "Grid Fault Classifier"}, "Skyward Aero Systems", "National Institute of Technology"),
    ("twocol", {"Kadal", "SignBridge"}, "Tidewater Labs", "Cochin University of Science and Technology"),
])
def test_every_layout_yields_projects_work_school_and_skills(name, projects, company, institution):
    p = _parse(name)
    assert p["missing"] == []
    assert {v["name"] for v in _vals(p, "project")} == projects
    assert all(v["summary"] for v in _vals(p, "project"))            # a project always says what it is
    assert company in {v["company"] for v in _vals(p, "experience")}
    assert all(v["role"] for v in _vals(p, "experience"))
    assert institution in {v["institution"] for v in _vals(p, "education")}
    assert len(_vals(p, "skill")) >= 4


def test_stack_lines_and_team_work_are_read():
    p = _parse("jake")
    by = {v["name"]: v for v in _vals(p, "project")}
    assert by["Saarthi"]["stack"][:2] == ["Python", "Whisper"]
    assert by["Drishti"]["role"] == "worked on"                  # "built with a team of four"
    assert "voice" in by["Saarthi"]["themes"]


def test_ligatures_and_wrapped_lines_are_joined():
    p = _parse("academic")
    landing = next(v for v in _vals(p, "project") if v["name"].startswith("Autonomous"))
    assert "OpenCV, worked with a team of three" in landing["summary"]
    assert landing["role"] == "worked on"
    assert "C" in _vals(p, "skill")


def test_hobbies_and_summary_become_interests():
    interests = {str(v).lower() for v in _vals(_parse("modern"), "interest")}
    assert {"chess", "devtools", "automation"} <= interests


def test_spoken_languages_are_not_skills():
    assert "Malayalam" not in _vals(_parse("twocol"), "skill")

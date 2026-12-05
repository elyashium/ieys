from conftest import DEMO_CV

from app import profile


def test_parser_extracts_the_facts_matching_needs():
    p = profile.parse([DEMO_CV])
    kinds = {f["kind"] for f in p["facts"]}
    assert {"name", "education", "experience", "skill", "project"} <= kinds
    assert p["missing"] == []
    edu = next(f for f in p["facts"] if f["kind"] == "education")["value"]
    assert edu["institution"] == "GL Bajaj Institute of Technology and Management"
    assert edu["degree"].startswith("B.Tech")
    exp = next(f for f in p["facts"] if f["kind"] == "experience")["value"]
    assert (exp["role"], exp["company"]) == ("Fullstack Developer", "Paramount Merchant Navy")


def test_projects_keep_their_origin_and_themes():
    p = profile.parse([DEMO_CV])
    projects = {f["value"]["name"]: f for f in p["facts"] if f["kind"] == "project"}
    assert set(projects) == {"NERV", "evaluator.ai", "SKYDRA", "SCOUT"}
    assert "voice" in projects["NERV"]["value"]["themes"]
    assert "drones" in projects["SKYDRA"]["value"]["themes"]
    assert projects["NERV"]["origin"]["section"] == "projects"
    assert "NERV" in projects["NERV"]["origin"]["excerpt"]


def test_skills_do_not_split_inside_parentheses():
    skills = [f["value"] for f in profile.parse([DEMO_CV])["facts"] if f["kind"] == "skill"]
    assert "AWS (EC2, SQS, S3)" in skills


def test_inferred_interests_are_marked_inferred():
    interests = [f for f in profile.parse([DEMO_CV])["facts"] if f["kind"] == "interest"]
    assert interests and all(f["inferred"] for f in interests)


def test_scanned_pdf_without_text_is_refused(client):
    r = client.post("/api/profile/parse", files={"file": ("scan.pdf", _blank_pdf(), "application/pdf")})
    assert r.status_code == 422 and "paste" in r.json()["detail"]


def _blank_pdf() -> bytes:
    import io
    from pypdf import PdfWriter
    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def test_team_projects_are_not_claimed_as_solo_work():
    projects = {f["value"]["name"]: f["value"] for f in profile.parse([DEMO_CV])["facts"] if f["kind"] == "project"}
    assert projects["SKYDRA"]["role"] == "worked on"
    assert projects["SCOUT"]["role"] == "built"

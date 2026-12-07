"""Background step: read a CV (PDF or pasted text) into editable candidate facts, then compile the
confirmed facts into a small typed "profile kernel" that starts every drafting step.

The deterministic parser always runs first. The local model (if any) is asked only about fields the
parser could not fill, and its answers come back marked inferred so the user sees and confirms them.
Every candidate fact carries its origin: page, section and the words it came from.
"""
from __future__ import annotations

import io
import re
import time
import uuid
from typing import Any

from pypdf import PdfReader

from . import llm
from .vocab import themes_in

HEADINGS = {
    "summary", "profile", "about", "about me", "objective", "skills", "technical skills", "core skills", "expertise",
    "experience", "work experience", "professional experience", "employment", "built at work", "projects",
    "projects i've built", "personal projects", "education", "awards", "achievements", "awards and extracurriculars",
    "extracurriculars", "certifications", "links", "interests", "publications", "open source", "leadership",
    "positions of responsibility", "activities",
}
DATE_RANGE = re.compile(
    r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{4}|\d{4})\s*[–—-]\s*"
    r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{4}|\d{4}|present|current|now)", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"(\+?\d[\d\s-]{8,}\d)")
URL = re.compile(r"https?://[^\s)\]|,]+|(?:github\.com|linkedin\.com|[\w-]+\.(?:site|dev|io|me|app))/?[^\s)\]|,]*", re.I)
SCHOOL_WORDS = re.compile(r"institute|university|college|school|iit|nit|bits|iiit|academy", re.I)
BULLET = re.compile(r"^\s*[•·▪\-*◦]\s*")


def _fid() -> str:
    return uuid.uuid4().hex[:8]


def _fact(kind: str, value: Any, page: int | None, section: str, excerpt: str, inferred: bool = False,
          origin: str = "cv") -> dict:
    return {"id": _fid(), "kind": kind, "value": value, "inferred": inferred,
            "origin": {"type": origin, "page": page, "section": section, "excerpt": excerpt.strip()[:240]}}


# --- PDF ---------------------------------------------------------------------------------------
def read_pdf(data: bytes) -> dict:
    """Text per page plus every link annotation with the text line it sits on."""
    reader = PdfReader(io.BytesIO(data))
    pages, links = [], []
    for pno, page in enumerate(reader.pages, start=1):
        frags: list[tuple[float, str]] = []

        def visit(text, cm, tm, fd, fs, frags=frags):
            if text.strip():
                frags.append((tm[5] * cm[3] + cm[5] if cm[3] else tm[5], text))

        text = page.extract_text(visitor_text=visit) or ""
        pages.append(text)
        for a in page.get("/Annots", []) or []:
            a = a.get_object()
            uri = (a.get("/A") or {}).get("/URI")
            if not uri or str(uri).startswith(("mailto:", "tel:")):
                continue
            y1, y2 = float(a["/Rect"][1]), float(a["/Rect"][3])
            line = " ".join(t for y, t in frags if y1 - 4 <= y <= y2 + 4).strip()
            links.append({"url": str(uri), "page": pno, "line": re.sub(r"\s+", " ", line)[:200]})
    return {"pages": pages, "links": links}


def label_for(url: str) -> str:
    u = url.lower()
    if "linkedin.com" in u:
        return "linkedin"
    if re.search(r"github\.com/[^/]+/?$", u):
        return "github"
    if "github.com" in u:
        return "repo"
    if any(h in u for h in ("leetcode", "geeksforgeeks")):
        return "profile"
    return "site"


# --- sections ------------------------------------------------------------------------------------
def split_sections(pages: list[str]) -> list[dict]:
    """[{section, page, lines}] with the header block as section 'header'."""
    out = [{"section": "header", "page": 1, "lines": []}]
    for pno, text in enumerate(pages, start=1):
        for raw in text.splitlines():
            line = raw.strip()
            if not line or re.fullmatch(r"page \d+ of \d+", line, re.I):
                continue
            key = line.lower().rstrip(":")
            if key in HEADINGS:
                out.append({"section": key, "page": pno, "lines": []})
            else:
                out[-1]["lines"].append((pno, line))
    return out


def _join_wrapped(lines: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """PDF text wraps long lines. Glue a continuation onto the previous line."""
    merged: list[tuple[int, str]] = []
    for pno, line in lines:
        looks_like_heading = "[" in line and len(line) < 110        # "NERV, AI interviewer [Live Link] [GitHub]"
        cont = merged and not BULLET.match(line) and not DATE_RANGE.search(line) and not looks_like_heading and (
            line[:1].islower() or merged[-1][1].rstrip().endswith((",", "/", "&", "(")) or
            (not re.search(r"[.:)\]]$", merged[-1][1].rstrip()) and BULLET.match(merged[-1][1])))
        if cont:
            merged[-1] = (merged[-1][0], merged[-1][1].rstrip() + " " + line)
        else:
            merged.append((pno, line))
    return merged


# --- parse -----------------------------------------------------------------------------------------
def parse(pages: list[str], links: list[dict] | None = None) -> dict:
    t0 = time.time()
    links = links or []
    secs = split_sections(pages)
    facts: list[dict] = []
    full = "\n".join(pages)

    # header: name, contact, location, profile links
    header = secs[0]["lines"][:6] if secs[0]["lines"] else []
    if header:
        first = header[0][1]
        if 1 < len(first.split()) <= 4 and not EMAIL.search(first):
            facts.append(_fact("name", first, 1, "header", first))
    if m := EMAIL.search(full):
        facts.append(_fact("email", m.group(0), 1, "header", m.group(0)))
    head_text = " ".join(l for _, l in header)
    if m := PHONE.search(head_text):
        facts.append(_fact("phone", re.sub(r"\s+", " ", m.group(1)).strip(), 1, "header", m.group(1)))
    for _, line in header:       # per line, so the end of the name line cannot join the city ("Singh Noida")
        if m := re.search(r"\b([A-Z][a-z]+(?: [A-Z][a-z]+)?),\s*(India|[A-Z]{2})\b", line):
            facts.append(_fact("location", m.group(1), 1, "header", m.group(0)))
            break
    seen_urls = set()
    head_tokens = set(re.findall(r"[a-z0-9]{3,}", head_text.lower()))
    for ln in links:
        lab = label_for(ln["url"])
        in_header = ln["page"] == 1 and len(head_tokens & set(re.findall(r"[a-z0-9]{3,}", ln["line"].lower()))) >= 2
        if in_header and lab in ("linkedin", "github", "site"):
            if ln["url"] not in seen_urls:
                seen_urls.add(ln["url"])
                facts.append(_fact("link", {"label": "portfolio" if lab == "site" else lab, "url": ln["url"]},
                                   ln["page"], "header", ln["url"]))
    for m in re.finditer(r"(?:portfolio|website)\s*:\s*(\S+)", full, re.I):
        url = m.group(1).rstrip(".,")
        url = url if url.startswith("http") else "https://" + url
        if url not in seen_urls and "." in url:
            seen_urls.add(url)
            facts.append(_fact("link", {"label": "portfolio", "url": url}, None, "links", m.group(0)))

    for sec in secs[1:]:
        name, lines = sec["section"], _join_wrapped(sec["lines"])
        if name in ("skills", "technical skills", "core skills"):
            grouped: list[tuple[int, str]] = []
            for pno, line in sec["lines"]:              # a skills line without "Label:" continues the previous one
                if grouped and ":" not in line:
                    grouped[-1] = (grouped[-1][0], grouped[-1][1].rstrip() + " " + line)
                else:
                    grouped.append((pno, line))
            for pno, line in grouped:
                body = line.split(":", 1)[1] if ":" in line else line
                for s in re.split(r"[,;|](?![^(]*\))", body):     # do not split inside parentheses
                    s = re.sub(r"\s+", " ", s).strip(" .")
                    if 1 < len(s) <= 40:
                        facts.append(_fact("skill", s, pno, name, line))
        elif name in ("education",):
            for pno, line in lines:
                if BULLET.match(line) or not SCHOOL_WORDS.search(line):
                    continue
                dates = DATE_RANGE.search(line)
                rest = line[:dates.start()].strip(" ,") if dates else line
                inst, _, degree = rest.partition(",")
                facts.append(_fact("education", {"institution": inst.strip(), "degree": degree.strip(),
                                                  "dates": dates.group(0) if dates else ""}, pno, name, line))
        elif name in ("experience", "work experience", "professional experience", "employment", "built at work"):
            for pno, line in lines:
                if BULLET.match(line) or line.lower().startswith("tech stack"):
                    continue
                dates = DATE_RANGE.search(line)
                if not dates:
                    continue
                head = line[:dates.start()].strip(" ,|")
                role, _, company = head.partition(",")
                if not company:
                    company, role = head, ""
                facts.append(_fact("experience", {"role": role.strip(), "company": company.strip(),
                                                   "dates": dates.group(0)}, pno, name, line))
        elif name in ("projects", "projects i've built", "personal projects"):
            current = None
            for pno, line in lines:
                if line.lower().lstrip("• ").startswith("tech stack"):
                    if current:
                        current["value"]["stack"] = [s.strip(" .") for s in line.split(":", 1)[-1].split(",") if s.strip()]
                    continue
                if BULLET.match(line):
                    if current and len(current["value"]["details"]) < 3:
                        current["value"]["details"].append(BULLET.sub("", line)[:220])
                    continue
                # a project heading: "Name, short description [Live Link] [GitHub]"
                clean = re.sub(r"\[[^\]]*\]", "", line).strip()
                pname, _, summary = clean.partition(",")
                if not pname or len(pname) > 60:
                    continue
                urls = [l["url"] for l in links if l["page"] == pno and pname.strip()[:12].lower() in l["line"].lower()]
                current = _fact("project", {"name": pname.strip(), "summary": summary.strip(),
                                            "url": next((u for u in urls if "github.com" not in u), urls[0] if urls else ""),
                                            "repo": next((u for u in urls if "github.com" in u), ""),
                                            "stack": [], "details": []}, pno, name, line)
                facts.append(current)
        elif name in ("awards", "achievements", "awards and extracurriculars", "extracurriculars",
                      "positions of responsibility", "leadership", "activities"):
            for pno, line in lines:
                txt = BULLET.sub("", line)
                if len(txt) > 8:
                    facts.append(_fact("award", txt[:240], pno, name, line))
        elif name == "interests":
            for pno, line in lines:
                for s in re.split(r",|;", BULLET.sub("", line)):
                    if s.strip():
                        facts.append(_fact("interest", s.strip(), pno, name, line))

    # project themes, then interests inferred from them (marked inferred: the user confirms or removes)
    for f in facts:
        if f["kind"] == "project":
            v = f["value"]
            v["themes"] = themes_in(" ".join([v["name"], v["summary"], " ".join(v["stack"]), " ".join(v["details"])]))
            # "i built" must be true: team projects default to "worked on"; the user can change it
            team = re.search(r"team|co-built|co-founded|\d+[- ](?:member|person)|we",
                             " ".join([f["origin"]["excerpt"], v["summary"], " ".join(v["details"])]), re.I)
            v["role"] = "worked on" if team else "built"
    inferred = sorted({t for f in facts if f["kind"] == "project" for t in f["value"]["themes"] if t != "llm"})
    for t in inferred:
        src = next(f for f in facts if f["kind"] == "project" and t in f["value"]["themes"])
        facts.append(_fact("interest", t, src["origin"]["page"], "inferred from projects",
                           f"{src['value']['name']}: {src['value']['summary']}", inferred=True))

    missing = [k for k in ("name", "education", "experience", "skill", "project") if not any(f["kind"] == k for f in facts)]
    return {"facts": facts, "missing": missing, "seconds": round(time.time() - t0, 3), "pages": len(pages)}


def parse_with_model(parsed: dict, text: str) -> tuple[dict, dict | None]:
    """Ask the local model ONLY for fields the parser could not fill. Returns (parsed, run_record)."""
    if not parsed["missing"] or not llm.available():
        return parsed, None
    schema = {"type": "object", "properties": {
        "education": {"type": "array", "items": {"type": "object", "properties": {
            "institution": {"type": "string"}, "degree": {"type": "string"}, "dates": {"type": "string"},
            "excerpt": {"type": "string"}}, "required": ["institution", "excerpt"]}},
        "experience": {"type": "array", "items": {"type": "object", "properties": {
            "role": {"type": "string"}, "company": {"type": "string"}, "dates": {"type": "string"},
            "excerpt": {"type": "string"}}, "required": ["company", "excerpt"]}},
    }}
    want = [m for m in parsed["missing"] if m in ("education", "experience")]
    if not want:
        return parsed, None
    prompt = (f"From this CV text, extract only: {', '.join(want)}. Copy an exact supporting excerpt for every item. "
              f"If a field is not present, return an empty list. Do not guess.\n\nCV:\n{text[:6000]}")
    out, run = llm.generate_json(prompt, schema, step="parse_cv")
    if out:
        for k in want:
            for item in out.get(k, []) or []:
                ex = item.pop("excerpt", "")
                if ex and ex.lower()[:30] in text.lower():         # keep only answers we can find in the CV
                    parsed["facts"].append(_fact(k, item, None, "model", ex, inferred=True, origin="model"))
        parsed["missing"] = [m for m in parsed["missing"] if not any(f["kind"] == m for f in parsed["facts"])]
    return parsed, run


QUESTIONS = [
    {"id": "q1", "text": "where did you grow up, and where did you study?"},
    {"id": "q2", "text": "what do you spend real time on outside work or class?"},
    {"id": "q3", "text": "what kind of startup do you want to join?"},
]


def compile_kernel(facts: list[dict], answers: dict, prefs: dict) -> dict:
    """Confirmed facts + answers + preferences -> the typed kernel every prompt starts from."""
    by = lambda k: [f for f in facts if f["kind"] == k]  # noqa: E731
    first = lambda k: (by(k)[0]["value"] if by(k) else "")  # noqa: E731
    links = {f["value"]["label"]: f["value"]["url"] for f in by("link")}
    answer_text = " ".join(answers.get(q["id"], "") for q in QUESTIONS)
    interests = sorted({str(f["value"]).lower() for f in by("interest")} |
                       {t for t in themes_in(answers.get("q2", "") + " " + answers.get("q3", "")) if t != "llm"})
    places = [first("location")] if first("location") else []
    for m in re.finditer(r"\b(?:in|at|from)\s+([A-Z][a-z]+(?: [A-Z][a-z]+)?)", answers.get("q1", "")):
        places.append(m.group(1))
    return {
        "name": first("name"), "email": first("email"), "phone": first("phone"), "location": first("location"),
        "links": links, "portfolio": links.get("portfolio") or links.get("site") or "",
        "education": [f["value"] | {"fact_id": f["id"]} for f in by("education")],
        "experience": [f["value"] | {"fact_id": f["id"]} for f in by("experience")],
        "skills": [f["value"] for f in by("skill")],
        "projects": [f["value"] | {"fact_id": f["id"]} for f in by("project")],
        "awards": [f["value"] for f in by("award")],
        "interests": interests,
        "places": sorted(set(places)),
        "answers": answers,
        "answer_themes": themes_in(answer_text),
        "preferences": {
            "themes": prefs.get("themes") or [],
            "cities": prefs.get("cities") or [],
            "remote_ok": bool(prefs.get("remote_ok", True)),
            "max_team_size": int(prefs.get("max_team_size") or 50),
            "pay_floor_month": int(prefs.get("pay_floor_month") or 25000),
        },
    }

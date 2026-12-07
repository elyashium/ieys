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
import unicodedata
import uuid
from typing import Any

from pypdf import PdfReader

from . import llm
from .vocab import themes_in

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
# A heading is a short line that names a section. CVs word them a hundred ways ("KEY PROJECTS", "Work History",
# "Skills & Tools", "ACADEMIC DETAILS"), so a heading is matched by what it says, in this order, not by exact text.
SECTION_WORDS = [
    ("projects", r"project|open source|portfolio|i'?ve (?:built|made)|side work|creations"),
    ("experience", r"experience|employment|work history|internship|career|professional|built at work|work$"),
    ("education", r"education|academic|qualification|schooling|stud(?:y|ies)$"),
    ("skills", r"skill|technolog|tools|toolkit|tech stack|competenc|expertise|programming|stack$"),
    ("spoken", r"^languages?( known| spoken)?$"),
    ("awards", r"award|achievement|honou?r|extra|activit|leadership|responsibilit|volunteer|club|hackathon"),
    ("interests", r"interest|hobbi|passion"),
    ("summary", r"summary|profile|about|objective|introduction"),
    ("certifications", r"certif|course"),
    ("publications", r"publication|paper|research"),
    ("links", r"^links?$|contact|social"),
]
DATE_RANGE = re.compile(
    r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?,?\s+\d{4}|\d{1,2}/\d{4}|\d{4})\s*(?:[–—-]|to)\s*"
    r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?,?\s+\d{4}|\d{1,2}/\d{4}|\d{4}|present|current|now|ongoing)", re.I)
ONE_DATE = re.compile(r"\(?\b(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?,?\s+)?(?:19|20)\d{2}\b\)?", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"(\+?\d[\d\s-]{8,}\d)")
URL = re.compile(r"https?://[^\s)\]|,]+|(?:github\.com|linkedin\.com|[\w-]+\.(?:site|dev|io|me|app))/?[^\s)\]|,]*", re.I)
SCHOOL_WORDS = re.compile(r"institute|university|college|school|\biit\b|\bnit\b|\bbits\b|\biiit\b|academy|vidyalaya", re.I)
DEGREE_WORDS = re.compile(r"\b(?:b\.?\s?tech|b\.?\s?e\b|b\.?\s?sc|bsc|b\.?\s?com|bca|mca|m\.?\s?tech|m\.?\s?sc|m\.?\s?s\b|mba|ph\.?\s?d|"
                          r"bachelor|master|diploma|class (?:x|xii|10|12)|cbse|icse|hsc|ssc|b\.?\s?des|integrated)", re.I)
ROLE_WORDS = re.compile(r"intern|engineer|developer|assistant|analyst|lead|manager|founder|researcher|designer|scientist|"
                        r"consultant|associate|fellow|trainee|architect|programmer|head|member|volunteer|freelance|sde|swe", re.I)
PLACE = re.compile(r",?\s*\b(?:remote|india|bengaluru|bangalore|mumbai|pune|delhi|new delhi|noida|gurugram|gurgaon|hyderabad|"
                   r"chennai|kolkata|ahmedabad|jaipur|vellore|[A-Z][a-z]+,\s*(?:India|[A-Z]{2}))\b\.?$", re.I)
BULLET = re.compile(r"^\s*[•·▪\-*◦●○■□➢➤►▸✓✔–]\s*")
FIELD_THEN_SCHOOL = re.compile(r"^((?:[A-Z][a-z]+ |and |& )*?(?:Engineering|Science|Sciences|Commerce|Arts|Design|Mathematics|Physics|"
                               r"Chemistry|Economics|Applications|Electronics))\s+([A-Z].*\b(?:Institute|University|College|School|Academy)\b.*)$")
STACK_PREFIX = re.compile(r"^(?:tech(?:nologies)?(?: stack)?|stack|tools|built with|technologies used)\s*:", re.I)


def _norm(text: str) -> str:
    """Ligatures (ﬁ ﬂ), odd spaces and dashes from PDF fonts become plain text."""
    return unicodedata.normalize("NFKC", text).replace(" ", " ")


def section_of(line: str) -> str | None:
    """The section a heading line opens, or None when the line is content."""
    raw = BULLET.sub("", line).strip().rstrip(":").strip()
    if not raw or len(raw) > 48 or re.search(r"\d|@|https?:|[,;:]", raw) or raw.endswith("."):
        return None
    toks = raw.split()
    if len(toks) >= 3 and sum(len(t) <= 2 for t in toks) >= 0.8 * len(toks):     # "P R O J E C T S", "W H AT  I ' V E"
        raw = " ".join(w.replace(" ", "") for w in re.split(r"\s{2,}", raw))
        if " " not in raw.strip() and len(raw) > 12:          # word gaps lost: keep the letters, the keywords still match
            raw = raw.strip()
    key = re.sub(r"[^a-z&'/ ]", " ", raw.lower())
    key = re.sub(r"\s+", " ", key).strip()
    if not key or len(key.split()) > 5:
        return None
    for name, pat in SECTION_WORDS:
        if re.search(pat, key):
            return name
    return None


def split_sections(pages: list[str]) -> list[dict]:
    """[{section, page, lines}] with everything before the first heading as section 'header'.
    "Skills: Python, Go" on one line opens the section and keeps the rest as its first line."""
    out = [{"section": "header", "page": 1, "lines": []}]
    for pno, text in enumerate(pages, start=1):
        for raw in _norm(text).splitlines():
            line = re.sub(r"\s+", " ", raw).strip()
            if not line or re.fullmatch(r"page \d+( of \d+)?", line, re.I):
                continue
            if sec := section_of(raw.strip()):          # before collapsing spaces: "W H AT  I ' V E" keeps its word gaps
                out.append({"section": sec, "page": pno, "lines": []})
                continue
            head, sep, rest = line.partition(":")
            if sep and rest.strip() and len(head) < 30 and out[-1]["section"] in ("header", "summary") and \
                    (sec := section_of(head)) in ("skills", "interests"):
                out.append({"section": sec, "page": pno, "lines": [(pno, rest.strip())]})
                continue
            out[-1]["lines"].append((pno, line))
    return out


def _join_wrapped(lines: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """PDF text wraps long lines. Glue a continuation onto the line it continues."""
    merged: list[tuple[int, str]] = []
    for pno, line in lines:
        prev = merged[-1][1].rstrip() if merged else ""
        hard = BULLET.match(line) or DATE_RANGE.search(line) or STACK_PREFIX.match(line) or SEPS.search(line[:50]) or "[" in line
        weak = _entry_head(line)            # "OpenCV, worked with..." looks like a heading but often is a wrapped line
        cont = merged and not hard and (
            prev.endswith((",", "/", "&", "(", "-", " and", " with", " of", " for", " to", " using", " on", " in")) or
            (len(prev) >= 85 and not re.search(r"[.:)\]]$", prev) and not STACK_PREFIX.match(BULLET.sub("", prev))) or
            (not weak and (line[:1].islower() or
                           (not re.search(r"[.:)\]]$", prev) and BULLET.match(prev) and not line[:1].isupper()))))
        if cont:
            merged[-1] = (merged[-1][0], prev + " " + line)
        else:
            merged.append((pno, line))
    return merged


SEPS = re.compile(r"\s+\|\s+|\s+[–—]\s+|\s+-\s+|:\s+")


def _entry_head(line: str) -> tuple[str, str] | None:
    """A project or role heading: "Saarthi | Python, Whisper", "Shipwright – a CLI that...", "Grid Fault Classifier: CNN on...",
    or the older "NERV, AI interviewer [Live Link]". Returns (name, rest) or None for an ordinary sentence."""
    text = BULLET.sub("", line).strip()
    if STACK_PREFIX.match(text):
        return None
    m = SEPS.search(text)
    if m:
        name = text[:m.start()].strip()
        if 0 < len(name.split()) <= 6 and len(name) <= 48 and not name.endswith(".") and \
                not re.match(r"(?i)(built|wrote|led|made|designed|developed|created|implemented|worked|used|handled|reduced|improved)\b", name):
            return name, text[m.end():].strip()
    name, sep, rest = text.partition(",")
    if sep and len(name) <= 30 and ("[" in text or (len(name.split()) <= 2 and name[:1].isupper())):
        return name.strip(), rest.strip()
    return None


def _strip_dates(s: str) -> str:
    s = DATE_RANGE.sub("", s)
    s = re.sub(r"\(\s*\)", "", s)
    return re.sub(r"\s+", " ", s).strip(" ,|–—-:")


def _stack_in(s: str) -> list[str]:
    parts = [p.strip(" .") for p in re.split(r",|/|\band\b", s) if p.strip(" .")]
    return [p for p in parts if 0 < len(p) <= 28 and len(p.split()) <= 3]


def _role_company(a: str, b: str) -> tuple[str, str]:
    """Two halves of a job line, in whichever order the CV used: role words decide which is the role."""
    a, b = PLACE.sub("", a).strip(" ,|–—-"), PLACE.sub("", b).strip(" ,|–—-")
    if ROLE_WORDS.search(b) and not ROLE_WORDS.search(a):
        return b, a
    return a, b


# --- parse -----------------------------------------------------------------------------------------
def parse(pages: list[str], links: list[dict] | None = None) -> dict:
    t0 = time.time()
    links = links or []
    secs = split_sections(pages)
    facts: list[dict] = []
    pages = [_norm(p) for p in pages]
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
        name, raw_lines = sec["section"], sec["lines"]
        lines = _join_wrapped(raw_lines)
        if name == "skills":
            grouped: list[tuple[int, str]] = []
            for pno, line in raw_lines:                 # a skills line without "Label:" continues the previous one
                line = BULLET.sub("", line)
                if grouped and ":" not in line and (grouped[-1][1].rstrip().endswith((",", "&", "/")) or line[:1].islower()):
                    grouped[-1] = (grouped[-1][0], grouped[-1][1].rstrip() + " " + line)
                else:
                    grouped.append((pno, line))
            for pno, line in grouped:
                body = line.split(":", 1)[1] if ":" in line else line
                for s in re.split(r"[,;|•·](?![^(]*\))", body):     # do not split inside parentheses
                    s = re.sub(r"\s+", " ", s).strip(" .")
                    if (1 < len(s) <= 40 or s in ("C", "R", "Go")) and len(s.split()) <= 5:
                        facts.append(_fact("skill", s, pno, name, line))
        elif name == "education":
            for i, (pno, line) in enumerate(lines):
                if not SCHOOL_WORDS.search(line) or re.match(r"(?i)degree\b.*institut", line):
                    continue
                near = " ".join(l for _, l in lines[max(0, i - 1):i + 2])
                dates = DATE_RANGE.search(line) or DATE_RANGE.search(near)
                body = _strip_dates(BULLET.sub("", line))
                body = re.sub(r"\s+\d{1,2}(?:\.\d{1,2})?\s*(?:/\s*10|%|cgpa|gpa)?$", "", body, flags=re.I)   # a trailing grade
                parts = [p.strip() for p in re.split(r",|\s[|–—]\s", body) if p.strip()]
                inst = next((p for p in parts if SCHOOL_WORDS.search(p)), body)
                degree = next((p for p in parts if DEGREE_WORDS.search(p) and not SCHOOL_WORDS.search(p)), "")
                field = ""
                if m := FIELD_THEN_SCHOOL.match(inst):          # "Electrical Engineering National Institute of Technology"
                    field, inst = m.group(1), m.group(2)
                elif m := re.match(r"(.*?\b(?:" + DEGREE_WORDS.pattern + r")[^A-Z]*(?:[A-Z][a-z]+ )*?)((?:[A-Z][\w.&'-]* )*(?:Institute|University|College|School|Academy|IIT|NIT|BITS|IIIT)\b.*)", inst, re.I):
                    degree, inst = degree or m.group(1).strip(" ,"), m.group(2)
                inst = PLACE.sub("", inst).strip(" ,")
                if not degree:
                    degree = next((_strip_dates(l) for _, l in lines[max(0, i - 1):i + 2] if DEGREE_WORDS.search(l) and l != line), "")
                if degree and not field and len(parts) > 2 and DEGREE_WORDS.search(parts[0]) and not SCHOOL_WORDS.search(parts[1])                         and not DEGREE_WORDS.search(parts[1]) and not PLACE.fullmatch(parts[1]):
                    field = parts[1]
                degree = f"{degree}, {field}" if field and field not in degree else degree
                facts.append(_fact("education", {"institution": inst, "degree": degree.replace(inst, "").strip(" ,"),
                                                  "dates": dates.group(0) if dates else ""}, pno, name, line))
        elif name == "experience":
            for i, (pno, line) in enumerate(lines):
                text = BULLET.sub("", line)
                dates = DATE_RANGE.search(text)
                if not dates or text.lower().startswith("tech stack"):
                    continue
                head = text[:dates.start()].strip(" ,|(–—-")
                after = text[dates.end():].strip(" ):–—-")
                if not head and after:                  # "May 2024 – Jul 2024  Software Engineer, Acme"
                    head = after.split(":")[0]
                if not head and i > 0 and not DATE_RANGE.search(lines[i - 1][1]) and len(lines[i - 1][1]) <= 80:
                    head = BULLET.sub("", lines[i - 1][1])   # dates on their own line under "Role, Company"
                h = _entry_head(head)
                if h:
                    role, company = _role_company(*h)
                elif "," in head or " at " in head:
                    a, _, b = head.partition(" at ") if " at " in head else head.partition(",")
                    role, company = _role_company(a, b)
                else:                                   # "Software Engineering Intern   May 2024" then "Northwind Analytics  Bengaluru"
                    nxt = lines[i + 1][1] if i + 1 < len(lines) and not DATE_RANGE.search(lines[i + 1][1]) else ""
                    nxt = "" if (nxt and (len(nxt) > 70 or BULLET.match(nxt))) else nxt
                    role, company = _role_company(head, nxt) if nxt else ("", head)
                    if role and not company:
                        role, company = "", role
                role = PLACE.sub("", role).strip(" ,")
                company = PLACE.sub("", re.sub(r"\(.*$", "", company)).strip(" ,")
                if company or role:
                    facts.append(_fact("experience", {"role": role, "company": company or role, "dates": dates.group(0)},
                                       pno, name, line))
        elif name == "projects":
            current, text = None, ""
            for pno, line in lines:
                prev_text, text = text, BULLET.sub("", line).strip()
                if STACK_PREFIX.match(text):
                    if current:
                        current["value"]["stack"] = _stack_in(text.split(":", 1)[-1])
                    continue
                h = _entry_head(text)
                if h and current and BULLET.match(line) and not SEPS.search(text[:50]):
                    h = None                    # "• Perception, sensor fusion..." under a project is a detail, not a new one
                bare = len(text) <= 40 and len(text.split()) <= 4 and not text.endswith(".") and text[:1].isupper()
                if not h and ((not current and len(text) <= 60 and not text.endswith(".")) or
                              (bare and current and current["value"]["summary"] and prev_text.endswith((".", "!", ")")))):
                    h = (_strip_dates(re.sub(r"\[[^\]]*\]", "", text)), "")      # a bare project name on its own line
                if not h:
                    if current:
                        d = current["value"]["details"]
                        if not current["value"]["summary"]:
                            current["value"]["summary"] = text[:220]
                        elif len(d) < 3:
                            d.append(text[:220])
                    continue
                pname, rest = h
                pname = _strip_dates(re.sub(r"\[[^\]]*\]", "", pname))
                rest = _strip_dates(re.sub(r"\[[^\]]*\]", "", rest))
                rest = re.sub(r"\s*\(?(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?,?\s+)?(?:19|20)\d{2}\)?$", "", rest, flags=re.I).strip()
                stack: list[str] = []
                if m := re.search(r"\(([^()]{3,80})\)\s*$", rest):          # "... pipeline (Go, Docker)"
                    stack, rest = _stack_in(m.group(1)), rest[:m.start()].strip()
                if " | " in line and rest and len(rest.split(",")) >= 2 and all(len(x.split()) <= 3 for x in rest.split(",")):
                    stack, rest = _stack_in(rest), ""          # "Saarthi | Python, Whisper, LangGraph"
                if not pname or len(pname) > 60:
                    continue
                key = pname.strip()[:12].lower()
                urls = [l["url"] for l in links if l["page"] == pno and key in l["line"].lower()]
                current = _fact("project", {"name": pname.strip(), "summary": rest.strip(" ,–—-"),
                                            "url": next((u for u in urls if "github.com" not in u), urls[0] if urls else ""),
                                            "repo": next((u for u in urls if "github.com" in u), ""),
                                            "stack": stack, "details": []}, pno, name, line)
                facts.append(current)
        elif name == "awards":
            for pno, line in lines:
                txt = BULLET.sub("", line)
                if len(txt) > 8:
                    facts.append(_fact("award", txt[:240], pno, name, line))
        elif name == "interests":
            for pno, line in lines:
                for s in re.split(r",|;|•|\band\b", BULLET.sub("", line)):
                    if 1 < len(s.strip(" .")) <= 60:
                        facts.append(_fact("interest", s.strip(" ."), pno, name, line))
        elif name == "summary":
            said = " ".join(l for _, l in lines)
            for t in themes_in(said):
                if t != "llm":
                    facts.append(_fact("interest", t, sec["page"], "summary", said[:240], inferred=True))

    # project themes, then interests inferred from them (marked inferred: the user confirms or removes)
    for f in facts:
        if f["kind"] == "project":
            v = f["value"]
            v["themes"] = themes_in(" ".join([v["name"], v["summary"], " ".join(v["stack"]), " ".join(v["details"])]))
            # "i built" must be true: team projects default to "worked on"; the user can change it
            team = re.search(r"\bteam\b|co-built|co-founded|\d+[- ](?:member|person)|\bwe\b|\bour\b|group project",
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
    """Ask the model ONLY for sections the parser could not fill (two-column layouts, unusual headings).
    Every answer must quote the CV: an item whose excerpt is not in the text is dropped. Returns (parsed, run_record)."""
    want = [m for m in parsed["missing"] if m in ("education", "experience", "project", "skill")]
    if not want or not llm.available():
        return parsed, None
    item = lambda props, req: {"type": "array", "items": {"type": "object", "properties": props | {"excerpt": {"type": "string"}},  # noqa: E731
                                                          "required": req + ["excerpt"]}}
    s = {"type": "string"}
    schema = {"type": "object", "properties": {
        "education": item({"institution": s, "degree": s, "dates": s}, ["institution"]),
        "experience": item({"role": s, "company": s, "dates": s}, ["company"]),
        "project": item({"name": s, "summary": s, "stack": {"type": "array", "items": s}}, ["name", "summary"]),
        "skill": {"type": "array", "items": s},
    }}
    prompt = (f"From this CV text, extract only: {', '.join(want)}. A project is something the person built or worked on, "
              "even if it sits under experience or achievements. For every item copy an exact excerpt (a short phrase, "
              "word for word) from the CV that shows it. Skills are single tools, languages or methods named in the CV. "
              f"If something is not in the CV, leave it out. Do not guess.\n\nCV:\n{text[:9000]}")
    out, run = llm.generate_json(prompt, schema, step="parse_cv")
    if out:
        flat = re.sub(r"\s+", " ", text).lower()
        found = lambda q: bool(q) and re.sub(r"\s+", " ", q).lower().strip()[:60] in flat  # noqa: E731
        for k in want:
            for it in out.get(k, []) or []:
                if k == "skill":
                    if isinstance(it, str) and 1 <= len(it) <= 40 and found(it):
                        parsed["facts"].append(_fact("skill", it, None, "model", it, inferred=True, origin="model"))
                    continue
                if not isinstance(it, dict):
                    continue
                ex = it.pop("excerpt", "")
                if not found(ex):                      # keep only answers we can find in the CV
                    continue
                if k == "project":
                    it = {"name": it.get("name", "")[:60], "summary": it.get("summary", "")[:220], "url": "", "repo": "",
                          "stack": [x for x in it.get("stack") or [] if found(x)][:8], "details": []}
                    if not it["name"]:
                        continue
                    it["themes"] = themes_in(" ".join([it["name"], it["summary"], " ".join(it["stack"]), ex]))
                    it["role"] = "worked on" if re.search(r"\bteam\b|\bwe\b|\bour\b", ex + it["summary"], re.I) else "built"
                parsed["facts"].append(_fact(k, it, None, "model", ex, inferred=True, origin="model"))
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
            "pay_floor_month": int(prefs.get("pay_floor_month") or 0),     # 0: you set no floor, so pay is not scored
        },
    }

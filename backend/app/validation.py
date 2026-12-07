"""Code checks for a draft. The same function runs on model output, template output and my own edits.

Errors block a test send; warnings are shown (unsupported sentences are highlighted red in the editor).
The important one is `support`: a sentence can use real names and still assign someone else's work to the
founder, so every factual sentence has to overlap an approved claim from the right side (me vs them).
"""
from __future__ import annotations

import re

URL_RE = re.compile(r"https?://\S+")
STOP = set("""a an the and or but if of to in on at for with from by is are was were be been it its this that these those
i you your we our they their my me us he she his her them as so not no do does did can could would should will just about
into over than then there here what which who whom how when where why also more most very much many some any each other
hi hey hello thanks thank""".split())


def footer_lines(kernel: dict, voice: dict) -> list[str]:
    vals = {"name": kernel.get("name", ""), "phone": kernel.get("phone", ""), "portfolio": kernel.get("portfolio", "")}
    return [ln.format(**vals).strip() for ln in voice.get("footer", []) if ln.format(**vals).strip()]


def split_footer(body: str, kernel: dict, voice: dict) -> tuple[str, list[str]]:
    lines = body.rstrip().splitlines()
    foot = footer_lines(kernel, voice)
    tail = []
    while lines and lines[-1].strip() in foot:
        tail.insert(0, lines.pop().strip())
    return "\n".join(lines).rstrip(), tail


def sentences(text: str) -> list[str]:
    protected = URL_RE.sub(lambda m: m.group(0).replace(".", "․").replace("?", "⁇"), text)
    parts = re.split(r"(?<=[.?!])\s+|\n+", protected)
    return [p.replace("․", ".").replace("⁇", "?").strip() for p in parts if p.strip()]


def content_words(s: str) -> set[str]:
    s = URL_RE.sub(" ", s.lower())
    return {w for w in re.findall(r"[a-z0-9][a-z0-9.+#-]*[a-z0-9]|[a-z0-9]", s) if w not in STOP and len(w) > 2}


def support(sentence: str, claims: list[dict]) -> tuple[float, dict | None]:
    words = content_words(sentence)
    if not words:
        return 1.0, None
    best, best_c = 0.0, None
    for c in claims:
        cw = content_words(" ".join([c.get("phrasing") or "", c.get("text") or "", c.get("url") or ""]))
        urls_ok = any(u in sentence for u in [c.get("url")] if u)
        score = len(words & cw) / len(words) + (0.5 if urls_ok else 0)
        if score > best:
            best, best_c = score, c
    return best, best_c


def validate(subject: str, body: str, claims: list[dict], kernel: dict, voice: dict,
             entities: list[str] | None = None) -> dict:
    errors, warnings = [], []
    main, foot = split_footer(body, kernel, voice)
    no_urls = URL_RE.sub(" ", main)
    words = len(re.findall(r"\S+", main))

    def err(code, msg, **kw):
        errors.append({"code": code, "message": msg, **kw})

    def warn(code, msg, **kw):
        warnings.append({"code": code, "message": msg, **kw})

    if words > voice.get("max_words", 90):
        err("length", f"{words} words; the limit is {voice.get('max_words', 90)} (footer not counted)")
    if voice.get("no_dashes", True):
        if "—" in main or "–" in main:
            err("dash", "em or en dash used; rewrite the sentence")
        if re.search(r"\s-\s", no_urls):
            err("dash", "hyphen used as punctuation")
    if voice.get("lowercase", True) and re.search(r"[A-Z]", no_urls):
        err("case", "capital letters outside links; this voice is all lowercase")
    low = main.lower()
    for b in voice.get("banned_phrases", []):
        if re.search(r"(?<![a-z])" + re.escape(b.lower()) + r"(?![a-z])", low):
            err("banned", f"banned phrase: \"{b}\"")
    if not subject.strip():
        err("subject", "subject is empty")
    else:
        if voice.get("lowercase", True) and re.search(r"[A-Z]", subject):
            err("subject", "subject has capital letters")
        for b in voice.get("banned_subject_words", []):
            if re.search(r"(?<![a-z])" + re.escape(b) + r"(?![a-z])", subject.lower()):
                err("subject", f"subject uses \"{b}\"; make it about their problem")
    q = no_urls.count("?")
    if q < voice.get("min_questions", 1):
        err("question", "no question; ask one real question about their hard case")
    elif q > voice.get("max_questions", 2):
        err("question", f"{q} questions; keep it to {voice.get('max_questions', 2)}")

    # numbers must come from a claim
    claim_text = " ".join((c.get("text") or "") + " " + (c.get("phrasing") or "") for c in claims).lower()
    for n in sorted(set(re.findall(r"\d[\d,.]*\+?", no_urls))):
        if n.rstrip(".,+") not in claim_text:
            err("number", f"\"{n}\" is not in any fact for this draft")
    # named things (other companies, people, projects) must be in this draft's claims
    allowed = claim_text + " " + " ".join([kernel.get("name", "")]).lower()
    # the greeting names the person the email is to ("hi arnav,"), which needs no fact
    named = re.sub(r"^\s*(hi|hey|hello)\b[^\n]*\n", "", low, count=1)
    for e in entities or []:
        el = e.lower()
        if len(el) > 3 and re.search(r"(?<![a-z])" + re.escape(el) + r"(?![a-z])", named) and el not in allowed:
            err("entity", f"\"{e}\" is named but no fact in this draft supports it")
    # links must be ones we know, character for character
    known_urls = {c.get("url") for c in claims if c.get("url")} | {kernel.get("portfolio")}
    for u in URL_RE.findall(main):
        if u.rstrip(".,)") not in known_urls:
            warn("link", f"link not from your profile: {u}")
    foot_expected = footer_lines(kernel, voice)
    if foot_expected and len(foot) < len(foot_expected):
        err("footer", "footer missing (name, phone, portfolio)")

    # sentence support
    sent_report = []
    them = [c for c in claims if c["side"] == "them"]
    me = [c for c in claims if c["side"] == "me"]
    has_them = False
    for s in sentences(main):
        if s.endswith("?") or re.fullmatch(r"(hi|hey|hello)\b.*", s.lower()) or len(content_words(s)) < 2:
            sent_report.append({"text": s, "supported": True, "kind": "question" if s.endswith("?") else "greeting"})
            continue
        first_person = re.search(r"\b(i|i've|i'm|my|we)\b", s.lower())
        pool = me if first_person else them
        sc, c = support(s, pool)
        if sc < 0.5:                                  # maybe it is supported by the other side
            sc2, c2 = support(s, claims)
            if sc2 >= 0.5 and not first_person:
                sc, c = sc2, c2
        ok = sc >= 0.5
        if ok and c and c["side"] == "them":
            has_them = True
        sent_report.append({"text": s, "supported": ok, "claim_id": c["id"] if (ok and c) else None,
                            "side": c["side"] if (ok and c) else None, "score": round(sc, 2)})
        if not ok:
            warn("unsupported", f"no fact supports: \"{s[:70]}\"", sentence=s)
    if not has_them:
        err("no_fact", "the email does not use any fact about their company or the founder")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "words": words,
            "questions": q, "sentences": sent_report}

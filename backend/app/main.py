"""HTTP API. Thin: each route opens a connection, calls one module, returns JSON.

Run:  uvicorn app.main:app --reload --port 8000   (from backend/)
The built frontend (frontend/dist) is served from / when it exists, so production is one process.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import threading
import time
from http.cookies import SimpleCookie
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import campaigns, channels, chat, config, db, delivery, ledger, llm, matching, outreach, profile, research, services, social, sync

config.ensure_runtime()
with db.tx() as _c:
    db.init(_c)          # adds runtime tables to the copied seed (idempotent)

app = FastAPI(title="ieys", version="0.3")

WS_COOKIE = "ieys_ws"
WS_TOKEN = re.compile(r"^[a-f0-9]{32}$")
_ws_lock = threading.Lock()


def _prune_workspaces(root: Path) -> None:
    """Delete online workspaces nobody has touched for WORKSPACE_TTL_H hours (CVs included)."""
    cutoff = time.time() - config.WORKSPACE_TTL_H * 3600
    for d in root.iterdir() if root.exists() else []:
        try:
            if d.is_dir() and d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass



def operator_only():
    """The database, run logs and voice tools are the operator's workbench. Online, visitors get only their founders,
    the founder page, the tracker and chat, so the raw founder data is never served."""
    if config.PUBLIC_MODE:
        raise HTTPException(404)


class Workspaces:
    """Online mode: every browser gets a private copy of the database, outbox and uploads, keyed by a random
    HttpOnly cookie. Nobody sees anyone else's CV or drafts, and idle workspaces are deleted. Locally this is a no-op."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if not config.PUBLIC_MODE or scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers") or [])
        jar = SimpleCookie()
        try:
            jar.load(headers.get(b"cookie", b"").decode("latin-1"))
        except Exception:
            pass
        token = jar[WS_COOKIE].value if WS_COOKIE in jar else ""
        fresh = not WS_TOKEN.match(token)
        if fresh:
            token = secrets.token_hex(16)
        root = config.BASE_RUNTIME / "ws"
        path = root / token
        reset = config._workspace.set(path)
        try:
            with _ws_lock:
                if not (path / "app.db").exists():
                    _prune_workspaces(root)
                    config.ensure_runtime()
                    with db.tx() as c:
                        db.init(c)
                else:
                    os.utime(path)
            secure = headers.get(b"x-forwarded-proto", b"").decode() == "https" or scope.get("scheme") == "https"
            cookie = f"{WS_COOKIE}={token}; Path=/; Max-Age={int(config.WORKSPACE_TTL_H * 3600)}; HttpOnly; SameSite=Lax"
            cookie += "; Secure" if secure else ""

            async def send_with_cookie(message):
                if fresh and message["type"] == "http.response.start":
                    message = {**message, "headers": list(message.get("headers") or []) + [(b"set-cookie", cookie.encode())]}
                await send(message)

            await self._synced(scope, receive, send_with_cookie, headers)
        finally:
            config._workspace.reset(reset)

    async def _synced(self, scope, receive, send, headers):
        """Keep this instance in step with the browser's copy (see app/sync.py)."""
        if scope["path"].startswith("/api/sync/"):
            return await self.app(scope, receive, send)
        try:
            client = int(headers.get(b"x-ieys-rev", b"0").decode() or 0)
        except ValueError:
            client = 0
        with db.tx() as c:
            local = sync.rev(c)
        if client > local:              # another instance has your newer data, and this one does not: ask for it
            body = json.dumps({"detail": "this server has an older copy of your workspace", "sync": True}).encode()
            await send({"type": "http.response.start", "status": 409,
                        "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
            return await send({"type": "http.response.body", "body": body})
        if scope["method"] in ("GET", "HEAD", "OPTIONS"):
            return await self.app(scope, receive, send)
        # a write: hold the response, and if it succeeded, hand the browser the new copy inside it
        start, chunks = {}, []

        async def hold(message):
            if message["type"] == "http.response.start":
                start.update(message)
            else:
                chunks.append(message.get("body", b""))

        await self.app(scope, receive, hold)
        body = b"".join(chunks)
        hdrs = [(k, v) for k, v in start.get("headers", []) if k.lower() != b"content-length"]
        ctype = dict(start.get("headers", [])).get(b"content-type", b"")
        if start.get("status", 500) < 400 and ctype.startswith(b"application/json"):
            try:
                data = json.loads(body or b"null")
            except ValueError:
                data = None
            if isinstance(data, dict):
                with db.tx() as c:
                    sync.set_rev(c, max(local, client) + 1)
                with db.tx() as c:
                    data["_sync"] = sync.export(c)
                body = json.dumps(data).encode()
        await send({**start, "headers": hdrs + [(b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})


app.add_middleware(Workspaces)


def con():
    return db.tx()


# --- the user's own mail -------------------------------------------------------------------------------
WEBMAIL = {"gmail.com": "google", "googlemail.com": "google", "outlook.com": "outlook", "hotmail.com": "outlook",
           "live.com": "outlook", "msn.com": "outlook", "yahoo.com": "yahoo", "yahoo.co.in": "yahoo",
           "ymail.com": "yahoo", "rediffmail.com": "other", "icloud.com": "other", "me.com": "other",
           "proton.me": "other", "protonmail.com": "other", "zoho.com": "zoho", "zohomail.in": "zoho"}


@app.get("/api/mailhost")
def mailhost(email: str):
    """Which webmail opens a compose window for this address. Only a DNS MX lookup, nothing is sent."""
    m = re.fullmatch(r"[^@\s]+@([a-z0-9.-]+\.[a-z]{2,})", email.strip().lower())
    if not m:
        raise HTTPException(400, "that does not look like an email address")
    domain = m.group(1)
    if domain in WEBMAIL:
        return {"provider": WEBMAIL[domain], "domain": domain}
    from .emailfind import mx_lookup, provider_of
    hosts, _ = mx_lookup(domain)
    p = provider_of(hosts[0]) if hosts else "other"
    return {"provider": {"google": "google", "microsoft": "office", "zoho": "zoho"}.get(p, "other"), "domain": domain}


# --- status ------------------------------------------------------------------------------------------
@app.get("/api/health")
def health():
    with con() as c:
        pv = services.active_profile(c)
        return {"ok": True, "llm": llm.available(), "model": llm.model_name(), "provider": llm.provider(),
                "public": config.PUBLIC_MODE, "send_mode": delivery.effective()["send_mode"],
                "test_recipient_set": bool(delivery.effective()["allowed"]),
                "profile_version": pv["version"] if pv else None}


# --- background ------------------------------------------------------------------------------------------
@app.post("/api/profile/parse")
async def parse_profile(file: UploadFile | None = File(None), text: str = Form("")):
    t0 = time.time()
    if file is not None:
        data = await file.read()
        if not data:
            raise HTTPException(400, "empty file")
        if len(data) > 8_000_000:
            raise HTTPException(413, "that file is over 8 MB; paste your CV text instead")
        config.UPLOADS.mkdir(parents=True, exist_ok=True)
        (config.UPLOADS / Path(file.filename or "cv.pdf").name).write_bytes(data)   # private, git-ignored
        try:
            pdf = profile.read_pdf(data)
        except Exception as e:  # pypdf raises many types on broken files
            raise HTTPException(400, f"could not read that PDF ({type(e).__name__}); paste the text instead")
        pages, links, source = pdf["pages"], pdf["links"], file.filename
        if sum(len(p.strip()) for p in pages) < 80:
            raise HTTPException(422, "this PDF has no readable text (probably scanned); paste your CV text instead")
    elif text.strip():
        pages, links, source = [text], [], "pasted text"
    else:
        raise HTTPException(400, "upload a PDF or paste text")
    parsed = profile.parse(pages, links)
    parsed, run = profile.parse_with_model(parsed, "\n".join(pages))
    with con() as c:
        ledger.record(c, run or {"step": "parse_cv", "model": "deterministic", "ok": 1,
                                 "seconds": round(time.time() - t0, 3),
                                 "note": f"deterministic parser; missing={parsed['missing']}"})
    return {"source": source, "facts": parsed["facts"], "missing": parsed["missing"], "questions": profile.QUESTIONS,
            "seconds": round(time.time() - t0, 3), "model_used": bool(run and run.get("ok"))}


class ConfirmIn(BaseModel):
    facts: list[dict]
    answers: dict[str, str] = {}
    prefs: dict = {}
    source_name: str = ""


@app.post("/api/profile/confirm")
def confirm_profile(body: ConfirmIn):
    with con() as c:
        return services.store_profile(c, body.facts, body.answers, body.prefs, body.source_name)


@app.get("/api/profile")
def get_profile():
    with con() as c:
        pv = services.active_profile(c)
        if not pv:
            return {"profile": None, "questions": profile.QUESTIONS}
        facts = db.rows(c, "SELECT id, kind, text, phrasing, source_ref, source_url FROM facts WHERE profile_version_id=?",
                        pv["id"])
        versions = db.rows(c, "SELECT id, version, source_name, created_at FROM profile_versions ORDER BY id DESC")
        return {"profile": pv, "facts": facts, "versions": versions, "questions": profile.QUESTIONS}


# --- people ------------------------------------------------------------------------------------------------
@app.get("/api/people")
def people(theme: str = "", city: str = "", q: str = "", min_score: int = 0, contact: str = ""):
    with con() as c:
        pv = services.active_profile(c)
        if not pv:
            raise HTTPException(409, "confirm your background first")
        ranked = matching.rank(c, pv["id"], pv["kernel"])
        if q.strip():
            hits = db.rows(c, "SELECT kind, ref_id FROM search_fts WHERE search_fts MATCH ?",
                           " ".join(f'"{w}"*' for w in q.replace('"', " ").split()))
            sids = {h["ref_id"] for h in hits if h["kind"] == "startup"}
            pids = {h["ref_id"] for h in hits if h["kind"] == "person"}
            ranked = [r for r in ranked if r["startup_id"] in sids or r["person_id"] in pids]
        if theme:
            ranked = [r for r in ranked if theme in r["themes"]]
        if city:
            ranked = [r for r in ranked if r["city"] and city.lower() in r["city"].lower()]
        if contact:
            ranked = [r for r in ranked if r["contact"]["label"] == contact]
        ranked = [r for r in ranked if r["score"] >= min_score]
        drafted = {d["person_id"]: d["id"] for d in db.rows(c, "SELECT id, person_id FROM drafts")}
        for r in ranked:
            r["draft_id"] = drafted.get(r["person_id"])
        return {"profile_version": pv["version"], "people": ranked, "weights": config.weights()}


@app.get("/api/people/{pid}")
def person(pid: int):
    with con() as c:
        p = db.one(c, "SELECT * FROM people WHERE id=?", pid)
        if not p:
            raise HTTPException(404)
        s = db.one(c, "SELECT * FROM startups WHERE id=?", p["startup_id"])
        for k in ("education_json", "past_companies_json", "source_urls_json"):
            p[k.replace("_json", "")] = db.unj(p.pop(k))
        s["themes"] = db.unj(s.pop("themes_json"))
        s["tags"] = db.unj(s.pop("tags_json"))
        founder_facts = db.rows(c, "SELECT * FROM facts WHERE person_id=?", pid)
        company_facts = db.rows(c, "SELECT * FROM facts WHERE startup_id=?", s["id"])
        contact = matching.best_contact(c, pid)
        role_inboxes = db.rows(c, """SELECT c.address, c.source_url, k.status, k.reason FROM email_candidates c
                                    LEFT JOIN email_checks k ON k.candidate_id=c.id
                                    WHERE c.startup_id=? AND c.method='role_inbox'""", s["id"])
        colleagues = db.rows(c, "SELECT id, name, role, confirmed FROM people WHERE startup_id=? AND id<>?", s["id"], pid)
        pv = services.active_profile(c)
        ranking = None
        if pv:
            ranking = matching.score_person(c, db.one(c, "SELECT * FROM people WHERE id=?", pid), db.one(
                c, "SELECT * FROM startups WHERE id=?", s["id"]), matching.profile_facts(c, pv["id"]), pv["kernel"],
                config.weights())
        d = db.one(c, "SELECT id FROM drafts WHERE person_id=?", pid)
        return {"person": p, "startup": s, "founder_facts": founder_facts, "company_facts": company_facts,
                "contact": contact, "role_inboxes": role_inboxes, "colleagues": colleagues, "ranking": ranking,
                "draft_id": d["id"] if d else None}


# --- drafts ------------------------------------------------------------------------------------------------
class DraftIn(BaseModel):
    person_id: int
    pitch: bool = True


class EditIn(BaseModel):
    subject: str
    body: str


class EventIn(BaseModel):
    kind: str
    detail: str = ""


@app.post("/api/drafts")
def create_draft(body: DraftIn):
    with con() as c:
        try:
            return services.generate(c, body.person_id, pitch=body.pitch,
                                     live=config.env("RESEARCH_LIVE", "on") != "off")
        except ValueError as e:
            raise HTTPException(409, str(e))


class RestoreIn(BaseModel):
    person_id: int
    subject: str = Field(max_length=400)
    body: str = Field(max_length=8000)
    claims: list = Field(default_factory=list, max_length=200)
    brief: dict | None = None


@app.post("/api/drafts/restore")
def restore_draft(body: RestoreIn):
    """The browser keeps the brief and draft it was shown; this puts them back on a fresh server instance
    so a revisit never researches or rewrites."""
    if body.brief and len(json.dumps(body.brief)) > 300_000:
        raise HTTPException(413, "brief too large")
    with con() as c:
        try:
            return services.restore(c, body.person_id, body.subject, body.body, body.claims, body.brief)
        except ValueError as e:
            raise HTTPException(409, str(e))


@app.get("/api/drafts")
def drafts():
    with con() as c:
        return {"drafts": services.list_drafts(c)}


@app.get("/api/drafts/{did}")
def draft(did: int):
    with con() as c:
        if not db.one(c, "SELECT id FROM drafts WHERE id=?", did):
            raise HTTPException(404)
        return services.draft_detail(c, did)


@app.post("/api/drafts/{did}/validate")
def validate_draft(did: int, body: EditIn):
    with con() as c:
        return services.check(c, did, body.subject, body.body)


@app.put("/api/drafts/{did}")
def save_draft(did: int, body: EditIn):
    with con() as c:
        return services.save_edit(c, did, body.subject, body.body)


class SendIn(BaseModel):
    to: str | None = None


@app.post("/api/drafts/{did}/send")
def send_test(did: int, body: SendIn | None = None):
    """Validates the exact saved revision, then dry-writes a .eml or sends it to one of YOUR addresses only."""
    with con() as c:
        try:
            return services.test_send(c, did, (body.to if body else None) or None)
        except services.SendBlocked as e:
            if e.report:
                raise HTTPException(422, {"message": str(e), "report": e.report})
            raise HTTPException(400, str(e))


@app.post("/api/drafts/{did}/mark-sent")
def mark_sent(did: int, body: EventIn | None = None):
    with con() as c:
        return services.mark_sent(c, did, body.detail if body else "")


@app.get("/api/drafts/{did}/trace")
def draft_trace(did: int):
    operator_only()
    with con() as c:
        return services.trace(c, did)


@app.get("/api/outbox/{name}")
def outbox_file(name: str):
    path = (config.OUTBOX / Path(name).name).resolve()
    if not path.exists() or path.parent != config.OUTBOX.resolve():
        raise HTTPException(404)
    return FileResponse(path, media_type="message/rfc822", filename=path.name)


# --- sync (online only) ------------------------------------------------------------------------------------------
@app.post("/api/sync/import")
async def sync_import(request: Request):
    """Restore your rows from the copy your browser holds, when this server instance has an older one."""
    if not config.PUBLIC_MODE:
        raise HTTPException(404)
    raw = await request.body()
    if len(raw) > 6_000_000:
        raise HTTPException(413, "workspace copy too large")
    try:
        snap = json.loads(raw)
    except ValueError:
        raise HTTPException(400, "not json")
    with con() as c:
        if int(snap.get("rev") or 0) <= sync.rev(c):
            return {"rev": sync.rev(c), "restored": False}     # this instance is already as new: keep it
        return {"rev": sync.import_(c, snap), "restored": True}


# --- tracker ------------------------------------------------------------------------------------------------
@app.get("/api/outreach")
def tracker():
    with con() as c:
        rows = outreach.table(c)
        return {"rows": rows, "stats": outreach.stats(rows), "follow_up_days": outreach.FOLLOW_UP_DAYS}


@app.post("/api/outreach/{pid}/events")
def add_event(pid: int, body: EventIn):
    if body.kind not in ("replied", "bounced", "closed", "note", "marked_sent"):
        raise HTTPException(400, "kind must be replied, bounced, closed, note or marked_sent")
    with con() as c:
        rev = db.one(c, """SELECT d.current_revision_id AS r FROM drafts d WHERE d.person_id=?""", pid)
        outreach.add_event(c, pid, body.kind, rev["r"] if rev else None, body.detail)
        return {"ok": True}


@app.get("/api/outreach.csv", response_class=PlainTextResponse)
def tracker_csv():
    with con() as c:
        return PlainTextResponse(outreach.to_csv(outreach.table(c)), media_type="text/csv",
                                 headers={"Content-Disposition": "attachment; filename=outreach.csv"})


# --- inspector, voice, data ------------------------------------------------------------------------------------
@app.get("/api/runs")
def runs(limit: int = 100):
    operator_only()
    with con() as c:
        rows = db.rows(c, """SELECT r.id, r.step, r.person_id, p.name, r.model, r.depth, r.tokens_in, r.tokens_out,
                             r.seconds, r.ok, r.note, r.created_at FROM runs r LEFT JOIN people p ON p.id=r.person_id
                             ORDER BY r.id DESC LIMIT ?""", limit)
        totals = db.one(c, """SELECT COUNT(*) AS runs, ROUND(SUM(seconds),2) AS seconds, SUM(tokens_in) AS tokens_in,
                              SUM(tokens_out) AS tokens_out, SUM(model='deterministic') AS deterministic FROM runs""")
        return {"runs": rows, "totals": totals}


@app.get("/api/runs/{rid}")
def run_detail(rid: int):
    operator_only()
    with con() as c:
        r = db.one(c, "SELECT * FROM runs WHERE id=?", rid)
        if not r:
            raise HTTPException(404)
        r["retrieved"] = db.unj(r.pop("retrieved_json"))
        return r


@app.get("/api/voice")
def voice():
    operator_only()
    with con() as c:
        return {"voice": config.voice(), "suggestions": db.rows(c, "SELECT * FROM voice_suggestions ORDER BY id DESC")}


@app.post("/api/voice/suggestions/{sid}")
def decide(sid: int, body: dict):
    operator_only()
    with con() as c:
        try:
            return services.decide_suggestion(c, sid, body.get("decision") == "keep")
        except ValueError as e:
            raise HTTPException(409, str(e))


@app.get("/api/hiring")
def hiring():
    """Companies hiring in India now, from HN 'Who is hiring?' posts (built by scripts/hn_hiring.py)."""
    operator_only()
    import json
    f = config.DATA / "hn_leads.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"leads": [], "counts": {}, "threads": []}


@app.get("/api/data")
def data_summary():
    operator_only()
    import json
    with con() as c:
        study_path = config.DATA / "email_study.json"
        study = json.loads(study_path.read_text(encoding="utf-8")) if study_path.exists() else None
        startups = db.rows(c, """SELECT s.id, s.slug, s.name, s.city, s.team_size, s.batch, s.one_liner, s.themes_json,
                                 s.pay_signal, s.why_i_want_this, s.discovery, s.source_url, s.source_note, s.website,
                                 (SELECT COUNT(*) FROM people p WHERE p.startup_id=s.id) AS founders,
                                 (SELECT COUNT(*) FROM people p WHERE p.startup_id=s.id AND p.confirmed=1) AS confirmed
                                 FROM startups s ORDER BY s.id""")
        for s in startups:
            s["themes"] = db.unj(s.pop("themes_json"))
        return {"summary": study["summary"] if study else None, "ran_at": study["ran_at"] if study else None,
                "startups": startups}


# --- campaigns: many founders, reviewed emails, timed follow-ups -------------------------------------------------
class CampaignIn(BaseModel):
    name: str = Field(max_length=80)
    person_ids: list[int] = Field(max_length=200)
    steps: list[int] = Field(default_factory=lambda: list(campaigns.DEFAULT_STEPS), max_length=4)


class MembersIn(BaseModel):
    person_ids: list[int] = Field(max_length=200)


class StatusIn(BaseModel):
    status: str


def _campaign_call(fn, *args):
    with con() as c:
        try:
            return fn(c, *args)
        except LookupError as e:
            raise HTTPException(404, str(e))
        except ValueError as e:
            raise HTTPException(409, str(e))


@app.get("/api/campaigns")
def campaign_list():
    with con() as c:
        live, why = delivery.founder_sending_ready()
        return {"campaigns": campaigns.list_all(c), "sending": {"live": live, "why_not": why}}


@app.post("/api/campaigns")
def campaign_create(body: CampaignIn):
    return _campaign_call(campaigns.create, body.name, body.person_ids, body.steps)


@app.get("/api/campaigns/{cid}")
def campaign_detail(cid: int):
    return _campaign_call(campaigns.detail, cid)


@app.patch("/api/campaigns/{cid}")
def campaign_status(cid: int, body: StatusIn):
    return _campaign_call(campaigns.set_status, cid, body.status)


@app.post("/api/campaigns/{cid}/members")
def campaign_add(cid: int, body: MembersIn):
    _campaign_call(campaigns.add_members, cid, body.person_ids)
    return _campaign_call(campaigns.detail, cid)


@app.delete("/api/campaigns/{cid}/members/{pid}")
def campaign_remove(cid: int, pid: int):
    _campaign_call(campaigns.remove_member, cid, pid)
    return {"ok": True}


@app.post("/api/campaigns/{cid}/members/{pid}/prepare")
def campaign_prepare(cid: int, pid: int):
    """Writes one founder's first email (research + draft) and follow-ups. The browser calls it per founder."""
    return _campaign_call(campaigns.prepare, cid, pid, config.env("RESEARCH_LIVE", "on") != "off")


@app.post("/api/campaigns/{cid}/members/{pid}/skip")
def campaign_skip(cid: int, pid: int):
    return _campaign_call(campaigns.skip, cid, pid)


@app.post("/api/campaigns/{cid}/approve")
def campaign_approve(cid: int, person_id: int | None = None):
    return _campaign_call(campaigns.approve, cid, person_id)


@app.post("/api/campaigns/{cid}/send-due")
def campaign_send_due(cid: int):
    return _campaign_call(campaigns.send_due, cid)


@app.put("/api/campaigns/messages/{mid}")
def campaign_edit(mid: int, body: EditIn):
    return _campaign_call(campaigns.edit_message, mid, body.subject, body.body)


@app.post("/api/campaigns/messages/{mid}/mark-sent")
def campaign_mark_sent(mid: int):
    return _campaign_call(campaigns.mark_sent, mid)


# --- settings, enrichment, research -----------------------------------------------------------------------------
@app.get("/api/settings")
def get_settings():
    return delivery.public_settings() | {"llm": llm.available(), "model": llm.model_name(), "provider": llm.provider(),
                                         "public": config.PUBLIC_MODE}


@app.put("/api/settings")
def put_settings(body: dict):
    try:
        return delivery.save_settings(body)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/settings/check-smtp")
def smtp_check():
    return delivery.check_smtp()


class EnrichIn(BaseModel):
    facts: list[dict]
    links: list[str] = []
    linkedin_text: str = ""


@app.post("/api/profile/enrich")
def enrich_profile(body: EnrichIn):
    out = social.enrich(body.facts, body.links, body.linkedin_text)
    with con() as c:
        for r in out.pop("runs"):
            ledger.record(c, r)
    return out


@app.get("/api/research/{sid}")
def get_research(sid: int, refresh: bool = False):
    with con() as c:
        pv = services.active_profile(c)
        if not pv:
            raise HTTPException(409, "confirm your background first")
        s = db.one(c, "SELECT * FROM startups WHERE id=?", sid)
        if not s:
            raise HTTPException(404)
        return research.research(c, s, pv, live=config.env("RESEARCH_LIVE", "on") != "off", force=refresh)


# --- chat: web, SMS and WhatsApp all reach chat.handle() -------------------------------------------------------
class ChatIn(BaseModel):
    text: str


@app.get("/api/chat")
def chat_history():
    with con() as c:
        return {"messages": chat.history(c, "web"), "channels": channels.status(), "chips": chat.chips(c, "web")}


@app.post("/api/chat")
def chat_message(body: ChatIn):
    with con() as c:
        replies = chat.handle(c, "web", body.text)
        return {"replies": [str(r) for r in replies], "cards": [getattr(r, "card", None) for r in replies],
                "chips": chat.chips(c, "web")}


@app.post("/api/chat/cv")
async def chat_cv(file: UploadFile = File(...)):
    data = await file.read()
    with con() as c:
        replies = chat.handle_cv_pdf(c, "web", data, file.filename or "cv.pdf")
        return {"replies": [str(r) for r in replies], "cards": [None for _ in replies], "chips": chat.chips(c, "web")}


@app.delete("/api/chat")
def chat_reset():
    with con() as c:
        chat.reset(c, "web")
        return {"ok": True}


@app.post("/webhooks/twilio")
async def twilio_webhook(request: Request):
    """Point a Twilio number's (or the WhatsApp sandbox's) "when a message comes in" URL here."""
    if not config.env("TWILIO_AUTH_TOKEN"):
        raise HTTPException(503, "twilio channel is off: set TWILIO_AUTH_TOKEN and CHAT_ALLOWED_SENDERS in .env")
    params = {k: str(v) for k, v in (await request.form()).items()}
    base = config.env("PUBLIC_BASE_URL").rstrip("/")
    url = f"{base}/webhooks/twilio" if base else str(request.url)     # behind a tunnel, Twilio signs the public URL
    if not channels.twilio_signature_ok(url, params, request.headers.get("X-Twilio-Signature", "")):
        raise HTTPException(403, "bad signature")
    return Response(channels.twiml(channels.twilio_incoming(params)), media_type="application/xml")


@app.get("/webhooks/whatsapp")
def whatsapp_verify(request: Request):
    """Meta's one-time check when you register the webhook URL."""
    q = request.query_params
    token = config.env("WHATSAPP_VERIFY_TOKEN")
    if token and q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == token:
        return PlainTextResponse(q.get("hub.challenge", ""))
    raise HTTPException(403)


@app.post("/webhooks/whatsapp")
async def whatsapp_webhook(request: Request, tasks: BackgroundTasks):
    if not channels.status()["whatsapp_cloud"]:
        raise HTTPException(503, "whatsapp channel is off: set the WHATSAPP_* values in .env")
    raw = await request.body()
    if not channels.meta_signature_ok(raw, request.headers.get("X-Hub-Signature-256", "")):
        raise HTTPException(403, "bad signature")
    tasks.add_task(channels.whatsapp_incoming, await request.json())
    return {"ok": True}


# --- frontend -------------------------------------------------------------------------------------------------
DIST = config.ROOT / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = DIST / path
        return FileResponse(f if path and f.is_file() else DIST / "index.html")

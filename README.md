# Common Ground

A cold-email tool for one person looking for work at Indian startups. You upload a CV, confirm what it says, and get a ranked list of founders from a small sourced database. Every score shows the evidence behind it on both sides. Drafts only use facts that have a source, and the tool cannot send to anyone except your own test address.

Built for the Proofr assignment. The written methodology is in [docs/METHODOLOGY.md](docs/METHODOLOGY.md), and the choices behind it are in [DECISIONS.md](DECISIONS.md).

## Run it (about 5 minutes)

Needs Python 3.11+ and Node 20+.

```bash
python -m venv .venv
.venv/Scripts/pip install -r backend/requirements.txt      # macOS/Linux: .venv/bin/pip
cd frontend && npm install && npm run build && cd ..
cd backend && ../.venv/Scripts/python -m uvicorn app.main:app --port 8000
```

Open http://127.0.0.1:8000. Or run `./run.sh` / `./run.ps1`, which does the same steps.

- **No `.env` needed.** Without one the app runs in dry mode: "send" writes a `.eml` file to `.data/outbox/`, and drafting uses the deterministic template.
- **Click through without a CV:** `python backend/scripts/load_demo.py` loads a demo profile and four drafts through the real API.
- **Live model (optional):** install [Ollama](https://ollama.com), run `ollama pull qwen2.5:7b-instruct`, and restart. The health badge then shows the model name. If Ollama is not reachable, every step falls back on its own.
- **Test send (optional):** copy `.env.example` to `.env` and set `SEND_MODE=test`, `TEST_RECIPIENT`, and the `SMTP_*` values (a Gmail app password works). Every send is addressed to `TEST_RECIPIENT` only. A guard re-checks To, Cc and Bcc right before SMTP, and a unit test covers it.
- **Frontend dev server:** `cd frontend && npm run dev` serves on :5173 and proxies `/api` to :8000.
- **Docker:** `docker compose up --build` (the Dockerfile is written but was not run on the build machine).

## Screens

| Screen | What it does |
|---|---|
| Background | Upload a CV (PDF or text). Every extracted fact is shown with the line it came from, so you can edit, delete, or set your part in a project ("built", "worked on"). Three short questions and your preferences follow. |
| People | Founders ranked out of 100. Each score splits into six parts, and each part shows the fact on their side and on yours. Missing facts are listed as unknown and are never guessed. |
| Profile | Founder bio, company facts with source links, the best email route and how sure we are of it. |
| Emails | The draft with live checks (length, dashes, lowercase, banned phrases, claims). Every sentence is linked to its source. Edits are saved as revisions. |
| Track | One row per founder, built from an event log. Only "marked sent" counts as contacting someone. Follow-up is due after 5 days. Exports to CSV. |
| Inspector | Every model or template run with its prompt, output, time and the validator result. |
| Data | The startup database, where each row came from, and the email study results. |

## Checks

```bash
.venv/Scripts/python -m pytest backend/tests -q
```

The 25 tests cover:
- the CV parser, including team projects not being claimed as solo work
- the ranker's evidence and unknowns
- every draft validator
- the send guard, which refuses any recipient other than `TEST_RECIPIENT`
- the full flow: parse, confirm, rank, draft, edit, check that other drafts did not change, dry send, tracker

## Rebuild the data (optional)

The committed `data/seed.db` is built offline from `data/sources.json`, so a fresh clone needs no network.

```bash
python backend/scripts/discover_yc.py      # yc-oss dataset -> India candidates CSV
python backend/scripts/fetch_sources.py    # polite fetch: robots.txt, 2 s per host, disk cache
python backend/scripts/seed_startups.py    # offline -> data/seed.db
python backend/scripts/email_study.py      # DNS + SMTP RCPT checks, no mail sent (needs outbound port 25)
```

## What stays private

These folders are git-ignored:
- `.data/`: your CV, your profile, drafts, outbox, and the unmasked email study
- `.env`
- `data/cache/`

The committed `data/email_study.json` masks every address the company did not publish itself.

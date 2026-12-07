# ieys 👀

ieys lands you at startups.
1. You give it your CV and confirm what it read.
2. It ranks founders from a small, hand-sourced database by what you really have in common, and shows the evidence on both sides.
3. It drafts a short email that only states sourced facts.

Before drafting, a local model reads each startup's own pages and writes a short cited brief. The email then pitches one small, concrete thing you could ship for them, backed by your own project. Use it as a web app or as a chat bot that runs over WhatsApp or SMS.

**Campaigns** write to many founders at once: pick them, let ieys write each first email and its follow-ups, review and approve every one, then send on a schedule (day 0, 4, 10 by default). A logged reply, bounce or close stops the rest. By default nothing reaches a founder: due emails become `.eml` files you send yourself. Locally you can switch on **Send to founders** in Settings; then approved emails go by SMTP, only to verified or company-published addresses, threaded, with an opt-out line and a daily limit. The online version never sends.

The written methodology is in [docs/METHODOLOGY.md](docs/METHODOLOGY.md), and the choices behind it, with real numbers, are in [DECISIONS.md](DECISIONS.md).

![People screen](docs/screenshots/people.png)

## Run it (about 5 minutes)

Needs **Python 3.11 or newer** and Node 20+. Check with `python --version` first. On 3.10 or older, pip stops with "No matching distribution found for fastapi==0.165.2": that FastAPI release needs 3.11. Ubuntu 22.04 and older macOS ship an older Python, so install 3.11+ and make the venv with it (for example `python3.12 -m venv .venv`).

The pins were checked to resolve from PyPI, using prebuilt wheels, on Linux, macOS (Intel and Apple silicon) and Windows, for Python 3.11, 3.12, 3.13 and 3.14.

```bash
python -m venv .venv
.venv/Scripts/pip install -r backend/requirements.txt      # macOS/Linux: .venv/bin/pip
cd frontend && npm install && npm run build && cd ..
cd backend && ../.venv/Scripts/python -m uvicorn app.main:app --port 8000
```

Open http://127.0.0.1:8000. Or run `./run.sh` or `./run.ps1`, which do the same steps.

- **Defaults:** no `.env`, no keys, no model needed. Without them the app runs in dry mode: "send" writes a `.eml` file to `.data/outbox/`, and drafts come from the deterministic template.
- **Click through without a CV:** run `python backend/scripts/load_demo.py`, which loads a demo profile and four drafts through the real API.
- **Local model (optional):** install [Ollama](https://ollama.com), run `ollama pull qwen2.5:3b-instruct`, and set `OLLAMA_MODEL=qwen2.5:3b-instruct` in `.env` (use 7B if you have 8 GB of VRAM). If the model is not reachable, every step falls back to the template.
- **Whole flow from the command line:** `python backend/scripts/run_flow.py --github <user> --site <url> --out report.md` runs profile, ranking, research, pitches and a dry send, then writes a readable report.
- **Custom send:** open Settings and add your SMTP (a Gmail app password works) and your own addresses. The To field on a draft accepts only those addresses.
- **Send to founders (opt-in):** in Settings, set "Send by SMTP", add your mail server, and tick "Let campaigns email founders". Only campaign emails you approved go out, to verified or published addresses only, at most 20 a day by default (max 50).
- **Test send (optional):** copy `.env.example` to `.env`, then set `SEND_MODE=test`, `TEST_RECIPIENT` and `SMTP_*` (a Gmail app password works). Mail goes to `TEST_RECIPIENT` only. A guard re-checks To, Cc and Bcc right before SMTP, and a unit test covers it.
- **Frontend dev server:** `cd frontend && npm run dev` serves on :5173 and proxies `/api`.
- **Docker:** `docker compose up --build`. The Dockerfile is written but was not run on the build machine.

## Run it online (Vercel + Groq)

The repo deploys to Vercel as it is. `vercel.json` builds the frontend, and `api/index.py` serves the API.

1. Get a Groq API key at https://console.groq.com/keys.
2. In Vercel, import this repo. Under Settings → Environment Variables, add `GROQ_API_KEY`. You can also add `GITHUB_TOKEN` (a token with no scopes), so visitors don't share GitHub's limit of 60 calls an hour.
3. Deploy. Research and drafts are written by `openai/gpt-oss-120b` on Groq. Without a key, the template writes them.

`api/index.py` turns on online mode (`PUBLIC_MODE`):
- **Private workspaces.** Each browser gets its own workspace, keyed by a random HttpOnly cookie. Nobody sees anyone else's CV or drafts. A workspace is deleted after 2 days with no activity.
- **Profile and draft restore.** Vercel keeps files only in `/tmp`, and the server instance can change between two clicks. Your confirmed profile, each founder's brief and each draft are also stored in your browser and put back automatically, so going back to a founder never researches or rewrites the draft. Only "Research again" does.
- **Only your own pages.** Visitors see their founders, the founder page, the tracker and chat. The workbench (startup database, email study, run logs, voice tools) is for the operator; online the server returns 404 for it.
- **No sending.** Online, ieys never sends email and never uses the operator's mail settings. You download the .eml or copy the draft, then send it yourself.
- **Model limits.** Each browser gets 60 model calls an hour, and the whole site gets 2,000 a day, so no single visitor can use up the key.
- **Safe fetching.** ieys won't fetch portfolio URLs that point at localhost or private addresses.
- **Where your data goes.** With Groq, your confirmed facts and the startup pages are sent to Groq. Locally with Ollama, nothing leaves your machine.

## Screens

| Screen | What it does |
|---|---|
| Background | Upload a CV (PDF or text). Every extracted fact is shown with the line it came from, so you can edit, delete, or set your part in a project ("built", "worked on"). Then three short questions and your preferences. |
| People | Founders ranked out of 100. Each score splits into six parts, and each part shows the fact on their side and on yours. Missing facts are listed as unknown and never guessed. |
| Profile | Founder bio and background, company facts with source links, and the best email route with how sure we are of it. |
| Emails | The draft with live checks (length, dashes, lowercase, banned phrases, claims). Every sentence is linked to its source. Edits are saved as revisions. |
| Campaigns | Pick founders (filters, one per company), write all first emails and follow-ups, review each against the same checks, approve, then send or export what is due. Edits to a first email happen on the founder page. |
| Tracker | One row per founder, built from an event log. Only "marked sent" (or a campaign send) counts as contact. A follow-up is due after 5 days. Exports to CSV. |
| Chat | The same flow as a conversation, and the same bot you can connect to WhatsApp or SMS. |
| Inspector | Every model or template run, with its prompt, output, time and checks. |
| Data | "Hiring in India now" (37 companies from 3,302 Hacker News job posts over 12 months; the 13 that published an address for applicants are also in the main ranking), the startup database, where each row came from, and the email study. |

## The chat bot (web, SMS, WhatsApp)

Paste your CV, or attach it as a PDF, and say `yes` to confirm what it read. It then asks three questions. After that:

| Command | What it does |
|---|---|
| `matches` | founders ranked by what you share |
| `matches in bengaluru`, `matches voice agents` | the same list, filtered by city or by what they build |
| `3`, `about optifye`, `kushal` | why that founder, by list number, name or company |
| `research 3` | their cited brief: what they build, signals, and what you could ship for them |
| `draft 3` | write to them |
| `rewrite` | another version of the draft |
| `me` | the facts ieys has confirmed about you |
| `edit …` | change the draft |
| `send` | a test copy to yourself |
| `sent` | log that you emailed them yourself |
| `replied` / `bounced` | log what happened |
| `status` | your outreach and follow-ups |

You can also just ask ("who works on drones in Delhi?"). Rules answer first. Only when none matches and a model is configured, the model picks one of the commands above; it never writes the reply itself, and it never invents a name.

In the web chat, replies come as cards (a match list, a founder, a draft with "open in my mail", a research brief, your outreach) with buttons for the next step. SMS and WhatsApp get the same facts as text.

The bot calls the same services as the web app, so a draft written in chat is the same draft on the Emails screen.

To put it on your phone:
1. Set `CHAT_ALLOWED_SENDERS` to your own number. Every other number is ignored.
2. Expose the app over https (for example `cloudflared tunnel --url localhost:8000`) and set `PUBLIC_BASE_URL`.
3. Connect one of the two channels:
   - **Twilio (SMS, or the free WhatsApp sandbox):** set the incoming-message webhook to `PUBLIC_BASE_URL/webhooks/twilio` and set `TWILIO_AUTH_TOKEN`.
   - **WhatsApp Cloud API (Meta):** register `PUBLIC_BASE_URL/webhooks/whatsapp` and set the `WHATSAPP_*` values.

Each channel stays off until its secret is set, and every request's signature is checked. Neither channel was tested against a live Twilio or Meta account. The tests sign requests the way each provider documents.

## Checks

```bash
.venv/Scripts/python -m pytest backend/tests -q
```

The 73 tests cover:
- the CV parser, including that team projects are not claimed as solo work
- the ranker's evidence and unknowns
- every draft check
- the send guard
- the full web flow
- the full chat flow
- the webhooks refusing unsigned requests and unknown numbers
- CVs in four real layouts (PDF), the ranker's location and pay rules, marketing openings and thin links in drafts
- the online workspace coming back from the browser's copy when a server instance loses it

## Rebuild the data (optional)

The committed `data/seed.db` is built offline from `data/sources.json`, so a fresh clone needs no network.

```bash
python backend/scripts/discover_yc.py      # yc-oss dataset -> India candidates CSV
python backend/scripts/fetch_sources.py    # polite fetch: robots.txt, 2 s per host, disk cache
python backend/scripts/seed_startups.py    # offline -> data/seed.db
python backend/scripts/email_study.py      # DNS + SMTP RCPT checks, no mail sent (needs outbound port 25)
python backend/scripts/hn_hiring.py --check   # HN "Who is hiring?" India posts -> data/hn_leads.json
```

## What stays private

These are git-ignored:
- `.data/`: your CV, profile, drafts, outbox, chat log, and the unmasked email study
- `.env`
- `data/cache/`

The committed `data/email_study.json` masks every address the company did not publish itself.

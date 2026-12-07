# Decisions (ieys)

This file records the choices that shaped the tool, what was tried and dropped, and what the real sample showed. Numbers come from `data/email_study.json` and `data/seed.db` unless stated otherwise.

## Three rules the code follows

1. **Every fact has exactly one owner.** A fact row belongs to a person, a startup, or a version of my profile, and a database CHECK constraint enforces this. Each fact carries its source URL (or "answer q2", or a CV line) and the excerpt it came from. The ranker and the drafter can only point at fact ids. They never write facts of their own.
2. **Finding an address is not verifying it.** Candidates (published, pattern from a published staff address, pattern guess) are stored separately from check results. "Verified" means one thing only: the SMTP server accepted the mailbox and rejected a random address on the same domain. A catch-all acceptance is labelled catch-all, never verified.
3. **Drafts are revisions, and events belong to a revision.** An edit adds a revision. A test send or a "marked sent" event records which revision it was. Editing one draft hashes every other draft before and after the edit, and the test suite checks that nothing else changed.

## Sourcing

- **Discovery from the yc-oss dataset, not YC's directory.** YC's robots.txt disallows the `/companies?` query pages, while individual company pages are allowed. yc-oss is a public JSON mirror of the directory. Filters: India with a word boundary (the first regex matched "Indianapolis"), Active, team of 50 or fewer, batch 2021 or later, themes I care about. That gave 39 candidates, and I kept 30. A second pass on 7 Dec (team of 100 or fewer, batch 2019 or later) added 12, plus 3 YC companies with India teams listed under San Francisco and 7 more manual leads.
- **11 manual leads** came from my own reading. Founders count as confirmed only if their own company site names them. That held for TrueFoundry (3), FlytBase (1) and Smallest.ai (1). The rest show "not confirmed" in the UI and are not used to claim anything.
- **Never automated:** LinkedIn, Wellfound, Crunchbase, Tracxn. The fetcher has a hard-coded refusal list, checks robots.txt for every URL, waits 2 s between requests to one host, and caches to disk so a rerun does not hit anyone.
- **Two phases.** `fetch_sources.py` is the only online step and writes `data/sources.json`. `seed_startups.py` is offline and deterministic. A fresh clone works without the network, and a reviewer can diff exactly what was collected.
- **Bios:** schools and past employers are extracted from YC founder bios with regexes plus a stoplist. Fixes along the way:
  - "McKinsey & Company" was being split on "&".
  - The university pattern captured too much.
  - "HFT" and "Google Scholar" were being taken as employers.
- **Pay** is read only from YC job posts, labelled full-time, and compared against a monthly floor. When it is missing it stays unknown.

**Curation time:** TODO(Ashish), fill in your measured hours for reading, choosing and writing the hard questions. The machine time is in the study below.

## Email study (real sample, first run 2026-12-06, re-run 2026-12-07 after adding founders)

- **Cohort:** 53 startups with at least one confirmed founder, 104 founders, 83 of them with a public bio. (First run: 33 startups, 64 founders.)
- **Port 25** was open from the build machine. A control connection to Gmail's MX answered.

How addresses were found:

| Source | Founders |
|---|---|
| Published by the company, naming the person | 3 |
| Pattern taken from a published staff address | 3 |
| Pattern guess only | 98 |
| Shared inboxes found (hello@, careers@; not people, not used as a founder address) | 37 |

202 candidate addresses were checked, using RCPT TO only with a null sender. No DATA was sent, so no mail went out. Each address took about 0.22 s.

Best result per founder:

| Result | Founders | Meaning |
|---|---|---|
| verified | 28 | mailbox accepted, random address rejected |
| catch-all | 61 | the domain accepts anything, so nothing is proven |
| unknown | 13 | 22 policy refusals of our IP (5.7.x), 4 servers closed the connection before RCPT |
| invalid | 2 | the domain does not exist |

Domains: 52 of 53 have valid MX records, 32 are catch-all, 14 are not and 7 could not be tested. 46 are hosted on Google Workspace.

Two mistakes during the study:
- **5.7.x replies were first counted as "invalid".** They are refusals of *our IP*, not answers about the mailbox, so they are now classified as "policy" and reported as unknown.
- **Every non-published address is masked** in the committed file. The full results stay in the ignored `.data/email_study_private.json`.

**What this means:** most small Indian startups run on Google Workspace with catch-all turned on, so SMTP checking proves little for them. The cheap win is the 14 non-catch-all domains. The expensive part is the rest.

## Ranking

The score is 100 points across six parts, with weights in `config/weights.yaml`. Each part returns evidence for both sides plus a list of unknowns. Changes after looking at real output:

- **Generic infra dominated.** Almost every devtools or infra company scored high on "skills" because my CV mentions APIs and cloud. Generic themes (infra, devtools) now count half.
- **Interests counted my skills twice.** The interests part had been matching themes inferred from my CV, which skills already counts. It now uses only facts that came from my own answers.
- **Wrong reason for Bolna.** Bolna (voice agents) was matched through an unrelated project before the fix. Afterwards it matches through NERV, my voice and mock-interview project, which is the honest link.
- **Skills saturated.** With the bigger database, 40 of 64 founders still hit the 25-point skills cap: any two shared themes gave full marks, and the skills listed on the CV were never used. Skills now split into theme coverage (15, rare themes weighted up by inverse frequency) and shared stack (10, tools named in the company's own job posts and pages). The cap is now rare and points spread from 0 to 25.
- **Stack false positives.** The first stack pass matched "ROs" (repair orders, on a dealership site) as ROS, and a founder's bio on an about page ("image recognition") as the company's stack. Capitalised aliases now match case on company pages, and about, team and contact pages are not read for stack.
- **"research" was too loose.** SCOUT, a web research agent, was tagged as ML research and matched research labs. The theme now needs ML research words (research lab, reinforcement learning, foundation models, publications).
- **Draft and score agree.** The draft now leads with the projects the ranker cited for that founder.
- **Team projects.** The CV parser marks a project "worked on" when the text says it was a team effort ("10-person team", "we", "co-built"). The confirm screen lets you change it. A draft that said "i built skydra" was wrong for a 10-person team.

The planner turns a score into depth:
- **full** (35 or more): model if available, else template
- **light**: template
- **skip** (below 12): explained rather than drafted. You can still ask for one.

## Drafting

- **Evidence is chosen in code, not by the model.** The writer gets 2 to 4 numbered claims and can only arrange them. A validator rejects:
  - any number or proper noun not in the claims
  - more than 90 words
  - dashes, capitals outside links, banned phrases
  - more than two questions
  - a missing footer
- **LangGraph only for the draft loop,** because it really is a loop: write → validate → rewrite with the reasons, up to 3 attempts → template fallback. Everything else is plain functions.
- **The template is a full path, not a degraded one.** It passes the same validators and is what runs without Ollama. All drafts in the demo and the tests come from it, because Ollama was not installed on the build machine. **The live-model path is not tested end to end.**
- **Voice learning:** if you delete the same phrase in 3 or more separate drafts, it becomes a suggested banned phrase. You choose Keep or No thanks, and nothing changes silently.

## Sending

`SEND_MODE` is `dry` (writes a `.eml`) or `test` (SMTP to `TEST_RECIPIENT`). `guard()` runs right before SMTP and refuses unless To, Cc and Bcc are exactly the allowed addresses, and `test_send_guard.py` covers it. By default, contacting a founder happens outside the tool. You mark it sent, and the 5-day follow-up clock starts from that event.

**Campaigns and opt-in founder sending (added 2026-12-07).** The brief forbade emailing founders during the assignment, so this stays **off by default** and is impossible online. When you switch it on locally:
- Only campaign messages you approved go out, and each is re-validated right before sending.
- The To address is looked up by the server (`best_contact`) and must be verified, published by the company, or published for applicants in an HN post. The browser never supplies it, and `guard()` is called with exactly that one address. Catch-all and guessed addresses are never sent to; those founders show "send this one yourself".
- At most 20 founder emails per 24 hours by default (50 max), because a fresh sender domain that sends more gets flagged.
- Every email carries a plain opt-out line and a `List-Unsubscribe` header. Follow-ups thread under the first email (`In-Reply-To`).
- A reply, bounce or close logged for a founder stops every step not yet sent. Step 0 is skipped if the founder was already contacted outside the campaign.
- Follow-ups are written by code, not the model: one project the first email did not use, their hard question, or a one-line close. Each passes the same validator, with the follow-up framing ("following up on my earlier email") as a claim on my side.

There is no background scheduler: "Send what is due" runs the schedule when you press it. A cron job would need a server that stays up, and pressing a button keeps a person in the loop for every batch.

## Chat bot (web, SMS, WhatsApp)

The brief's flow fits a conversation well, so ieys can also be texted.

- **One engine, thin doors.** `chat.py` turns a message into replies and keeps a small state per sender:
  - confirm the CV, then three questions, then idle
  - while idle: matches, profile, draft, edit, send, sent, status

  It calls the same services as the web app, so it has no second copy of any rule. `channels.py` adapts three doors to it: the web chat, Twilio (SMS and the WhatsApp sandbox), and Meta's WhatsApp Cloud API.
- **Rules, not a model, for commands.** A dozen commands are matched by plain patterns. Every reply can be explained, and a misread costs one "say help" message instead of a wrong action.
- **Closed by default.**
  - A remote door returns 503 until its secret is in `.env`.
  - Every request's HMAC signature is checked: SHA-1 for Twilio, SHA-256 for Meta.
  - Only numbers in `CHAT_ALLOWED_SENDERS` get a reply, because this is a one-person tool and the bot can read your profile.
  - `send` in chat is the same guarded test send.
- **No SDKs.** Twilio takes a small XML reply (TwiML), and Meta takes one HTTPS POST per message. Both are done with the standard library and httpx, so there are no new dependencies.
- **Not tested live.** The tests forge and verify signatures the way each provider documents, but I did not connect a real Twilio or Meta account.
- **Cost.**
  - The web chat is free.
  - Incoming WhatsApp messages are free. Since 1 Oct 2026 Meta charges per service reply above a free monthly allowance; at one user's volume that is small. Check the current rate.
  - Twilio's WhatsApp sandbox is free for testing. SMS costs per message.

## Brand

The name is ieys, said like "eyes". The mark is a hand-drawn pair of eyes: single wobbly strokes that overshoot where they close. The pupils follow the cursor, and the eyes blink now and then; both stop when reduced motion is on.

Colours are warm paper, ink, and one highlighter yellow. The yellow marks the current page, page titles, and the chat bot.

Backdoor AI was a reference for the chat-first idea (reply send, edit or skip to each draft) and for a frank, lowercase voice. No layout, copy or asset was taken from it or from Mapped.

## Build machine quirks

Windows Application Control on the build machine blocks some unsigned native binaries:
- **Rollup's native binary** is replaced with `@rollup/wasm-node` through an npm override.
- **ormsgpack 1.13.1** was blocked, so `ormsgpack` is pinned to 1.12.2, which loads. It is a LangGraph dependency.

Neither change affects other machines.

## Research agent and pitch emails (v0.3)

- **Model:** Ollama `qwen2.5:3b-instruct`. The build laptop's GPU (GTX 1650) has 4 GB, so the 7B model would not fit; the 3B model runs fully on the GPU at about 44 tokens a second. `OLLAMA_MODEL` switches it on a bigger machine. With no model running, every step still works on its deterministic fallback.
- **Research is a fixed pipeline, not an open-ended agent.** The steps are:
  1. **Gather:** the startup's own pages, its YC listing and job posts, up to 3 product, docs, blog or pricing pages (polite fetch), and its GitHub org.
  2. **Snippet:** split the text into numbered snippets.
  3. **Brief:** the model writes product, customers, signals, challenges and offers, citing snippet ids.
  4. **Check:** points with a missing or unknown citation are dropped, and the drop count is shown.
- **Offers must quote you.** An offer's "because" has to share words with one of your confirmed facts, or it is dropped. The prompt asks for small first-month work, not "rebuild their product".
- **The proof sentence is never model text.** The first run with the model wrote "built atlas-replay-lab, a custom flight controller", which put Kalam Labs' feature onto one of my repos, and the checks passed it because both names were known. Now the model only picks a project id, and the sentence is rendered from that confirmed fact. Style rules (lowercase, no dashes) are applied by code after the model writes, because a 3B model breaks them often; that pass never changes facts.
- **Profile ingestion:**
  - **GitHub:** the public API with no token. Repos behind your CV projects come first. Clones, practice and tutorial repos are skipped.
  - **Personal site:** fetched politely. Projects are kept only if the model's quote is really on the page; a JavaScript-only site yields nothing, and the UI says so.
  - **LinkedIn and X:** never fetched. Paste the text instead.
- **Custom send:** SMTP and "my addresses" can be set in Settings. They are stored in `.data/`, and the password is never returned by the API. The To field is editable, but the guard accepts only your own addresses, because the brief forbids emailing founders during the assignment.
- **Minimal UX:** one column, three steps (you → who → email), then a write page with the cited brief next to the email. The detailed screens remain under "Workbench".

## Rejected alternatives

| Option | Why not |
|---|---|
| Scraping LinkedIn or Crunchbase for founders | Their terms forbid it, and the brief says to respect every site. |
| A paid finder (Hunter, Apollo) as the main source | Costs money per lookup, can't be explained line by line, and still returns "accept-all" on the same catch-all domains. |
| Postgres + pgvector | One user, a few hundred rows. SQLite FTS5 search is instant and the whole database ships in the repo. |
| Embedding similarity for ranking | Not explainable as "this fact meets that fact". Keyword themes with aliases are crude but every point can be shown. |
| Letting the model choose facts | It is the easiest way to invent things. The model only writes sentences. |
| Rollup's native binary | Windows Application Control on the build machine blocks unsigned `.node` files, so `@rollup/wasm-node` is used through an npm override. |
| A WhatsApp or Twilio SDK | Two small HTTP shapes do not need a dependency I would have to explain. |
| Letting the model route chat commands | A wrong guess could draft or log the wrong founder. Plain patterns are predictable, and "help" lists them. |
| An open bot that anyone can text | It can read your profile and drafts, so only allowlisted numbers get a reply. |

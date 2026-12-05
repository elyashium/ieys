# Decisions

This file records the choices that shaped the tool, what was tried and dropped, and what the real sample showed. Numbers come from `data/email_study.json` and `data/seed.db` unless stated otherwise.

## Three rules the code follows

1. **Every fact has exactly one owner.** A fact row belongs to a person, a startup, or a version of my profile, and a database CHECK constraint enforces this. Each fact carries its source URL (or "answer q2", or a CV line) and the excerpt it came from. The ranker and the drafter can only point at fact ids. They never write facts of their own.
2. **Finding an address is not verifying it.** Candidates (published, pattern from a published staff address, pattern guess) are stored separately from check results. "Verified" means one thing only: the SMTP server accepted the mailbox and rejected a random address on the same domain. A catch-all acceptance is labelled catch-all, never verified.
3. **Drafts are revisions, and events belong to a revision.** An edit adds a revision. A test send or a "marked sent" event records which revision it was. Editing one draft hashes every other draft before and after the edit, and the test suite checks that nothing else changed.

## Sourcing

- **Discovery from the yc-oss dataset, not YC's directory.** YC's robots.txt disallows the `/companies?` query pages, while individual company pages are allowed. yc-oss is a public JSON mirror of the directory. Filters: India with a word boundary (the first regex matched "Indianapolis"), Active, team of 50 or fewer, batch 2021 or later, themes I care about. That gave 39 candidates, and I kept 30.
- **11 manual leads** came from my own reading. Founders count as confirmed only if their own company site names them. That held for TrueFoundry (3), FlytBase (1) and Smallest.ai (1). The rest show "not confirmed" in the UI and are not used to claim anything.
- **Never automated:** LinkedIn, Wellfound, Crunchbase, Tracxn. The fetcher has a hard-coded refusal list, checks robots.txt for every URL, waits 2 s between requests to one host, and caches to disk so a rerun does not hit anyone.
- **Two phases.** `fetch_sources.py` is the only online step and writes `data/sources.json`. `seed_startups.py` is offline and deterministic. A fresh clone works without the network, and a reviewer can diff exactly what was collected.
- **Bios:** schools and past employers are extracted from YC founder bios with regexes plus a stoplist. Fixes along the way:
  - "McKinsey & Company" was being split on "&".
  - The university pattern captured too much.
  - "HFT" and "Google Scholar" were being taken as employers.
- **Pay** is read only from YC job posts, labelled full-time, and compared against a monthly floor. When it is missing it stays unknown.

**Curation time:** TODO(Ashish), fill in your measured hours for reading, choosing and writing the hard questions. The machine time is in the study below.

## Email study (real sample, run 2026-12-06)

- **Cohort:** 33 startups with at least one confirmed founder, 64 founders, 57 of them with a public bio.
- **Port 25** was open from the build machine. A control connection to Gmail's MX answered.

How addresses were found:

| Source | Founders |
|---|---|
| Published by the company, naming the person | 2 |
| Pattern taken from a published staff address | 2 |
| Pattern guess only | 60 |
| Shared inboxes found (hello@, careers@; not people, not used as a founder address) | 21 |

124 candidate addresses were checked, using RCPT TO only with a null sender. No DATA was sent, so no mail went out. Each address took about 0.21 s.

Best result per founder:

| Result | Founders | Meaning |
|---|---|---|
| verified | 19 | mailbox accepted, random address rejected |
| catch-all | 37 | the domain accepts anything, so nothing is proven |
| unknown | 6 | 8 policy refusals of our IP (5.7.x), 4 servers closed the connection before RCPT |
| invalid | 2 | the domain does not exist |

Domains: 32 of 33 have valid MX records, 19 are catch-all and 10 are not. 29 are hosted on Google Workspace.

Two mistakes during the study:
- **5.7.x replies were first counted as "invalid".** They are refusals of *our IP*, not answers about the mailbox, so they are now classified as "policy" and reported as unknown.
- **Every non-published address is masked** in the committed file. The full results stay in the ignored `.data/email_study_private.json`.

**What this means:** most small Indian startups run on Google Workspace with catch-all turned on, so SMTP checking proves little for them. The cheap win is the 10 non-catch-all domains. The expensive part is the rest.

## Ranking

The score is 100 points across six parts, with weights in `config/weights.yaml`. Each part returns evidence for both sides plus a list of unknowns. Changes after looking at real output:

- **Generic infra dominated.** Almost every devtools or infra company scored high on "skills" because my CV mentions APIs and cloud. Generic themes (infra, devtools) now count half.
- **Interests counted my skills twice.** The interests part had been matching themes inferred from my CV, which skills already counts. It now uses only facts that came from my own answers.
- **Wrong reason for Bolna.** Bolna (voice agents) was matched through an unrelated project before the fix. Afterwards it matches through NERV, my voice and mock-interview project, which is the honest link.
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

`SEND_MODE` is `dry` (writes a `.eml`) or `test` (SMTP to `TEST_RECIPIENT`). There is no third mode. `guard()` runs right before SMTP and refuses unless To, Cc and Bcc are exactly the test address, and `test_send_guard.py` covers it. Contacting a founder happens outside the tool. You mark it sent, and the 5-day follow-up clock starts from that event.

## Rejected alternatives

| Option | Why not |
|---|---|
| Scraping LinkedIn or Crunchbase for founders | Their terms forbid it, and the brief says to respect every site. |
| A paid finder (Hunter, Apollo) as the main source | Costs money per lookup, can't be explained line by line, and still returns "accept-all" on the same catch-all domains. |
| Postgres + pgvector | One user, a few hundred rows. SQLite FTS5 search is instant and the whole database ships in the repo. |
| Embedding similarity for ranking | Not explainable as "this fact meets that fact". Keyword themes with aliases are crude but every point can be shown. |
| Letting the model choose facts | It is the easiest way to invent things. The model only writes sentences. |
| Rollup's native binary | Windows Application Control on the build machine blocks unsigned `.node` files, so `@rollup/wasm-node` is used through an npm override. |

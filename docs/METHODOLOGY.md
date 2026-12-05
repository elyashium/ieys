# Methodology

Draft for the Google Doc. The headings follow the brief's order. Numbers come from the real sample in `data/email_study.json`, run on 6 Dec 2026.

## Approach

The tool works for one person: me, a student looking for work at small Indian startups. The question it answers is not "who are the most founders I can email" but "which founders share something real with me, and what can I truthfully say about it". So the database is small and every fact in it has a source. The ranking shows its evidence, and a draft cannot state anything that is not a sourced fact about them or a confirmed fact about me.

The flow follows the brief:
1. Upload a CV and answer three questions.
2. Confirm every extracted fact.
3. See founders ranked, with reasons.
4. Open a profile.
5. Review and edit a draft that checks itself as you type.
6. Test send it to yourself.
7. Track what you actually sent, with a 5-day follow-up.

## Data sourcing

- **Discovery:** the public yc-oss dataset (a JSON mirror of YC's directory), filtered to India (word boundary), active, team of 50 or fewer, batch 2021 or later, and the themes I care about. That gave 39 candidates; 30 kept.
- **Plus:** 11 startups from my own reading.
- **Facts:**
  - YC company pages (allowed by robots.txt) give founders, bios and job pay.
  - Each company's own site gives the home, about, team, contact and careers pages.
- **Politeness:** robots.txt is checked for every URL, there are 2 seconds between requests to the same host, everything is cached to disk, and the fetcher refuses LinkedIn, Wellfound, Crunchbase and Tracxn outright.
- **Result:** 41 startups and 79 people. 64 founders are confirmed (named on their YC page or their own site), and 57 have a public bio. For the manual leads, a founder counts as confirmed only if the company's own site names them. Five did, and the rest are shown as unconfirmed and never used in a claim.

## Email-finding method

Finding and verifying are separate steps.

**Find:**
1. A personal address the company published itself.
2. A pattern learned from a published staff address (for example, `first@`).
3. Common patterns, as a guess.

Shared inboxes (hello@, careers@) are recorded but never treated as a founder's address.

**Verify:**
1. MX lookup.
2. Open an SMTP session with a null sender and ask the server about a random address on the domain, then each candidate (RCPT TO only, then QUIT, so no mail is sent).
3. If the random address is accepted, the domain is catch-all and nothing is proven.

"Verified" therefore means the mailbox was accepted *and* the random address was rejected.

Results for 64 founders (124 addresses checked, about 0.21 s each):

| Result | Founders |
|---|---|
| Verified | 19 (30%) |
| Catch-all | 37 (58%) |
| Unknown | 6 (9%): 8 policy refusals of our IP, 4 dropped connections |
| Invalid | 2 (domain does not exist) |

29 of 33 domains run on Google Workspace, and 19 are catch-all. Only 2 founders had a personal address published by their company.

## Matching and personalisation

**Score.** Every founder gets a score out of 100 in six parts:

| Part | Points |
|---|---|
| Skills and stack | 25 |
| Shared employer or org | 20 |
| Startup fit (sector, team size, city, pay) | 20 |
| School or city | 15 |
| Interests from my answers | 15 |
| Reachability | 5 |

- Each part shows the fact on their side and the fact on mine.
- A missing fact is listed as unknown and scores zero, never a guess.
- Changes after reading real output:
  - Generic themes like infra count half.
  - Interests use only my answers, so skills are not counted twice.

**Draft.** The score decides how much effort a draft gets: full, light, or skip with a reason. The drafter is given numbered claims:
- the company's product, paraphrased from its own description
- a shared school or employer, if one exists
- one or two of my projects that share their themes

It must:
- open with their product
- ask one hard question I wrote for that startup
- give one proof sentence with links
- end with a short close

Validators check: under 90 words, lowercase, no dashes, no banned phrases, at most two questions, the footer, and that every number and name appears in the claims. A team project is written as "worked on", not "built".

## Tools and AI used

- **Python, FastAPI, SQLite with FTS5:** app and search.
- **pypdf:** CV text and links.
- **dnspython and smtplib:** MX and RCPT checks.
- **httpx:** the polite fetcher.
- **LangGraph:** only for the write, validate and rewrite loop.
- **Ollama with qwen2.5:7b-instruct (optional, local):** JSON-schema output. No key, no cost, and nothing leaves the laptop. When it is missing, a deterministic template writes the draft and passes the same validators. The demo and tests used the template; the model path was not tested on the build machine.
- **Claude Code:** used to build the code, with every choice reviewed and recorded in DECISIONS.md.
- **No paid APIs.**

## Tech stack and architecture

**Backend:** FastAPI app over one SQLite file.
- **Tables:**
  - startups, people
  - profile versions, facts (one owner each)
  - email candidates and checks
  - drafts, revisions, edits
  - an append-only outreach event log
  - model runs
  - voice suggestions
- **Sourcing** is two phases: an online fetch writes `sources.json`, then an offline build writes `seed.db`. A fresh clone works without the network.
- **Private data:** the CV, drafts and outbox live in an ignored `.data/` folder.

**Frontend:** React with TypeScript, Tailwind and Vite, served by the same app.

**Sending:** dry (a `.eml` file) or test (SMTP to my own address only, guarded and unit-tested). There is no path to a founder's inbox.

**Inspector:** shows every run's prompt, output, time and validator result.

## Costs

**Measured.** Per founder there were about 1.9 candidate addresses (124 for 64) and about 0.4 s of SMTP checks, roughly 7 minutes of machine time per 1,000 founders. The fetch stage makes about 8 requests per startup. At 2 founders per startup that is roughly 4,000 requests per 1,000 founders: about 2 hours sequentially at the 2-second politeness gap, much less when spread across hosts.

**Formula.** Cost = infrastructure + N × (share of founders still unresolved) × (paid check price).

**Free case.** Own SMTP checks.
- Marginal cost: $0.
- Infrastructure: a machine with outbound port 25 open. The laptop worked; many clouds block port 25, so a small VPS that allows it costs a few dollars a month (check current prices).
- Per 1,000 founders: about 300 verified, 580 catch-all, 90 unknown.

**Paid case.** Send the unresolved addresses to a verification API at about $0.004–$0.008 per check (Emailable and NeverBounce list about $8 per 1,000 at small volumes; to be rechecked when writing). Two scenarios:

| Scenario | 1,000 founders | 100,000 founders |
|---|---|---|
| Only the 9% unknowns | about $0.75 | $40–75 |
| Everything not verified (70%) | about $5.60 | $280–560 |

**The catch.** A paid verifier will also say "accept-all" for catch-all domains, so the money mostly buys the unknowns back. The real cost is human: choosing startups and writing a hard question for each. That time is logged in DECISIONS.md.

## Limitations and trade-offs

- **The database is small** (41 startups) and leans on YC, because YC is the main source whose terms allow fetching founder pages. Non-YC Indian startups are under-represented.
- **58% of founders sit on catch-all domains.** For them the best the tool can say is "likely" or "pattern guess", and it says so.
- **Our IP was refused by some servers** (policy replies), and checks from a home connection can look like spam probing. Running at scale needs a clean IP, low volume, and a backoff.
- **Theme matching is keyword-based with aliases:** explainable but crude. It misses links a human would see.
- **The CV parser is built for one-column CVs.** Scanned PDFs are rejected, and the confirm screen exists because parsing will be wrong sometimes.
- **The live-model path is not tested end to end.** All demo drafts come from the template.
- **The hard questions and "why I want this" lines are written by hand,** which is the point, but it does not scale.

## Beyond the product

TODO(Ashish): your own section. What you would build next, what you learned from the email study, how you would use it for your own search.

# ieys: methodology

Draft for the Google Doc. The headings follow the brief's order. Numbers come from the real sample in `data/email_study.json`, run on 6 Dec 2026.

## Approach

**The problem as I understood it.** The brief asks for a Mapped-style cold-email workflow with five steps: add your background, find the right people, view a profile, review and send, track. It changes one thing: the people come from a database of Indian startups that I source myself. Underneath, it is checking three things:
- whether the whole flow works on a real sample
- whether the founder-email method is credible
- whether I make sensible, honest choices

So I read it as: "build the smallest tool where every step is real and every claim can be traced."

**What I built.** ieys is a web app and a chat bot.
1. You upload a CV. Every extracted fact is shown with the line it came from, and you confirm or fix it. Three short questions catch what a CV misses.
2. Founders from my database are ranked out of 100. Each point is backed by a fact on their side and a fact on yours.
3. A profile view shows the founder's background, the company's facts with sources, and how sure we are of their email.
4. A short draft opens with their product, asks one real question about their hardest problem, and offers one proof from your work. It is checked live: length, tone, and a source for every claim. You edit it, then send a test copy to yourself.
5. A tracker built on an event log shows who you contacted, who replied, and who needs a follow-up after 5 days.

**From brief to product.** I wrote down three rules before any code:
- every fact has exactly one owner and one source
- finding an address is a separate step from verifying it
- drafts are revisions, and every send or reply belongs to one

Then I built in this order:
1. Sourcing and the email study, because those are the hardest parts to fake.
2. The parser and the ranker.
3. The draft loop with its checks.
4. The screens.

Reading real output changed the product:
- A team project had been claimed as solo work ("i built skydra"), so the parser now marks your part in a project.
- Generic skills were inflating scores, so they now count half.

The chat bot came last. A cold-email assistant you can text fits how people actually job-hunt.

## Data sourcing

- **Discovery:** the public yc-oss dataset, a JSON mirror of YC's directory. I used it because YC's robots.txt disallows its search pages while allowing individual company pages. Filters: India (as a whole word; "Indianapolis" was matching), active, team of 50 or fewer, batch 2021 or later. That gave 39 candidates. A second pass (team of 100 or fewer, batch 2019 or later) added 12 more that fit the same themes.
- **Choosing:** I kept the 30 I would actually want to join: agents, voice, evals, vision, robotics and drones, devtools. These overlap with what I have built, and the teams are small enough that one engineer matters. Three YC companies with India-based teams (SigNoz, Chatwoot, Middleware) are listed under San Francisco, so the India filter missed them; I added them by hand from their YC pages. I added 18 more startups from my own reading.
- **Facts per startup:**
  - YC company pages give founders, bios and job pay.
  - Up to 4 YC job posts per company give the stack: their description and listed skills.
  - The company's own site gives the home, about, team, contact and careers pages.

  Each fact keeps its URL and the excerpt it came from. Pay is only taken from labelled full-time posts.
- **Politeness:** robots.txt is checked for every URL, there are 2 seconds between requests to one host, results are cached to disk, and a hard refusal list covers LinkedIn, Wellfound, Crunchbase and Tracxn. Fetching is one online step that writes `sources.json`. Building the database is a separate offline step, so anyone can rebuild it without touching a site.
- **Result:** 63 startups and 121 people. 104 founders are confirmed, at 53 startups, and 83 of them have a public bio. A founder from a manual lead counts as confirmed only if the company's own site names them. 16 did (ToolJet's and Garuda Aerospace's sites did not name theirs). The rest show as unconfirmed and are never used in an email.
- **Hiring now:** Hacker News "Who is hiring?" threads, January to December 2026, read through the public HN Search API (`backend/scripts/hn_hiring.py`, one request per thread, cached).
  - 3,302 job posts gave 37 companies hiring in India.
  - Removed: job seekers posting in the wrong thread, roles marked filled, and 3 large IT firms.
  - 19 published an address for applicants. After a hand review (dropping a large fund, a 1992 IT firm, two non-engineering roles, one non-India contract and one post with no product description) 13 joined the main database, each with one **hiring contact**: the person who posted (when the address is personal, e.g. `arnav@`) or the hiring inbox. These are the only contacts that asked to be emailed, so their reachability ranks highest ("asked to be emailed"). The topic and hard question for each are mine, written after reading the post.
  - Yield is about 1%, because the threads are mostly US companies. The list stays small, but each lead is current.
- **In all:** 76 startups (63 researched plus 13 hiring now). The app ranks 117 people: the 104 confirmed founders and the 13 hiring contacts. The landing page, the Founders page and this note use these same numbers.

## Email-finding method

Finding and verifying are two steps.

**Find**, in order of trust:
1. A personal address the company published itself.
2. A pattern learned from a published staff address (for example, `first@`).
3. Common patterns as a guess.

Shared inboxes (hello@, careers@) are recorded but never treated as a founder's address.

**Verify:**
1. Look up the domain's mail servers (MX).
2. Open an SMTP conversation with an empty sender, ask about a random address first, then each candidate, then hang up. No message is ever sent.
3. If the random address is accepted, the domain is "catch-all" and an acceptance proves nothing.

"Verified" therefore means one thing: the mailbox was accepted *and* the random address was rejected.

**Real sample (re-run 7 Dec 2026):** 104 founders, 202 addresses checked at about 0.22 s each.

| Result | Founders |
|---|---|
| Verified | 28 (27%) |
| Catch-all | 61 (59%) |
| Unknown | 13 (13%): 22 policy refusals of our IP, 4 servers dropped the connection |
| Invalid | 2 (the domain does not exist) |

46 of 53 domains run on Google Workspace, and most are catch-all. Only 3 founders had a personal address published by their company.

The 6 addresses published in HN job posts went through the same check: 2 verified, 3 catch-all, 1 unknown. A published address beats any guess, which is why the hiring threads are worth reading even at 1% yield.

**Cost per 1,000 founders:**
- Checking it ourselves: about 7 minutes of machine time and no money.
- Paying a verification service for what stays unresolved: about $0.75 to $5.60. See Costs.

## Matching and personalisation

**Ranking.** Every founder gets a score out of 100 in six parts:

| Part | Points |
|---|---|
| Skills and stack | 25 |
| Shared employer or org | 20 |
| Startup fit (sector, team size, city, pay) | 20 |
| School or city | 15 |
| Interests from your answers | 15 |
| Reachability | 5 |

- Each part returns its evidence on both sides, so the UI can show "their fact ↔ your fact" for every point.
- A missing fact is shown as unknown and earns nothing. It is never guessed.
- Two changes after reading real output:
  - Generic themes such as infra count half.
  - Interests use only your answers, so your skills are not counted twice.

**Skills and stack, in detail.** The 25 points split in two:
- **Themes (15):** the share of the company's themes your projects cover. Rare themes weigh more than common ones (by inverse frequency across the database), so sharing "drones" with 3 companies says more than sharing "agents" with 35. A project you "worked on" counts 0.85 of one you built. One matched theme out of one is not a full match.
- **Stack (10):** concrete tools (ROS, LangGraph, OpenTelemetry, FastAPI and about 60 more) named both by you and by the company in its job posts, YC description, homepage or careers page. A tool your project used counts more than one you only list under skills. Each company mention is stored as a `stack` fact with its URL and excerpt, so the chip opens the exact line. About, team and contact pages are skipped because they carry founder bios and customer quotes, not the company's stack.

Before the split, 40 of 64 founders sat at the 25-point cap, so the part could not tell them apart. Now the points spread from 0 to 25.

The score also decides effort: a full draft, a light draft, or "skip" with the reason shown.

**Keeping emails true.** Code picks the facts, not the model. The writer gets 2 to 4 numbered claims:
- the company's product, paraphrased from its own description
- a shared school or employer, if there is one
- your one or two projects that best fit their themes

It may only arrange them. Checks then reject a draft that:
- runs over 90 words
- uses dashes, capitals, or buzzwords from a banned list
- asks more than two questions
- states any number or name not in the claims

You see each sentence linked to its source. A team project says "worked on", never "built".

**Research before the pitch.** Before writing, a research agent reads the startup's own pages: home, product, docs, pricing and changelog (up to 3 extra pages, polite fetch), plus its YC listing and public GitHub repos.
1. The text is cut into numbered snippets S1, S2 and so on, and my confirmed facts are numbered M1, M2 and so on.
2. The local model writes a brief: product, customers, signals, hard problems, and what I could offer.
3. Code then drops:
   - any point that cites no snippet
   - any offer whose "because" does not share words with the M fact it cites
   - any offer that restates a feature they already have
   - any offer over 30 words

The email follows one shape: something true about them, one small thing I could take on, then a proof line. The proof line is copied from a confirmed project of mine and is never written by the model. In the sample run (docs/SAMPLE_RUN.md), 5 founders took 76 seconds, and every draft passed the checks.

**Keeping emails personal.** Each startup has one hard question I wrote about its real problem. For example, for a voice-AI company: how do you handle a caller switching between Hindi and English mid-sentence? A generic tool cannot invent that, and it is what makes a founder reply.

**Learning your voice.** If you delete the same phrase from 3 or more drafts, ieys suggests banning it. You choose Keep or No thanks, and nothing changes silently.

## Tools and AI used

- **Python, FastAPI, SQLite with FTS5:** the app and its search.
- **pypdf:** CV text and links.
- **dnspython and smtplib:** MX lookups and mailbox checks.
- **httpx:** the polite fetcher, and the chat channels.
- **LangGraph:** only for the write, check and rewrite loop, which really is a small graph.
- **Ollama with qwen2.5:3b-instruct (optional):** a local, open model that returns JSON in a fixed shape, at about 44 tokens per second on a 4 GB GTX 1650. No key, no cost, and nothing leaves the laptop. It writes the research briefs and the pitch emails, and pulls projects from a portfolio site; each project must quote the page. Use the 7B model with 8 GB of VRAM. When no model is running, a deterministic template writes the draft and passes the same checks. The tests use the template.
- **Groq with openai/gpt-oss-120b (online version):** the same JSON-schema calls through Groq's OpenAI-compatible API, using plain HTTP and no SDK. The key lives in the host's settings. Online there is a private workspace per browser, no SMTP, and a cap on model calls.
- **Public GitHub API and the HN Search API:** your own repos for profile facts, each startup's public repos, and the hiring threads.
- **React, TypeScript, Tailwind, Vite:** the UI.
- **Twilio or Meta (optional):** chat over WhatsApp or SMS, using plain HTTP with no SDK.
- **Claude Code:** my coding assistant for writing the code. I reviewed every choice and recorded it in DECISIONS.md.
- **No paid APIs. No API keys in the repository.**

## Tech stack and architecture

```
CV / chat message
      │
  FastAPI ── profile parser ── facts (one owner each, with sources)
      │                              │
      ├── ranker (6 parts, evidence both sides) ◄── startups + founders (seed.db, built offline)
      ├── draft loop (LangGraph: write → check → rewrite → template)
      ├── delivery (dry .eml | test to me only, guarded)
      ├── outreach event log → tracker, follow-ups, CSV
      └── chat engine ◄── web chat | Twilio webhook | WhatsApp Cloud webhook
```

- **One process, one SQLite file.**
  - Tables: profile versions, facts, startups, people, email candidates and checks, drafts and revisions, an append-only outreach log, model runs, chat sessions.
  - Your CV, drafts and chat log live in an ignored `.data/` folder.
- **One sourcing path.** Fetching writes `sources.json`, and an offline build writes `seed.db`. A fresh clone runs without the network.
- **Why these choices:**
  - It is one user and a few hundred rows, so SQLite is instant and ships inside the repo.
  - FastAPI keeps each route a few lines over plain functions.
  - Every part runs on a laptop with no account.
- **Inspector screen:** shows every model or template run with its prompt, output, time and checks.

## Costs

**Running it for one person:** $0. It runs on a laptop with a local model or the template, and the web chat needs nothing more.

**Measured per 1,000 founders:**
- **Machine time:** about 1.9 candidate addresses per founder and 0.4 s of SMTP checks, roughly 7 minutes in total.
- **Fetching:** about 8 requests per startup, at roughly 2 founders per startup. That is about 4,000 requests: around 2 hours one at a time with the 2-second gap, and much less when spread across hosts.

**Formula:** cost = infrastructure + N × (share still unresolved) × (price per check).

**Free case.** Checks run from our own machine.
- Money per check: $0.
- It needs outbound port 25. The laptop had it, but many clouds block it, so a small VPS that allows it costs a few dollars a month.
- Expected result per 1,000 founders: about 300 verified, 580 catch-all, 90 unknown.

**Paid case.** Send what is unresolved to a verification API at about $0.004–$0.008 per check (Emailable and NeverBounce list around $8 per 1,000 at small volume).

| Scenario | 1,000 founders | 100,000 founders |
|---|---|---|
| Only the 9% unknowns | about $0.75 | $40–75 |
| Everything not verified (70%) | about $5.60 | $280–560 |

**The catch:** a paid service also answers "accept-all" for catch-all domains, so the money mostly buys back the unknowns.

**Chat channels:**
- Incoming WhatsApp messages are free.
- Replies are charged per message by Meta beyond a free monthly allowance, which is small change at one person's volume.
- Twilio's WhatsApp sandbox is free for testing. SMS costs per message.

**The real cost is human:** choosing startups and writing a hard question for each. That time is logged in DECISIONS.md.

## Limitations and trade-offs

- **The database is small** (63 startups) and leans on YC, because YC is the main source whose terms allow reading founder pages. Non-YC startups are under-represented. I chose depth and honesty over size, as the brief asks.
- **59% of founders sit on catch-all domains.** For them, ieys says "likely" or "pattern guess" and never "verified".
- **Some mail servers refused our IP.** Checks from a home connection can look like spam probing. At scale this needs a clean IP, low volume and backoff.
- **Theme and stack matching is keyword-based with aliases.** It is explainable, but it misses links a person would see. Acronyms such as ROS or RAG match on company pages only when written that way ("ROs" on a dealership site means repair orders).
- **The CV parser is built for one-column CVs.** Scanned PDFs are rejected. The confirm screen exists because parsing will sometimes be wrong.
- **Not tested end to end:** the live-model path, and the WhatsApp and Twilio channels (tested with signed fake requests only).
- **Cut:**
  - sending from your own Gmail (the brief forbids real sends anyway)
  - reply detection from your inbox
  - a hosted multi-user version
  - automatic news-based discovery

## Beyond the product

*(My draft of this section, written for you to rework in your own words.)*

- **Make the inbox the interface.** Most people job-hunt from their phone. ieys already runs as a WhatsApp bot. The next step is a morning message: "3 new founders you share something with: send, edit or skip?" It would be backed by daily discovery from launches, funding news and new YC batches.
- **Close the loop with reality.** Connect Gmail with read-only scope:
  - log real sends and replies automatically
  - catch bounces, which turn a "catch-all guess" into "invalid"
  - learn which openers get replies, per sector

  Reply rate becomes the metric that tunes the ranking weights, not my intuition.
- **Turn the email problem into a shared asset.** Every bounce and every reply is evidence about an address. Across many users, a community-verified founder directory beats any SMTP check on catch-all domains. That fits Proofr's community-first distribution.
- **Scale engineering.**
  - Move fetching and checks to a queue with per-domain rate limits.
  - Run SMTP checks from a few warmed IPs.
  - Keep facts append-only with sources, so the "every claim is traced" guarantee holds at a million rows.
  - Use Postgres once there is more than one user.
- **Direction as product owner.** Stay on the side of fewer, better emails. Limit sends per day, keep "you press send" sacred, and make honesty visible: show the founder-facing email's sources to the user. Tools that spray AI email burn the channel for everyone. A tool that makes students write 5 great emails builds trust with founders, and founders are Proofr's other customer.

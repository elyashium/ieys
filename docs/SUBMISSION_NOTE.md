# Notes for the Tally form

## Your database and founder-email approach (short note)

**Startups:** 76 Indian startups. 63 were researched by hand, with 121 people, 104 of them confirmed founders at 53 startups. 13 more are hiring now, each with one hiring contact. The app ranks 117 people: 104 founders and 13 hiring contacts.
- **YC startups (45):** found through the public yc-oss dataset, because YC's robots.txt disallows its search pages but allows company pages. Filtered to India, active, 50 people or fewer, batch 2021 or later; I kept the 30 I would want to join (agents, voice, evals, vision, robotics, devtools). A second pass (100 people or fewer, batch 2019 or later) added 12, and 3 more have India teams but are listed under San Francisco.
- **Manual leads (18):** from my own reading. A founder counts as confirmed only if their own site names them.
- **How it was fetched:** respecting robots.txt, 2 s between requests to a host, cached, and never touching LinkedIn, Wellfound, Crunchbase or Tracxn.

**Founder emails:**
- **Finding:**
  1. An address the company published.
  2. A pattern taken from a published staff address.
  3. A pattern guess.
- **Checking:** MX lookup, then SMTP RCPT probes with no message sent. A random address is probed first to detect catch-all domains. An address counts as "verified" only if it was accepted and the random one was rejected.
- **Real sample of 104 founders:** 28 verified, 61 catch-all (unproven), 13 unknown (our IP was refused or the server hung up), 2 invalid.
- **Cost per 1,000 founders:** $0 checking ourselves (about 7 minutes of machine time), or about $0.75–$5.60 with a paid verifier for the unresolved ones. Catch-all domains stay unproven either way.

## Beyond the product (optional box)

ieys also runs as a WhatsApp or SMS bot on the same engine. Next steps would be:
- a daily "send, edit or skip" message from news-based discovery
- read-only Gmail to log replies and bounces automatically
- a community-verified founder directory built from those outcomes, which beats SMTP checks on catch-all domains

Full version in the Doc.

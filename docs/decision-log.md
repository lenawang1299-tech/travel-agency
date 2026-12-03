# Decision Log

One row per decision. Newest entries go at the bottom of each table. Dates are in Pacific time.

Status values: **Decided** (Lena has confirmed), **Recommended** (Claude's proposal, awaiting Lena), **Pending** (open question, no answer yet), **Superseded** (replaced by a later entry).

## Decided

| # | Date | Decision | Reason | Status |
|---|---|---|---|---|
| D1 | 2026-11-30 | The Feiwise proposal and implementation plan stay as written. | Lena reviewed it and said it needs no changes. | Decided |
| D2 | 2026-11-30 | This GitHub repository tracks the project (plans, trackers, checklist, code). | Lena linked the repo and asked for it to be used for tracking. | Decided |
| D3 | 2026-11-30 | Run a scraping feasibility test before building the portal. The build starts only if the test passes. | Web scraping is the biggest risk to the product; Lena wants it proven first, on as many sites as practical. | Decided |
| D4 | 2026-11-30 | No scraping at scale and no spending until Lena approves. | Standing rule in the product plan (Section 14, item 8) and the test plan (Section 2). | Decided |
| D5 | 2026-11-30 | Keep a decision log in the repo. | Lena asked for one. | Decided |
| D6 | 2026-11-30 | Scraping must serve seven goals: compare booking prices, explore cheaper combinations, find promotions, identify unusually low fares, monitor a user's trip, collect the details behind the price, and verify deals before alerting. | Lena's statement of what she wants from scraping. Each source in the test is scored against them (test plan, Section 1). | Decided |
| D7 | 2026-11-30 | Ruled out of testing: Travelpayouts Data API, Apify scrapers, and proxy networks. | Lena's choice. They are marked out of scope in the test plan and `feasibility/sources.yaml` and are never contacted. | Decided |
| D8 | 2026-11-30 | The final answer can be a combination of several tools, not limited to two, chosen as the safest and best-performing mix that together covers all seven goals. For example Firecrawl or Crawl4AI for promotions, combined with other tools for prices. | Lena's direction. No single tool covers every goal. | Decided |
| D9 | 2026-11-30 | Build the test now. | Lena's go-ahead. The harness lives in `feasibility/`. | Decided |
| D10 | 2026-11-30 | No personal accounts on any tool or website. No site or API may be able to block Lena's personal account. | Lena's requirement. The harness never logs in, uses an empty browser profile, and takes API keys only from separate-email accounts. | Decided |
| D11 | 2026-12-01 | Low-volume tests may touch sites whose terms ban automated access, within the harness limits (10 s gap, 30 a day per site, stop after two challenges). No logins, no CAPTCHA solving, no proxies. Ryanair stays held back pending the legal-review note in the test plan. | Lena's answer to P2 on a decision card. | Decided |
| D12 | 2026-12-01 | Build on SerpApi (flight prices) plus Firecrawl and Crawl4AI (promotions), without Duffel for now. Building starts if the remaining tests work out with these tools. Duffel live mode may be added later for advanced features (full fare rules); Lena can complete its identity checks then. | Covers six of seven goals and part of S6 (`docs/without-duffel.md`); avoids identity checks now. | Decided |
| D13 | 2026-12-01 | n8n is no longer used. Coordination is done by AI agents in code: an orchestrator agent calling specialist agents as tools, with a backend scheduled job for monitoring. The product plan (project file `Feiwise_Product_Implementation_Plan.md`, Sections 1, 6, 7, 11, 13, 14) and the README were updated to match. | Lena: the n8n instruction is outdated; using AI agents directly is fine. | Decided |

## Facts that changed the plan

| # | Date | Finding | Effect | Status |
|---|---|---|---|---|
| F1 | 2026-11-30 | Amadeus shut down its Self-Service API on 17 July 2026. Only contract-based Enterprise access remains. Source: news coverage, not yet re-checked against Amadeus's own site. | The proposal's first data source is unavailable. The test evaluates Duffel and SerpApi (Google Flights data) as replacements. | Recommended |
| F2 | 2026-11-30 | Kiwi's Tequila API is invitation-only; Skyscanner's API needs partner approval; the Aviasales live-search API requires 50,000 monthly users. | These are listed as not available for now. | Recommended |
| F3 | 2026-11-30 | Duffel charges $0.005 per search beyond 1,500 searches per booking. Feiwise does not sell tickets. | Expect to pay for every Duffel search. | Recommended |
| F4 | 2026-11-30 | Duffel says it offers more than 300 airlines. Its own pages confirm American Airlines, British Airways, Iberia, Lufthansa, Air France and KLM, and report easyJet going live in 2021. A new account gets most airlines at once; some need an extra request. The full current list was not readable from here. | Coverage for the specific LAX to Spain, Paris and UK airlines, and for budget carriers, is confirmed in the test, from the account's own airline list. | Recommended |
| F5 | 2026-11-30 | The cloud workspace this project runs in cannot reach travel websites (its network settings block them). | Real-site test stages need a cloud environment with network access, or another approved place to run. | Recommended |
| F6 | 2026-12-01 | First live run from a cloud server: real LAX to MAD fares loaded on Kayak, Momondo, Trip.com, Priceline, Kiwi.com and Google Flights. Skyscanner, Expedia, American, easyJet and Transavia blocked. Most airline sites need a headless browser. Details: `docs/stage1-results.md`. | Aggregators look like the main scraped price source; blocked sites need APIs or are dropped. One visit each, so reliability is still unproven. | Recommended |
| F7 | 2026-12-01 | API and promotion-page run: SerpApi returned real Google Flights fares for 7 of 7 flight searches (Q8 correctly empty), 8 to 16 options each. Duffel works but the key is a test token, so results are sandbox data. Firecrawl got promo fares from BA and Air France, Crawl4AI from Secret Flying. Norse Atlantic's site says all its flights are cancelled from 27 Nov 2026. Spend $0. Details: `docs/stage2-api-results.md`. | SerpApi is usable now; Duffel needs a live token to judge; promotions need both Firecrawl and Crawl4AI. | Recommended |
| F8 | 2026-12-01 | Without Duffel, six of seven goals are covered and S6 (fees and fare rules) partly. One SerpApi booking-options call gave the same LAX-MAD flight from 8 sellers ($354 to $513) with bag fees. Details: `docs/without-duffel.md`. | Duffel is optional for the test; the second price source becomes a scraped aggregator. | Recommended |
| F9 | 2026-12-03 | Stage 3 (72 hours, 9 rounds): SerpApi 63 of 63 searches and 36 of 36 seller lists worked; promo fares from Iberia, Vueling, BA, Air France and Secret Flying every round with Firecrawl or Crawl4AI; Norse dead. Formally GO-narrow (one Green price source); passes Lena's D12 condition. Details: `docs/stage3-repeat-runs.md`. | Building can start on SerpApi + Firecrawl + Crawl4AI. Follow-ups: second independent price source, 20-quote hand check, paid SerpApi plan before a pilot. | Recommended |

## Recommended by Claude, awaiting Lena's confirmation

| # | Date | Recommendation | Reason | Status |
|---|---|---|---|---|
| R1 | 2026-11-30 | Test plan as written in `docs/scraping-feasibility-test-plan.md`: about 45 sources, 9 standard searches, 5 stages, GO / GO-narrow / NO-GO criteria. | Matches the product plan's Phase 1 gate (18 of 20, zero critical-field errors, blocked vs no-offers, 72-hour run). | Recommended |
| R2 | 2026-11-30 | Also try the open-source tools Lena named: Crawl4AI, Firecrawl, Browser Use, Scrapling. | Lower software cost; the test shows which sites each can reach. | Recommended |
| R3 | 2026-11-30 | Volume limits for personal use: at most 30 searches per site per day, at least 10 seconds apart, one browser at a time; price checks every 6 hours; 1 to 3 tracked trips; stop a site for 24 hours after two CAPTCHAs or blocks. | Keeps the risk of blocks low and paid API costs small. These are conservative judgment, not published site limits. | Recommended |
| R4 | 2026-11-30 | Account-separation rules (the principle is now decided, see D10): never log in while scraping; use a clean browser profile, not everyday Chrome; sign up for API services with a separate email; use a dedicated inbox for promotional emails; keep airlines where Lena holds miles off her home connection. | Prevents a scraper block from affecting Lena's personal accounts. | Recommended |
| R5 | 2026-11-30 | Do not use CAPTCHA-solving services. Record a CAPTCHA or block as "blocked" and move on. | Avoids defeating access controls and the legal risk that comes with it. | Recommended |
| R6 | 2026-11-30 | If a public launch is possible later, build on sources a public product can keep using (paid APIs and sites whose terms allow access). | Avoids a rebuild when going live. | Recommended |
| R7 | 2026-11-30 | Lena's idea: search only after a user asks for a trip, and have an agent check in ("Do you still plan to travel?") and stop scraping when the answer is no. Claude's suggested timing: check in every two weeks, pause if there is no reply within a few days, and stop automatically once the travel dates pass. | Volume follows real demand; abandoned trips stop using searches. Extends the product plan's existing expiry and "booked" stop rules (Section 4.7). | Recommended (direction from Lena; timing awaits her confirmation) |

## Pending: open questions for Lena

| # | Date raised | Question | Why it matters | Status |
|---|---|---|---|---|
| P1 | 2026-11-30 | Is the $50 total spending cap for the test OK, with the per-stage caps in the test plan? | No paid step starts without it. | Pending |
| P2 | 2026-11-30 | May the test touch sites whose terms ban automated access (at low volume), or should they be excluded? | Decides how many of the big sites are tested at all. | Answered: yes, low volume (D11) |
| P3 | 2026-11-30 | May tests run from Lena's own computer as well as a cloud server? | Home connections are blocked less, but her home internet could be flagged by a site. | Pending |
| P4 | 2026-11-30 | Lena to open Duffel, SerpApi and (optional) Firecrawl accounts with a separate, non-personal email and provide the keys as environment secrets. | Needed for the API part of the test; free tiers cover the test. Claude cannot open accounts on her behalf. | Partly answered: Duffel (test token only), SerpApi and Firecrawl keys added 2026-12-01. A Duffel live token is still needed for real Duffel fares. |
| P5 | 2026-11-30 | Proxy networks are ruled out (D7). Still open: is Scrapling's stealth mode also ruled out? Until answered it is not used. | Raises reach but also terms-of-service risk. | Pending (proxies decided) |
| P6 | 2026-11-30 | Plan the test for private, personal use first, with public launch as a later decision? Or plan for public launch from the start? | Private-first relaxes the "works from a cloud server" requirement and lowers legal exposure; public-first keeps the stricter bar. | Pending |
| P7 | 2026-11-30 | Where should the real-site stages run? Options: a cloud environment with network access to travel sites, or Lena's computer. | The current cloud workspace is blocked from travel sites (F5). Building the test is approved (D9). | Answered: Lena set up an unrestricted cloud environment; Stage 0 and 1 ran there on 2026-12-01 |
| P8 | 2026-12-01 | Duffel live mode needs identity checks (KYC, run by Stripe for US accounts; likely SSN or an EIN). Go live now under Lena's identity, or wait until Feiwise has its own business entity? Claude recommends waiting: SerpApi already gives real fares and the Duffel integration works in test mode. | Live mode ties the account to a person, which conflicts with the no-personal-accounts rule (D10). | Answered: no Duffel for now, maybe later (D12) |

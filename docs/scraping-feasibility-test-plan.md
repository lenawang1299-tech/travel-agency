# Scraping Feasibility Test Plan

Status: Draft for owner review · Created 2026-12-01 · Owner: Lena
Related: Flywise Product and Implementation Plan v1.0, Sections 7, 8, 10 (Phase 0 and Phase 1)

## 1. Why this test exists

Flywise only works if it can get real, correct flight and rail prices from more than one source. Before we build the portal, agents, or monitoring, we test that one question on as many sites as practical:

> For each candidate site, can we retrieve correct prices for a realistic trip, repeatedly, without a person stepping in, through a method we are comfortable using?

The answer per site is one of **Green** (works reliably), **Amber** (works with caveats), or **Red** (blocked, unusable, or off-limits). The overall answer is a **GO**, **GO-narrow**, or **NO-GO** decision (Section 10).

This plan is honest about the risk: most large travel sites (Google Flights, Skyscanner, Kayak, Expedia, major airlines, Ryanair) invest heavily in bot detection and many forbid automated access in their terms. We expect a large share of Red results. The test is designed so that a Red result is still useful data, and so that we find out cheaply, before the expensive build.

### What scraping must achieve (Lena's goals, 2026-11-30)

Each source is scored against these seven goals, and the final report shows which goals have at least one Green source.

| Goal | Description |
|---|---|
| S1 | Compare booking prices: check supported airlines and ticket websites for the same itinerary |
| S2 | Explore cheaper combinations: prices across alternative departure airports, arrival cities, dates, and connections |
| S3 | Find airline promotions: sale routes, travel dates, booking deadlines, discount codes, and conditions |
| S4 | Identify unusually low fares: compare new prices with previous observations and the target price |
| S5 | Monitor a user's trip: repeat selected searches on a schedule after the user enables tracking |
| S6 | Collect the details behind the price: baggage, taxes, mandatory fees, connection times, ticket conditions, where available |
| S7 | Verify deals before alerting: revisit shortlisted offers to check the fare is still available |

No single tool is expected to cover all seven. The working hypothesis is APIs (Duffel, SerpApi) for S1, S2, S5, S7; page crawlers (Firecrawl, Crawl4AI) for S3; Duffel plus targeted Playwright for S6; and our own price history for S4.

## 2. Ground rules

1. **No spending without Lena's approval.** Stages 0 to 2 are designed to cost $0. Any paid API credit, proxy service, or LLM browsing budget is requested first with an exact cap (Section 11).
2. **Low volume, polite traffic.** At most one request every 10 seconds per site, at most 30 searches per site per day, no parallel sessions against the same site. We stop testing a site the moment it shows a challenge twice in a row.
3. **No defeating access controls.** We do not use CAPTCHA-solving services, stolen or shared accounts, or log in to anyone's account to scrape. A CAPTCHA, "access denied", or forced login is recorded as `blocked`, which is a valid result. Rotating residential proxies and stealth fingerprinting are a separate, opt-in experiment that needs Lena's approval and a legal note (Section 6, M4).
4. **Never book or pay.** Tests stop before passenger details and payment.
5. **Terms and robots.txt are read before the first request** to a site (Stage 0). Sites whose terms explicitly prohibit automated access are still tested at Stage 1 only if Lena accepts that risk for a class prototype; they are never counted toward the GO decision without that sign-off.
6. **Scraped content is untrusted data**, never instructions to our agents (Plan Section 7).
7. **This is not legal advice.** Before any commercial launch, ToS and data-use questions should go to a lawyer.

## 3. What changed since the proposal was written

The proposal names Amadeus Flight Offers Search as the first data source. **Amadeus closed its Self-Service API portal**: new registrations were paused and existing self-service keys were disabled on 17 July 2026. Only the contract-based Amadeus Enterprise APIs remain. Kiwi.com's Tequila API has been invitation-only since May 2024. So the "official API" fallback is narrower than the proposal assumed, and the test must establish a replacement. Candidates are listed in Section 4, group A.

Sources: [PhocusWire on the Amadeus shutdown](https://www.phocuswire.com/amadeus-shut-down-self-service-apis-portal-developers), [Duffel pricing](https://duffel.com/pricing), [Kiwi Tequila status summary](https://ignav.com/docs/kiwi-tequila-alternative). Re-verify each at Stage 0; these change often.

## 4. Candidate sources (about 45)

Difficulty is our **hypothesis before testing**, not a finding. The test replaces it with evidence.

### A. Official or authorized APIs (the fallback, and likely our most reliable path)

| ID | Source | Access | What to verify | Prior difficulty |
|---|---|---|---|---|
| A1 | Duffel | Self-serve sign-up, test mode | Live (not test) offer coverage for LAX–MAD, multi-city, baggage, cost after sandbox. Pricing: no per-search fee within a 1500:1 search-to-book ratio, then $0.005 per excess search; $3 per order. A research-only product with zero bookings likely pays the excess-search fee on every live search; confirm with Duffel. | Low |
| A2 | SerpApi Google Flights API | Paid, free tier | Structured Google Flights results; check field completeness, baggage, multi-city, cost per search, terms on reuse | Low |
| A3 | Amadeus Enterprise | Contract only | Confirm whether any route exists for a class project. Expected: no | High |
| A4 | Kiwi Tequila | Invitation only | Apply or confirm closed | High |
| A5 | ~~Travelpayouts / Aviasales Data API~~ **Ruled out by Lena, 2026-11-30** | Affiliate sign-up | Cached prices, not live quotes. Useful for leads and promotion detection, not verified totals | Low |
| A6 | Skyscanner Partners API | Approval required | Apply; record response | Medium |
| A7 | Ignav and other newer flight APIs | Self-serve | Real inventory or resold scraping? Coverage, price, terms | Unknown |
| A8 | ~~Third-party scraper marketplaces (for example Apify flight actors)~~ **Ruled out by Lena, 2026-11-30** | Paid | Who carries the ToS risk, reliability, cost | Medium |

### B. Metasearch

| ID | Source | Prior difficulty |
|---|---|---|
| B1 | Google Flights | High (heavy JS, ToS forbids automation; A2 is the realistic path) |
| B2 | Skyscanner | High |
| B3 | Kayak | High |
| B4 | Momondo | High (same group as Kayak) |
| B5 | Kiwi.com (website) | Medium |
| B6 | Trip.com flights | Medium |

### C. Online travel agencies

| ID | Source | Prior difficulty |
|---|---|---|
| C1 | Expedia | High |
| C2 | Booking.com flights | High |
| C3 | Priceline | High |
| C4 | eDreams / Opodo | Medium |
| C5 | CheapOair | Medium |

### D. Full-service and long-haul airlines (LAX to Spain, Paris, UK)

| ID | Source | Prior difficulty |
|---|---|---|
| D1 | Iberia | Medium |
| D2 | American Airlines | High |
| D3 | United | High |
| D4 | Delta | High |
| D5 | British Airways | High |
| D6 | Air France | High |
| D7 | Lufthansa | High |
| D8 | Air Europa | Medium |
| D9 | LEVEL | Medium |
| D10 | Norse Atlantic | Medium |
| D11 | French bee | Medium |
| D12 | Aer Lingus | Medium |

### E. Budget and positioning carriers

| ID | Source | Prior difficulty |
|---|---|---|
| E1 | Ryanair | High (actively litigates against scrapers; treat as Stage 0 legal review first) |
| E2 | easyJet | High |
| E3 | Vueling | Medium |
| E4 | Wizz Air | Medium |
| E5 | Volotea | Medium |
| E6 | Transavia | Medium |
| E7 | Southwest (LAX–SFO positioning) | High |
| E8 | Alaska Airlines (LAX–SFO positioning) | Medium |

### F. Rail between destination cities

| ID | Source | Prior difficulty |
|---|---|---|
| F1 | Eurostar (London–Paris) | Medium |
| F2 | Renfe (Madrid–Barcelona) | Medium |
| F3 | SNCF Connect (Paris–Barcelona) | High |
| F4 | Trainline (aggregator) | High |
| F5 | iryo / Ouigo España | Medium |

### G. Promotion and sale pages (leads, not quotes)

| ID | Source | Prior difficulty |
|---|---|---|
| G1 | Iberia offers page | Low |
| G2 | British Airways offers page | Medium |
| G3 | Norse Atlantic deals | Low |
| G4 | Ryanair / easyJet / Vueling sale pages | Medium |
| G5 | Air France / KLM promotions | Medium |
| G6 | Public deal sites (Secret Flying and similar) | Low |

Promotion pages are mostly static or lightly scripted, so they are the most likely to be Green. They feed Phase 3, not the Phase 1 quote gate.

## 5. Standard test queries

Every site gets the same queries, so results are comparable. Dates are in the future at the time of writing and must be rolled forward if testing starts later. Always 1 adult, economy, USD display where the site allows.

| ID | Type | Query | Purpose |
|---|---|---|---|
| Q1 | One-way | LAX → MAD, 2027-02-10 | Baseline |
| Q2 | Return | LAX → MAD 2027-02-10, MAD → LAX 2027-02-24 | Most common structure |
| Q3 | Return + bag | Q2 with one 23 kg checked bag | Baggage coverage, a critical field |
| Q4 | Alternative airport | SFO → BCN, 2027-02-11 | Positioning and entry-city variation |
| Q5 | Multi-city | LAX → MAD 02-10, MAD → CDG 02-15, LHR → LAX 02-22 | Complete multi-city booking (Plan 4.2) |
| Q6 | Short intra-Europe | MAD → LHR, 2027-02-17 | Budget carrier leg |
| Q7 | Rail | London St Pancras → Paris Nord, 2027-02-18 | Rail leg (F sources only) |
| Q8 | Expected no result | A route or date the site cannot serve (for example LAX → MAD on a date beyond the booking horizon) | Proves `no_offers` is distinguished from `blocked` |
| Q9 | Near-term | LAX → MAD departing about 3 weeks out | Reference persona timing |

A site only runs the queries it can represent; the rest are recorded as `unsupported`.

## 6. Access method ladder

Each site is tried from the cheapest, most deterministic method upward. We stop at the first method that works reliably and record the highest method that was needed. Lower is better: cheaper, faster, and less fragile.

| Level | Method | Notes |
|---|---|---|
| M0 | Official or authorized API | Preferred whenever available |
| M1 | Plain HTTP fetch of the results page (Python `httpx`, realistic headers) | Works only for server-rendered pages |
| M2 | Hidden JSON endpoint the site's own frontend calls, discovered in browser DevTools | Fast and cheap, but may need session tokens; check ToS carefully |
| M3 | Headless Playwright, one browser context, real page interaction | Proposal's default browser worker |
| M3h | Headed Playwright or the same script run from a residential connection (Lena's computer) | Separates "blocked because datacenter IP" from "blocked everywhere" |
| M4 | Stealth plugins or rotating residential proxies | **Proxy networks are ruled out (Lena, 2026-11-30).** Stealth mode is not used unless Lena opts in; results reported separately and never counted toward GO without explicit sign-off |
| M5 | AI browser agent (for example Browser Use with Claude) | For exploring layouts and repairing adapters, not routine monitoring. Track token cost per search |

### Open-source tools to compare

Alongside hand-written `httpx` and Playwright scripts, the test tries these open-source tools (requested by Lena) and records which one reached each site and at what effort:

| Tool | Level | Role |
|---|---|---|
| Crawl4AI | M1–M3 | Browser-based crawler that outputs LLM-friendly text. Promotion pages (group G), simple results pages |
| Firecrawl (self-hosted; hosted version is paid) | M1–M3 | Page-to-structured-data. Promotion pages, simple results pages |
| Scrapling | M1–M3; its stealth fetcher is M4 | Adaptive selectors that survive layout changes. Stealth mode is opt-in only, like all M4 |
| Browser Use | M5 | AI agent for interactive search forms |

Verify each tool's current licence and capabilities at Stage 0. None of them is expected to defeat heavy bot protection on its own.

Every site is attempted from **two network origins**: a cloud container (datacenter IP, like production hosting) and Lena's own computer (residential IP). The difference is one of the most important findings, because production will run from a datacenter.

## 7. Test stages

### Stage 0: Desk review (no requests to search pages). About 1 day, $0.

For each source, record in the tracker:
- robots.txt rules for search and results paths.
- ToS clauses on automated access, scraping, or commercial reuse (quote the clause and link).
- Whether an official API, affiliate program, or data feed exists.
- Login or account requirement to see prices.
- Bot-protection vendor if visible from public page headers or scripts (Cloudflare, Akamai, HUMAN/PerimeterX, DataDome, Imperva, Kasada).
- Legal flag: **OK**, **Grey** (ToS silent or ambiguous), or **Prohibited** (explicit ban).

Output: a shortlist ordered by legal flag and likely difficulty. Lena reviews the Prohibited list and decides which, if any, to test anyway.

### Stage 1: Reachability probe. About 1 day, $0.

For every source still in scope, from both network origins:
- Load the home page and one search results page for Q2 with M1, then M3.
- Record HTTP status, final URL, whether prices are visible, challenge type, and time to first price.
- One attempt per method per origin. No retries beyond that.

Output: each source marked Reachable, Challenged, or Blocked, per origin.

### Stage 2: Single-query extraction. About 3 to 4 days, $0 to $15.

For the top ~15 reachable sources (aim for spread across groups A to F):
- Run Q1 to Q9 once each with the lowest working method.
- Write a minimal extractor that outputs the Plan Section 8 contract: airports, flight numbers, departure and arrival with time zones, booking groups, passengers, currency, total price, mandatory fees, baggage coverage, retrieval timestamp, evidence (screenshot or raw JSON saved to disk).
- **Ground-truth check:** Lena or a tester opens the same search in a normal browser within 15 minutes and compares the critical fields.
- Record the method level reached and the effort to build the extractor (hours).

Output: per-source scorecard; Green, Amber, or Red candidate.

### Stage 3: Phase 1 gate run (20 labeled tasks). About 3 days, $0 to $25.

For the 3 to 5 best sources, including at least one API (A1 or A2):
- Run the 20-task set from Plan Section 10 Phase 1: one-way, return, bag, alternative dates (±3 days on Q2), alternative airports (Q4), no-result (Q8), multi-city where supported, near-term (Q9).
- Spread the 20 tasks across at least two days and different times of day.
- Manually check every reported success against the live site.
- Recheck about 10 offers at the next detail or repricing step, stopping before passenger details. Record price changes rather than hiding them.

Output: pass or fail against the Phase 1 gate for each source.

### Stage 4: Repeatability soak. 72 hours, $0 to $10.

For sources that passed Stage 3:
- Scheduled run every 4 hours for 72 hours (18 runs), Q2 and Q3 only, non-overlapping jobs.
- Record success rate, latency, retries, challenges, and actual cost per search.
- Watch for degradation: sites often allow the first few requests and then start challenging.

Output: the 72-hour evidence the Phase 1 gate requires.

## 8. What is recorded for every attempt

One row per attempt in `tracking/scraping-test-results.csv`:

`timestamp_utc, source_id, query_id, origin_network (cloud|residential), method (M0–M5), outcome, http_status, challenge_type, latency_s, offers_count, cheapest_total, currency, baggage_status, critical_fields_checked (y/n), critical_field_errors, cost_usd, evidence_path, notes`

`outcome` uses the Plan Section 8 statuses exactly: `success`, `no_offers`, `unsupported`, `blocked`, `timeout`, `rate_limited`, `error`.

`challenge_type`: `none`, `captcha`, `js_challenge`, `access_denied`, `login_wall`, `empty_results_suspected`, `other`. The last one matters: some sites quietly return empty or fake-looking results to bots, which must not be read as "no flights".

## 9. Per-source scoring

| Rating | Meaning |
|---|---|
| **Green** | Legal flag OK or Grey-accepted; ≥ 18/20 Stage 3 tasks succeed without manual intervention; zero critical-field errors; `blocked` distinguishable from `no_offers`; works from a datacenter origin; method M0 to M3 |
| **Amber** | Works, but only from a residential origin, or only with M4/M5, or 15 to 17 of 20, or high cost per search, or degrades in the 72-hour soak |
| **Red** | Blocked at M3 from both origins, critical-field errors that cannot be fixed, legal flag Prohibited and not accepted, or requires login/account |

Critical fields (zero tolerance): dates, airports, price, currency, passengers, baggage coverage status.

Also reported per source: which of goals S1 to S7 it supports, highest method needed, cost per successful search, median latency, extractor build effort, supported query types (one-way, return, multi-city, baggage, rail).

## 10. Go / no-go decision

**GO (start building the full product)** when all of these hold:
1. At least **two independent Green sources** for long-haul flights (LAX/SFO to Spain, France, or UK). "Independent" means different underlying data; two sites powered by the same backend count once.
2. At least one of the two is reachable from a **datacenter origin** with M0 to M3, so production hosting is viable.
3. At least one Green or Amber source covers **checked-bag pricing** (Q3), and at least one covers **multi-city** (Q5) or we accept multi-city as a later feature.
4. The 72-hour soak meets the Phase 1 gate for those two sources.
5. Projected cost per search, multiplied by the Plan Section 12 formula for a small pilot (for example 20 tracked trips, 6 checks a day), stays under a budget Lena accepts.

**Combination rule (Lena, 2026-11-30).** The outcome is a recommended combination of tools, not limited to two, that together covers goals S1 to S7 with the lowest risk and best performance. The report lists, for each goal, the tool that serves it, and names any goal left uncovered. Conditions 1 to 5 above still decide whether live prices are reliable enough to build on.

**GO-narrow (build a smaller prototype)** when only one Green source exists, or the second source is Amber. We build on the one source, cannot claim cross-provider comparison (Plan Phase 1), and keep looking for a second source in parallel.

**NO-GO (rethink before building)** when no source is Green. Options then: pay for a commercial data API, narrow scope to promotion monitoring and leads (groups G and A5), or change the product's promise.

**Coverage bonus (Lena's "the more the better").** Beyond the gate, the final report gives a coverage score: the count of Green and Amber sources per group (A to G). This sets the realistic source list for the product, and anything Amber becomes backlog rather than a launch promise.

**Honest expectation going in:** the most likely result is GO or GO-narrow driven by APIs (Duffel, SerpApi) plus a handful of smaller airline, rail, and promotion sites, with most big metasearch and OTA sites Red from a datacenter. That would still support the product, because Flywise's value is in combining, costing, and monitoring, not in matching every site's coverage.

## 11. Budget and timeline

| Stage | Duration | Spend cap | Needs approval |
|---|---|---|---|
| 0 Desk review | 1 day | $0 | No |
| 1 Reachability | 1 day | $0 | Yes, before the first request to a Prohibited site |
| 2 Single-query extraction | 3–4 days | $15 (LLM tokens for M5, API test credit) | Yes |
| 3 Gate run | 3 days | $25 (SerpApi or similar paid searches if free tier is exhausted, LLM tokens) | Yes |
| 4 72-hour soak | 3 days elapsed | $10 | Yes |
| **Total** | **about 2 weeks** | **$50 ceiling** (matches Plan Phase 0) | |

Proxy networks are ruled out and are not in this budget.

Time is the larger cost: expect 1 to 4 hours of extractor work per site that gets past Stage 1, and repairs when sites change layout.

## 12. Deliverables

1. `tracking/scraping-test-tracker.csv`: one row per source with Stage 0 to 4 status, legal flag, method level, rating.
2. `tracking/scraping-test-results.csv`: one row per attempt (Section 8).
3. `evidence/`: screenshots and raw responses, kept out of git if large or if terms forbid redistribution.
4. `docs/source-capability-matrix.md`: the Plan Section 8 capability matrix, filled from evidence.
5. `docs/scraping-feasibility-report.md`: findings, scorecards, the GO / GO-narrow / NO-GO decision, and the recommended source list for Phase 1.
6. Minimal test harness code in `feasibility/`, written to be reused as the first Phase 1 adapters.

## 13. Decisions needed from Lena before testing starts

1. Approve the $50 ceiling and the per-stage caps, or set different ones.
2. Allow Stage 1 to touch sites whose terms prohibit automated access (low-volume, class prototype), or exclude them.
3. Allow the residential-origin runs from your own computer.
4. Whether to open Duffel and SerpApi accounts now (both have no upfront fee to sign up; SerpApi paid searches would come out of the cap).
5. Whether M4 (stealth or residential proxies) is in scope at all.

# Stage 2: APIs and promotion pages (2026-12-01)

Run from Lena's unrestricted cloud environment (`ORIGIN_NETWORK=cloud`). No logins, no proxies, no stealth, harness rate limits on. Ryanair not contacted. Raw rows: `tracking/scraping-test-results.csv`; summary rows: `tracking/scraping-test-tracker.csv`. Raw responses stay in `evidence/` (not committed).

## Tools used in this run

| Tool | How it was used | Cost |
|---|---|---|
| Duffel API (`DUFFEL_API_TOKEN`) | `POST /air/offer_requests`, the 9 standard searches | $0: the key is a **test** token (`duffel_test_…`) |
| SerpApi Google Flights (`SERPAPI_API_KEY`) | `engine=google_flights`, the 9 standard searches | Free plan, 7 of 250 monthly searches used |
| Firecrawl (`FIRECRAWL_API_KEY`) | `/v1/map` to find the moved Iberia and Vueling offer pages, then `/v1/scrape` (markdown) on 6 promotion pages | 8 of 1,000 free credits |
| Crawl4AI 0.9.6 | Headless Chromium on the same 6 promotion pages | $0 |
| Plain web request (M1) | Same pages, as a baseline | $0 |
| Harness | `python -m feasibility.run_queries --source duffel / serpapi / promo` | |

Total spend: $0.

## Flight searches

Q7 (Eurostar rail) is not supported by either API, as expected.

| Query | Duffel (test mode) | SerpApi Google Flights (real fares) |
|---|---|---|
| Q1 LAX→MAD one way 10 Feb | 28 offers, from $353 | 9 options, from $354 (American, BA, Iberia, Aer Lingus) |
| Q2 LAX⇄MAD return | 147 offers, from $680 | 8 options, from $562 round trip |
| Q3 same, 1 checked bag | 147 offers (bag filter not applied) | Same as Q2 (bag filter not applied) |
| Q4 SFO→BCN one way | 58 offers, from $354 | 9 options, from $648 |
| Q5 LAX→MAD, MAD→CDG, LHR→LAX | 56 offers, from $682 | 8 options, from $897 |
| Q6 MAD→LHR one way | 54 offers, from $72 | 16 options, from $47 (Iberia, BA) |
| Q8 beyond booking horizon (Jun 2028) | 3 offers (sandbox ignores the horizon) | No results, correctly |
| Q9 near-term (22 Dec) | 18 offers, from $346 | 12 options, from $965 |

**Duffel:** the request and response shapes work and the adapter parses offers, segments and checked-bag allowances. But the token is a test token, so every result is sandbox data (`live_mode: false`, carriers like "Duffel Airways" and canned Lufthansa/Finnair offers). These results prove the integration only and never count toward the GO gate. Real coverage and prices need a `duffel_live_…` token. Duffel's API has no endpoint listing which airlines an account can sell (`/air/airlines` is the full reference list), so coverage has to be read from live results or the dashboard.

**SerpApi:** real Google Flights fares, consistent with Stage 1 (Kayak showed $323 to $392 for Q1; SerpApi $354). Each search returns only Google's 8 to 16 top options, mostly major carriers; LEVEL and Norse did not appear. Return trips give the outbound list with a round-trip price; return-leg details need a second call. Baggage detail is thin.

## Promotion pages

Fixed links: Iberia `https://www.iberia.com/us/all-offers`, Vueling `https://www.vueling.com/en/find-your-flight` (found with Firecrawl's site map).

| Page | Firecrawl | Crawl4AI | Plain request |
|---|---|---|---|
| G1 Iberia offers | Loads, no fares in text | Loads, no fares in text | Blocked (access denied) |
| G2 BA offers | **Fares** (e.g. IAD→LHR $704) | Blocked: "high demand" waiting room | Loads, no fares |
| G3 Norse deals | Loads; page says all Norse flights are cancelled from 27 Nov 2026 | Empty | Blocked (JS challenge) |
| G4 Vueling | Generic tips page, no offers | Empty | Not run (harness 24-hour stop after two empty pages) |
| G5 Air France deals | **Fares** (e.g. JFK⇄PAR from $548) | Cards found, prices blank | Timed out |
| G6 Secret Flying | Deal index only | **Fares** (e.g. NYC⇄SJU $146) | **Fares** |

Firecrawl got fares on 2 of 6 pages, Crawl4AI on 1, a plain request on 1. Neither tool alone covers all pages. Iberia and Air France load prices by script after the page appears, so a wait or scroll step should help Crawl4AI. The BA waiting-room page was first logged as a success; the detector now treats it as a block (`feasibility/detect.py`, new test).

## What this means (Claude's reading, not yet decided)

1. **SerpApi is the working API today**: real fares, cheap, but a short list per search and little baggage detail.
2. **Duffel is untested on real data** until Lena adds a live token. A live run of the 8 flight searches would cost $0.04.
3. **Promotions need both Firecrawl and Crawl4AI** (or Crawl4AI with a wait step). Iberia's offers page needs a fix before it yields fares. Vueling still needs a real offers URL.
4. **Norse Atlantic**: its own site says all flights are cancelled from 27 Nov 2026. If confirmed, drop Norse (D10, G3) from the source list.

## Not yet run

- Duffel live searches (needs a live token; about $0.005 per search).
- Crawl4AI with a wait step; Vueling offers URL; Stage 2 site extractors; Stage 3 repeat runs.

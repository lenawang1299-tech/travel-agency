# Stage 0 and Stage 1 results (2026-12-01)

Run from a cloud server (`ORIGIN_NETWORK=cloud`), no proxies, no logins, fresh empty browser each time, harness rate limits on. Raw rows: `tracking/stage0-robots.csv` and `tracking/scraping-test-results.csv`. Screenshots and HTML are kept locally in `evidence/` (not committed).

- **M1** = plain web request. **M3** = headless Chromium browser.
- Stage 1 probed each site's start page. Stage 1b loaded one real search results page (Q1: LAX to MAD, one way, 10 Feb 2027) on the 11 sites with a public search link.
- Ryanair was not contacted (held for legal review).

## Stage 1b: real search pages (the most useful signal)

| Site | Result | Notes |
|---|---|---|
| Kayak (B3) | Prices shown | 95 prices; screenshot confirms real fares ($323 to $392, Iberia nonstop $331) |
| Momondo (B4) | Prices shown | 92 prices (same company as Kayak) |
| Trip.com (B6) | Prices shown | 53 prices |
| Priceline (C3) | Prices shown | 46 prices |
| Kiwi.com (B5) | Prices shown | 13 prices |
| Google Flights (B1) | Prices shown | 10 prices |
| Skyscanner (B2) | Blocked | PerimeterX CAPTCHA |
| Expedia (C1) | Blocked | Rate-limited (429) and CAPTCHA, even on the home page |
| Booking.com flights (C2) | Inconclusive | Page ignored the link and showed an empty form; link format needs fixing, not a block |
| United (D3) | Inconclusive | "united.com was unable to complete your request"; may be a quiet block or a bad link |
| American Airlines (D2) | Not tried | Harness stopped it after two blocks on the home page |

## Stage 1: start pages, by method

| Result | Sites |
|---|---|
| Reachable by both M1 and M3 | Google Flights, Kayak, Momondo, Kiwi.com, Trip.com, Priceline, Booking.com, Delta, British Airways, French bee, Aer Lingus, Wizz Air, Southwest, Alaska, Eurostar, Renfe, Trainline, BA offers, Secret Flying |
| Browser only (M1 blocked or timed out) | eDreams, CheapOair, Iberia, United, Air France, Lufthansa, Air Europa, LEVEL, Norse Atlantic, Vueling, Volotea, Air France deals |
| Blocked by both | Skyscanner (browser CAPTCHA), Expedia, American Airlines, easyJet, Transavia, iryo, Norse deals page |
| Other | SNCF Connect: robots.txt behind DataDome CAPTCHA, browser got CAPTCHA. Iberia offers page: browser timed out. Vueling offers page: 404, the URL has moved |

## What this means (Claude's reading, not yet decided)

1. **Prices for the LAX to Spain/Europe searches are reachable today from a cloud server** through six aggregators, without logins or stealth. Kayak/Momondo, Trip.com and Priceline show the most fares on one page.
2. **A plain web request is not enough for most airlines**; a headless browser reaches most airline home pages. Real airline search pages (Stage 2) are still untested.
3. **Skyscanner, Expedia, American, easyJet and Transavia** block a cloud server even at one request. Under the no-proxy, no-stealth rules these come from APIs (Duffel, SerpApi) or are dropped.
4. **Promotions:** BA offers and Secret Flying load cleanly; Norse deals is blocked; Iberia and Vueling offer URLs need re-checking.
5. One visit per site is a reachability check, not proof of reliability. Stage 3 (repeat runs over 72 hours) decides that.

## Not yet run

- Duffel, SerpApi and Firecrawl: no keys were visible to this run.
- Crawl4AI on promotion pages, Stage 2 extractors, Stage 3 repeat runs.

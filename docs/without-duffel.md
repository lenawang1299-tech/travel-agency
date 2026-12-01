# Can Feiwise work without Duffel? (2026-12-01)

Lena asked whether every goal can be met without Duffel, since Duffel's live mode needs identity checks (open question P8). Short answer: **yes for six of the seven goals, and mostly for the seventh (fees and ticket conditions)**. Claude's reading, not yet decided.

New evidence from this check: one extra SerpApi call with Google's booking token for Q1 (LAX→MAD) returned **the same flight's price from 8 sellers**, with bag fees for each. Aer Lingus sold it for $354 (1st checked bag $55), Iberia for $474 (1st bag free), and online agencies from $478 to $513 (FlightHub, Gotogate, OneTravel and others). Raw response kept in `evidence/` (not committed). SerpApi free searches used so far: 8 of 250.

## Goal by goal

| Goal | Without Duffel | Source | Status |
|---|---|---|---|
| S1 Compare booking prices | Google's booking options list airline and agency prices for one itinerary; Kayak, Momondo, Trip.com, Priceline and Kiwi pages also loaded real fares in Stage 1b | SerpApi booking options + scraped aggregators | Covered (one SerpApi call per itinerary compared) |
| S2 Cheaper combinations | Google Flights accepts several departure and arrival airports in one search; dates and connections are separate searches | SerpApi | Covered (costs more searches) |
| S3 Promotions | Firecrawl got fares from BA and Air France; Crawl4AI from Secret Flying | Firecrawl + Crawl4AI | Covered on 3 of 6 pages; Iberia and Vueling need work. Never depended on Duffel |
| S4 Unusually low fares | Every SerpApi search returns Google's price level, typical price range and price history, plus our own saved history | SerpApi price insights + own history | Covered |
| S5 Monitor a trip | Re-run the user's SerpApi search on a schedule; scraped sites as a second check | SerpApi (+ scrapers) | Covered; volume needs a paid SerpApi plan past 250 searches a month |
| S6 Details behind the price | Booking options give carry-on and checked-bag fees per seller. When the airline sells directly they also list each fare type with its rules: for SFO→BCN, Turkish Airlines showed Ecofly $648 (changes for a fee, no refunds) up to Primefly $828 (free changes, full refunds). Taxes are not split out | SerpApi booking options; airline pages for the rest | **Mostly covered** (update, round 1). Missing: tax breakdown, and fare rules when only agencies sell the flight |
| S7 Verify before alerting | Re-run the search and the booking-options call just before alerting; confirms the price is still listed, not that a seat is held | SerpApi | Covered for "still listed"; true seat availability needs the airline's site |

## Go / no-go conditions without Duffel

1. **Two independent sources for long-haul fares:** SerpApi (Google Flights data) plus a scraped aggregator (Kayak/Momondo, or Trip.com, or Priceline). Both reached from a cloud server. Repeat runs (Stage 3) still to do.
2. **Reachable from a cloud server:** SerpApi is an API; Kayak, Trip.com and Priceline loaded from the cloud.
3. **Checked bags (Q3):** covered through booking-options bag fees. **Multi-city (Q5):** SerpApi returned results.
4. and 5. Repeat runs and cost: not yet tested.

## Trade-offs of dropping Duffel

- **One fewer independent price feed.** The second source becomes scraped sites, which are less reliable and carry more terms-of-service risk than an API.
- **Weaker fee and fare-rule details** (S6).
- **SerpApi cost at scale:** a public product would need a paid plan. Check current prices before deciding.
- **No identity checks needed** for SerpApi beyond the separate-email account Lena already has.

## Suggested next steps

1. Add booking options to the SerpApi adapter so S1 and S6 are measured on all searches.
2. Run Stage 3 repeats on SerpApi and the best scraped aggregator (Kayak or Trip.com).
3. Keep Duffel's test integration in the code, so it can be switched on later if Feiwise gets its own business identity.

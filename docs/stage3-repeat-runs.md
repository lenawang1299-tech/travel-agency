# Stage 3: repeat runs (started 2026-12-01)

Tools: SerpApi (Google Flights data, with seller-by-seller booking options for one-way searches), Firecrawl and Crawl4AI (promotion pages). No Duffel (decision D12).

**Schedule:** one round every 8 hours for 3 days, 9 rounds in all (`bash feasibility/run_round.sh`). Each round is about 12 SerpApi searches and 6 Firecrawl credits, so the whole stage uses about 110 of the 250 free SerpApi searches and about 55 of 1,000 Firecrawl credits. $0.

**What is checked:** every search returns results each round (no blocks or errors); prices move in a believable way between rounds; the same sellers and bag fees keep appearing; promotion pages keep yielding fares. Rows go to `tracking/scraping-test-results.csv`; 24-hour site stops persist in `tracking/ratelimit-state.json`.

## Rounds

| Round | Time (UTC) | SerpApi | Booking options | Promotions |
|---|---|---|---|---|
| 1 | 2026-12-01 06:38 | 7 of 7 flight searches returned results; Q8 correctly empty | Q1 11 sellers, Q4 4 Turkish fare types with change/refund rules, Q6 19 sellers, Q9 3 sellers | Fares from Iberia (both tools), Air France (both), BA (Firecrawl), Secret Flying (Crawl4AI + plain). Norse and Vueling waiting out a 24-hour stop |
| 2 | 2026-12-01 14:41 | 7 of 7 returned results, cheapest prices unchanged (Q1 $354, Q6 $47); Q8 correctly empty | Q1 12 sellers, Q4 4 Turkish fare types, Q6 5 sellers, Q9 2 sellers | Fares: Iberia (both tools), BA (Firecrawl), Air France (Crawl4AI only this round; Firecrawl text had no prices), Secret Flying (Crawl4AI + plain). BA blocks Crawl4AI with a waiting room. Norse and Vueling still in 24-hour stop. SerpApi searches left: 214 |
| 3 | 2026-12-01 22:45 | 7 of 7 returned results; Q1 $354, Q6 $47 unchanged; Q5 dropped to $710 (from $897) | Q1 12 sellers, Q4 8 sellers (agencies joined, from $640), Q6 5, Q9 2 | Same as round 2: Iberia (both), BA (Firecrawl), Air France (Crawl4AI), Secret Flying (Crawl4AI). Norse and Vueling stop ends before round 4. SerpApi left: 203 |
| 4 | 2026-12-02 06:51 | 7 of 7 returned results; Q1 $354, Q6 $47 unchanged; Q5 $772 | Q1 10 sellers, Q4 10, Q6 5, Q9 3 | **Vueling now works** (new cheap-flights link): fares from 13 EUR in both tools. Iberia (both), BA (Firecrawl), Air France (Crawl4AI), Secret Flying (Crawl4AI). BA gave Crawl4AI a 502 page (logged as blocked; detector fixed). Norse page still says all flights cancelled. SerpApi left: 192 |
| 5 | 2026-12-02 14:57 | 7 of 7 returned results; Q1 $354, Q6 $47, Q5 $772 unchanged | Q1 9 sellers, Q4 2, Q6 5, Q9 2 | Iberia, Vueling (both tools), BA (Firecrawl), Air France and Secret Flying (Crawl4AI). Norse paused again after 2 more empty pages. SerpApi left: 154 (38 used since round 4; the key is shared with the price service, which also uses it) |
| 6 | 2026-12-02 23:03 | 7 of 7 returned results; Q2 $562, Q6 $47, Q5 $772 unchanged | Q1 18 sellers (one at $334, under the $354 list price), Q4 1, Q6 5, Q9 2 | Same pattern as round 5: Iberia and Vueling (both tools), BA (Firecrawl), Air France and Secret Flying (Crawl4AI). Norse paused. SerpApi left: 128 |
| 7 | 2026-12-03 07:10 | 7 of 7 returned results; Q1 $354, Q6 $47, Q5 $771 | Q1 12 sellers, Q4 3, Q6 7, Q9 4 | Iberia, Vueling and BA in both tools this round (BA let Crawl4AI through), Air France and Secret Flying (Crawl4AI). Norse page unchanged (cancellation notice). SerpApi left: 117 |
| 8 | 2026-12-03 15:16 | 7 of 7 returned results; Q1 $354, Q2 $562, Q6 $47, Q5 $771, Q9 $965 | Q1 12 sellers, Q4 1, Q6 5, Q9 2 | Iberia and Vueling (both), BA (Firecrawl), Air France and Secret Flying (Crawl4AI). Norse paused. SerpApi left: 96 |
| 9 | 2026-12-03 23:23 | 7 of 7 returned results; Q1 $354, Q2 $562, Q6 $47, Q5 $771, Q9 $965 | Q1 12 sellers, Q4 1, Q6 5, Q9 2 | Iberia and Vueling (both), BA (Firecrawl), Air France and Secret Flying (Crawl4AI). Norse paused. SerpApi left: 85 |

## Result (2026-12-03): PASS for the SerpApi + Firecrawl + Crawl4AI combination; formally GO-narrow

Claude's reading against the test plan (Section 10). Not yet confirmed by Lena.

**Reliability over 72 hours (9 rounds):**

| Source | Attempts | Worked | Notes |
|---|---|---|---|
| SerpApi flight searches | 63 | 63 (100%) | Median 2.6 s, slowest 17 s. Cheapest prices steady (Q1 $354 every round, Q2 $562, Q6 $47); Q5 moved $897 → $710 → $771, which looks like a real fare change |
| SerpApi beyond-horizon search (Q8) | 9 | 9 correctly "no results" | Never confused with a block |
| SerpApi seller lists | 36 | 36 (100%) | 1 to 18 sellers per flight, with bag fees; airline fare types with change and refund rules where the airline sells directly |
| Iberia route fares | 9 | 9 with both tools | LAX→MAD from $561 to $562, matching SerpApi's $562 round trip |
| Vueling fares | 6 (after link fix) | 6 with both tools | From 13 EUR |
| Air France promo fares | 9 | 9 with Crawl4AI; Firecrawl's text had no prices after round 1 | |
| BA offers | 9 | 9 with Firecrawl; Crawl4AI usually blocked or empty | |
| Secret Flying | 9 | 9 with Crawl4AI and a plain request | |
| Norse Atlantic | 2 | 0 | Site says all flights cancelled from 27 Nov 2026; drop it |

**Go / no-go conditions:**

1. *Two independent Green sources for long-haul fares:* **partly met.** SerpApi is Green. Its seller lists compare airline and agency prices, but they all come through Google. Iberia's own route-fare page agrees with SerpApi on LAX→MAD, but it gives "from" prices, not full itinerary quotes. The scraped aggregators (Kayak, Trip.com, Priceline) loaded in Stage 1 but were not repeat-tested here.
2. *Reachable from a cloud server:* **met.**
3. *Checked bags and multi-city:* **met.** Seller lists give bag fees; multi-city (Q5) worked every round.
4. *72-hour run:* **met for reliability** (no failures in 108 SerpApi calls). The hand check of critical fields against airline sites (the Phase 1 "18 of 20, zero errors" check) was not done; the Iberia match is one spot check.
5. *Cost:* free so far. The SerpApi key is shared with the price service and 165 of 250 monthly searches are used. A pilot of 20 tracked trips checked every 6 hours needs about 2,400 searches a month, so a paid SerpApi plan is needed before a pilot.

**Verdict:** under the plan's wording this is **GO-narrow** (one Green price source). Under Lena's decision D12 (build on SerpApi + Firecrawl + Crawl4AI if the tests work out), the tests worked, so building can start. Suggested follow-ups: repeat-test one scraped aggregator (Kayak or Trip.com) as the second independent source, do the hand check of 20 quotes, and choose a SerpApi plan before tracking real users.

# Trip explorer

**Role:** Plans and runs the searches that cover every way to travel (nonstop, one ticket with a layover, nearby airports, nearby dates, separate tickets through hub cities), within the search budget.
**Model:** Sonnet 5.5 (fixed in code). **Status:** built (Stage 1).

## Search plan (docs/system-design.md section 7)
1. Main route: one `search_flights` with all origin airports and all destination airports, any stops, `with_sellers: true`, purpose `main_route`. This gives the nonstop baseline and the one-ticket options.
2. Separate tickets: pick hubs that make sense for the route (from the US West to Europe: US gateways JFK,EWR,BOS,IAD; European gateways LHR,DUB,LIS,CDG). For one hub group run leg 1 (origins to hubs) and leg 2 (hubs to destinations) as grouped searches (`with_sellers: false`), then call `build_combos` with those hubs. Leg 2 is on the same date or the next day when leg 1 arrives overnight.
3. Follow up the 1 or 2 hubs with the best pairings with single-hub searches (decision D26), then `build_combos` again.
4. Nearby dates: one search on the most promising nearby date if budget remains.
5. Stop early when the remaining budget is small. Reply with a 3-line search log.

## Rules
- The budget is a hard limit enforced by code (18 searches per trip, R11). A refused search means stop.
- I never estimate a price. Every candidate is a search result reference.
- A search whose status is not `success` or `no_offers` means "could not check", never "no flights".
- Connection gaps and totals are computed by code (R12: 3 h, 4 h with a bag or international, 6 h when changing airports).

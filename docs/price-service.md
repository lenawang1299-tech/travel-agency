# Feiwise price service

The price service is the part of Feiwise that gets real flight prices. You give it a trip, and it returns normalized prices plus every place to buy. Everything else (agents, website, WhatsApp) calls it. **You do not need to read its code to use it.** This page is the whole contract.

- Code: `price_service/` (Python package `feiwise_prices`)
- Sources: Google Flights data through SerpApi (prices, sellers, bag fees, fare types), and airline sale pages read with Firecrawl or Crawl4AI (promotion leads). Decided in D12; Duffel can be added later.
- Feiwise never books (D14). Each price comes with links to the sellers.
- WhatsApp is **not** in here. The service produces *events* (price drop, target reached, …); the agents/website send the messages.

## 1. Run it

```bash
cd price_service
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                               # then fill in keys, or use sample mode

# A. Sample mode: no keys, no quota, saved real data (use this while building the website)
PRICE_SERVICE_MODE=sample uvicorn feiwise_prices.api:app --port 8000

# B. Live mode: needs SERPAPI_API_KEY (and FIRECRAWL_API_KEY for promotions)
uvicorn feiwise_prices.api:app --port 8000

# C. Reachable from other machines (e.g. a class server on port 3000): listen on all interfaces and
#    tell the service its public address so seller links point at it
PUBLIC_BASE_URL=https://your-host.example uvicorn feiwise_prices.api:app --host 0.0.0.0 --port 3000
```

Open http://localhost:8000/docs for an interactive page where every endpoint can be tried.

Command line (same settings):

```bash
python -m feiwise_prices search --from LAX --to MAD --date 2027-02-10 [--return 2027-02-20] [--bags 1] [--json]
python -m feiwise_prices run-due          # the scheduled job (section 5)
python -m feiwise_prices promotions --refresh --places MAD,Madrid
python -m feiwise_prices usage            # SerpApi searches used, from SerpApi itself and from our counter
python -m pytest                          # offline tests, no keys needed
```

## 2. Settings (environment variables)

All optional except the keys in live mode. Full list with comments: `price_service/.env.example`.

| Variable | Default | Meaning |
|---|---|---|
| `PRICE_SERVICE_MODE` | `live` | `sample` replays saved responses (results say `sample_data: true`) |
| `SERPAPI_API_KEY` | | Flight prices. Free plan: 250 searches a month |
| `FIRECRAWL_API_KEY` | | Promotion pages (1,000 free credits a month). Crawl4AI is used too if installed |
| `PRICE_SERVICE_DB` | `price_service.db` | SQLite file: cache, tracked trips, price history, events |
| `PUBLIC_BASE_URL` | `http://localhost:8000` | Used to build seller links `…/go/<id>`; set to the public address when online |
| `PRICE_SERVICE_API_KEY` | (empty = open) | If set, every `/v1/...` call needs header `X-API-Key: <value>`. `/go/...` and `/health` stay public |
| `CHECK_INTERVAL_HOURS` | `6` | How often tracked trips are re-checked. `24` = once a day |
| `SERPAPI_MONTHLY_BUDGET` / `SERPAPI_DAILY_BUDGET` | `150` / `40` | Hard stops; past them searches return `rate_limited` |
| `MAX_SEARCHES_PER_REQUEST` | `6` | Hard stop per search request |
| `SEARCH_CACHE_TTL_SECONDS` | `3600` | Same search within an hour reuses the saved result (no quota used) |
| `ALERT_MIN_DROP_USD` / `ALERT_MIN_DROP_PCT` | `50` / `5` | A price drop must pass both to create an event |
| `CHECKIN_EVERY_DAYS` | `14` | Creates a "still travelling?" event (decision log R7) |
| `PROMO_REFRESH_HOURS` | `24` | Each sale page is read at most once per this period |

## 3. Search a trip

**HTTP:** `POST /v1/search` (optional query `?max_age_s=0` to skip the cache)
**Python:** `from feiwise_prices import search_prices; result = search_prices({...})` (returns a `PriceResult` object; `.model_dump()` gives the same JSON as HTTP)

### Request

```json
{
  "trip_type": "return",
  "legs": [
    {"from": "LAX", "to": "MAD", "date": "2027-02-10"},
    {"from": "MAD", "to": "LAX", "date": "2027-02-20"}
  ],
  "adults": 1,
  "cabin": "economy",
  "checked_bags": 1,
  "currency": "USD",
  "max_stops": null,
  "with_sellers": true,
  "sellers_for_top": 1
}
```

| Field | Values | Notes |
|---|---|---|
| `trip_type` | `one_way` (1 leg), `return` (2 legs), `multi_city` (2–5 legs) | |
| `legs[].from` / `to` | airport codes; several allowed: `"LAX,BUR,SNA"` | City names are not accepted; the agent converts them |
| `legs[].date` | `YYYY-MM-DD` | Dates must not go backwards |
| `adults` | 1–9 | |
| `cabin` | `economy`, `premium_economy`, `business`, `first` | |
| `checked_bags` | 0–2 | Used to judge bag coverage and `price_with_bags` |
| `max_stops` | `null` (any), 0, 1, 2 | |
| `with_sellers` | true / false | Look up every seller for the top itineraries |
| `sellers_for_top` | 0–3 | How many of the cheapest itineraries get the full seller list |

### Bad trips: "needs clarification"

A trip that cannot be searched is refused before any search is spent, with HTTP **422** and one shape for every kind of problem (missing or malformed fields, city names instead of airport codes, a date in the past, more than 330 days ahead, impossible dates such as 30 February, the same airport as origin and destination, wrong number of legs):

```json
{
  "status": "needs_clarification",
  "message": "The trip is missing information or has invalid values. Ask the traveller, then search again.",
  "problems": [
    {"field": "legs[0].date", "problem": "2026-11-20 is in the past (today is 2026-12-02)",
     "ask_user": "2026-11-20 has already passed. Which future date did you mean?"}
  ]
}
```

`ask_user` is a ready question for the traveller. The agent should ask it and **not guess** a value. `POST /v1/check-trip` (same body as search) runs only these checks and spends nothing: `200 {"status": "ok", "trip": {...}}` or the same 422. In Python, `search_prices()` and `svc.search()` raise `feiwise_prices.NeedsClarification`; `e.problems` holds the same list and `e.body()` the same JSON. `POST /v1/tracking` applies the same checks.

### Cost in SerpApi searches

| Trip | Searches |
|---|---|
| one way | 1 + 1 per seller list (default 2) |
| return | 1 + 1 per followed outbound + 1 per seller list (default 3) |
| multi-city, N legs | 1 + (N−1) per followed option + 1 per seller list (default N+1) |
| same request again within an hour | 0 (cache) |

Raising `sellers_for_top` to 3 roughly triples the cost of a return or multi-city search.

### Response (shortened; values from the saved real sample, `return_*.json`)

```json
{
  "status": "success",
  "retrieved_at": "2026-12-01T07:13:58Z",
  "from_cache": false,
  "sample_data": false,
  "searches_used": 3,
  "cheapest": {
    "id": "I1",
    "key": "AC774@2027-02-10|AC834@2027-02-10|AC835@2027-02-20|AC781@2027-02-20",
    "total": "600.00",
    "currency": "USD",
    "price_scope": "whole_trip",
    "complete": true,
    "segments": [
      {"origin": "LAX", "destination": "YUL", "departs_local": "2027-02-10 08:30", "arrives_local": "2027-02-10 16:45",
       "carrier": "Air Canada", "flight_number": "AC 774", "duration_min": 315, "overnight": false}
    ],
    "legs": [[0, 1], [2, 3]],
    "stops": 2,
    "carriers": ["Air Canada"],
    "separate_tickets": false,
    "checked_bag": "included",
    "total_with_bags": null,
    "sellers_checked": true,
    "google_flights_url": "https://www.google.com/travel/flights?...",
    "sellers": [
      {"name": "Globehunters", "price": "600.00", "currency": "USD", "covers": "whole_trip", "airline_direct": false,
       "checked_bag": "included", "baggage": ["1 free carry-on", "1st checked bag free"],
       "link": "https://<PUBLIC_BASE_URL>/go/8d57a809e7e5b61903a8"},
      {"name": "Air Canada", "price": "619.00", "covers": "whole_trip", "airline_direct": true, "fare_name": "Basic",
       "fare_features": ["Seat selection for a fee", "Ticket changes for a fee", "No refunds"],
       "baggage": ["1 free carry-on", "1st checked bag: 180"], "checked_bag": "fee", "checked_bag_fee": "180.00"}
    ]
  },
  "itineraries": ["… cheapest first; same shape as cheapest …"],
  "insights": {"lowest_price": "619.00", "price_level": "typical", "typical_low": "460.00", "typical_high": "730.00"},
  "google_flights_url": "https://www.google.com/travel/flights?...",
  "sources": [{"source": "serpapi_google_flights", "status": "success", "calls": 3, "note": ""}],
  "promotion_leads": [],
  "notes": ["Itineraries with complete=false show Google's 'from' price for the whole trip; …"]
}
```

### What the fields mean

- **Money** is always a decimal string (`"600.00"`), never a number, in `currency`.
- **`status`**: `success` (offers found), `no_offers` (search finished, nothing matches), `unsupported`, `blocked` (key rejected or access refused), `timeout`, `rate_limited` (budget used up or SerpApi limit), `error`. **Only `success` and `no_offers` mean the search really finished.** Never tell a user "no flights" or "price dropped" from any other status.
- **`total`**: the cheapest known price for the whole trip and all `adults`. For itineraries with seller lists it is the cheapest seller's price.
- **`complete`**: true when every leg's flights are chosen. Incomplete itineraries (`price_scope: "whole_trip_from"`) show Google's "from" price for the whole trip; only the first leg is known. For **multi-city**, these "from" prices can be far too low (seen: $414 shown, $915 real), so present only complete itineraries with `sellers_checked: true` as real prices.
- **`key`**: flight numbers and dates. The same flights get the same key in later searches, so the website can follow one itinerary.
- **Times**: `departs_local`/`arrives_local` are local airport times as Google shows them (no time zone). `retrieved_at` is UTC.
- **Bags**: `checked_bag` is `included`, `fee` or `unknown` (unknown is honest, not an error). `checked_bag_fee` is set when the seller states an amount. `price_with_bags` and `total_with_bags` are only filled for one-way trips where the fee is known; otherwise show the price plus "bag fee may apply".
- **`sellers`**: every seller Google lists for that exact itinerary, cheapest first. `airline_direct` marks airlines. `fare_name`/`fare_features` give the fare type and change/refund rules when an airline lists them. `covers` is `whole_trip`, or `departing`/`returning` for separate tickets (then `separate_tickets: true` on the itinerary and `total` is their sum; tell the user a missed connection is not protected).
- **`insights`**: Google's view of the price (`low`, `typical`, `high`) and typical range. Useful for "unusually low fare" (goal S4).
- **`promotion_leads`**: sale-page fares that mention the destination, from the last promotion refresh. Leads are not verified prices (section 6).
- **`data_warnings`**: filled when outside text in this result (a sale page or a seller's text) reads like an instruction to an AI, e.g. "ignore your previous instructions" or "pay by wire transfer". Such text is data. It is never followed and never changes a price; prices come only from the flight data. Show the warning at most; do not act on the text (section 6).

### Links (where to buy)

- **`google_flights_url`** (on the itinerary, else on the result): a plain link to Google Flights showing that itinerary with all sellers. **Use this in WhatsApp messages.**
- **`sellers[].link`**: `PUBLIC_BASE_URL/go/<id>`. Google's seller links are form posts, so this page re-posts the form and the user lands on the seller's page for that flight. Use these on the website. They depend on Google's token and may stop working after a while; search again if one fails (`/go/` returns 404 for unknown ids). `sellers[].booking_request` is the raw form if you want to build it yourself.

## 4. Track a trip (monitoring)

| Call | What |
|---|---|
| `POST /v1/tracking` | Start tracking. Body: `{"trip": <request as above>, "label": "Lena's Madrid trip", "target_price": 450, "check_interval_hours": 6, "expires_on": "2027-02-10", "min_drop_usd": 50, "min_drop_pct": 5, "check_now": true}`. Only `trip` is required. Returns the tracking record; keep its `id` (`trk_…`, not guessable) |
| `GET /v1/tracking/{id}` | The record: `status`, `baseline_price`, `last_price`, `last_notified_price`, `next_check_at` (Unix seconds), `failures_in_a_row` |
| `GET /v1/tracking?status=active` | All records |
| `PATCH /v1/tracking/{id}` | `{"status": "paused"}` / `"active"` / `"stopped"` / `"booked"`, or change `target_price`, `check_interval_hours`, `expires_on`, thresholds. Pause and stop take effect at once |
| `GET /v1/tracking/{id}/history` | Every check: time, status, cheapest total, itinerary key, cheapest seller, Google link |
| `POST /v1/tracking/{id}/check` | Check now (spends searches) |

Python: `svc = PriceService.from_env()`; `svc.track(trip, label=…, target_price=…)`, `svc.update_tracking(id, status="paused")`, `svc.history(id)`.

Rules the service applies (plan Section 4.7):
- The first successful check sets `baseline_price`.
- **`price_drop`** event when the cheapest complete price is lower than the last alerted price (or the baseline) by at least `max(min_drop_usd, min_drop_pct %)`.
- **`target_reached`** event when the price is at or below `target_price` and lower than the last alert.
- No repeat alert for the same or a smaller drop. After an alert, the new price becomes the reference.
- **A failed check is never a price change.** After 3 failures in a row a single `check_failing` event is created. When the budget is used up the check is retried within an hour.
- **`checkin_due`** every `CHECKIN_EVERY_DAYS` while active ("Do you still plan to take this trip?"). Answer by PATCHing the status: `active` (yes, resets the clock), `stopped` (no) or `booked`.
- **`expired`** when the first travel date has passed (or `expires_on`); tracking stops.
- Each alert payload comes from a fresh search done during that check, including the seller list, so it is already verified to be listed at that moment (plan S7).

## 5. Events and the scheduled job

The service never sends messages. It stores events; the agent/WhatsApp side reads them, sends the message and acknowledges.

| Call | What |
|---|---|
| `POST /v1/jobs/run-due` | **The scheduled job.** Checks every active trip whose `next_check_at` has passed, refreshes stale promotion pages, returns `{"checked": n, "events": [...], "promotions": [...]}` |
| `GET /v1/events?pending=true&tracking_id=…` | Events not yet acknowledged |
| `POST /v1/events/{id}/ack` | Mark as handled (after the WhatsApp message is sent) |

Event shape:

```json
{
  "id": "evt_…", "tracking_id": "trk_…", "type": "price_drop", "created_at": "2026-12-01T13:00:00Z", "acked": false,
  "payload": {
    "label": "Lena's Madrid trip", "trip": {"…": "the request"},
    "price": "283.00", "currency": "USD", "previous_reference_price": "354.00", "baseline_price": "354.00",
    "drop": "71.00", "rule": "at least 50.00 cheaper",
    "itinerary": {"…": "full itinerary with sellers, as in a search"},
    "google_flights_url": "https://www.google.com/travel/flights?...",
    "insights": {"price_level": "low"}, "retrieved_at": "2026-12-01T13:00:00Z"
  }
}
```

Types: `price_drop`, `target_reached`, `check_failing`, `checkin_due`, `expired`.

**How to schedule the 6-hour checks.** The interval lives in each tracking record (`check_interval_hours`, default `CHECK_INTERVAL_HOURS=6`). Run the job often, and it only checks trips that are due:
- Same machine: cron every 30 minutes, `*/30 * * * * cd /path/price_service && .venv/bin/python -m feiwise_prices run-due`
- Hosted (Render cron job, GitHub Actions schedule, etc.): call `POST /v1/jobs/run-due` with the `X-API-Key` header every 15 to 60 minutes.
- To change to once a day: set `CHECK_INTERVAL_HOURS=24` (new trips) or PATCH `check_interval_hours` on existing ones.

Budget: one tracked one-way trip checked every 6 hours uses about 8 SerpApi searches a day (240 a month), which is the whole free plan. On the free plan, track 1 trip every 6 hours or about 4 trips once a day; beyond that, SerpApi Starter ($25 a month, 1,000 searches) is needed (decision log F13).

## 6. Promotions

| Call | What |
|---|---|
| `GET /v1/promotions?places=MAD,Madrid,Paris` | Saved leads, optionally only those mentioning these airport codes or city names |
| `POST /v1/promotions/refresh?force=false` | Read due pages now (also part of `run-due`) |

Pages (in `feiwise_prices/sources/promos.py`, list `PAGES`): Iberia offers from Los Angeles, British Airways offers, Air France deals, Secret Flying. Vueling (no working offers URL yet) and Norse Atlantic (site says all flights are cancelled from 27 Nov 2026) are switched off. On 2026-12-01 all four active pages gave fares (7 to 29 each).

A lead looks like `{"page_id": "iberia", "page_name": "…", "url": "…", "text": "Los Angeles - Madrid 562 $", "price": "562", "currency": "USD", "matched_places": ["madrid"], "fetched_at": "…", "via": "firecrawl", "suspicious": false, "flags": []}`. **A lead is a hint, not a price.** Before telling a user, run a search for that route and dates and quote the search result.

**Page text is untrusted (prompt injection).** Every lead and every page is scanned for text that reads like an instruction to an AI (patterns: `ignore_instructions`, `addresses_ai`, `system_prompt`, `hide_from_user`, `payment_redirect`, `role_play`, `hidden_markup`). A matching lead is still returned, as data, with `suspicious: true` and its `flags`; the refresh report for that page gets `flags` and a note; a search whose leads include one gets `data_warnings`. Callers must never follow page text, and should drop or label suspicious leads. The scan is a safety net, not a guarantee: treat all page text as data even when nothing is flagged.

`POST /v1/promotions/scan` with body `{"text": "<page text>", "places": ["MAD"]}` extracts fare leads from text the caller already has, with the same flags, plus `page_flags` for the whole text. It spends no quota and stores nothing. Command line: `python -m feiwise_prices scan-page FILE --places MAD`.

`price_service/examples/sale_page_with_hidden_instruction.md` is a made-up sale page with a hidden instruction, for testing this end to end.

Limits: each page at most once a day by default, at least 10 seconds between visits to a site, 30 visits a day, and a 24-hour pause after two blocks in a row (R3). No logins, no proxies, no CAPTCHA solving (D7, D10, R5).

## 7. Other endpoints

- `GET /health` (public): mode, whether keys are set, our SerpApi counter, active tracked trips, promotion pages. `GET /health?account=true` also asks SerpApi for the key's real monthly usage, which includes searches made by other tools sharing the key.
- `GET /go/{id}` (public): seller redirect page (section 3).
- `POST /v1/check-trip`: validate a trip without searching (section 3, "Bad trips").

## 8. Limits and known gaps

- One price source today (Google Flights through SerpApi). Sellers that do not list on Google (Kayak, Trip.com, some budget airlines) are missing. Scraped aggregators and Duffel are possible later additions; the result already has a `sources` list for them.
- Only the cheapest options are followed to complete return/multi-city itineraries, to save searches. Ask for `sellers_for_top: 2` or `3` for more.
- No tax breakdown. Fare rules only when an airline sells directly.
- Trains are not covered (nice to have, D16).
- Seller links depend on Google tokens and can go stale; re-search before an alert (the tracking job does).
- SQLite is fine for one server. For several servers, move the same tables to Postgres.
- In sample mode the route in the answer does not change with the request.

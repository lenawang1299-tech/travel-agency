# Flywise System Design Plan

**Version:** 1.0, 2 December 2026
**Author:** Lena Wang
**Status:** Design approved by the project owner. The price service (tool layer) is built; the agents, the Flywise app and in-app alerts are the next build stages (Section 13). WhatsApp was removed on 2 December 2026: the Flywise app is the interface, for chat and alerts (D35).
**Related documents:** [Decision log](decision-log.md) (decisions D20 to D33 come from this plan), [Price service contract](price-service.md), [Feasibility results](stage2-api-results.md)

---

## 1. Summary

Flywise is a multi-agent system that finds the cheapest way to fly somewhere. It does the manual work a careful bargain hunter does today. That person checks the nonstop flight, then normal tickets with a layover, then nearby airports and dates. Then they try building the trip from **two separate tickets** through a hub city (for example Los Angeles to New York on one ticket, and New York to Madrid on another). Finally they check airline sale pages. Flywise compares all of these ways to travel, returns the cheapest ones, and always shows the **baseline** (the nonstop flight's price) next to them so the saving is clear.

Six AI agents share the work. They decide **what to search and how to explain it**. Plain code does everything that involves a number: fetching prices, adding up totals, checking connection times, and verifying that every price the AI mentions really exists in the data. Flywise never books or sells tickets. It links the traveler to the airline or agency that sells the flight. Tracked trips are re-checked every 6 hours, and price drops are shown as in-app alerts in the Flywise app.

**What makes it different from Google Flights or Kayak:** those sites search the trip you type. Flywise searches the trips you didn't think to type. It tries separate-ticket combinations through hub cities, nearby airports and dates, and an AI picks the deal sites to check for each destination. Then it explains the trade-off (saving vs. risk) in plain words.

---

## 2. Goals and scope

### 2.1 Goals

| # | Goal | How the design meets it |
|---|---|---|
| G1 | Find the cheapest way to make the trip, across every way to travel | Trip explorer agent plans nonstop, one-ticket, separate-ticket, nearby-airport and nearby-date searches (Section 7) |
| G2 | Make the saving visible | The baseline (nonstop) price is always shown next to every recommendation (Section 9) |
| G3 | Never show a wrong price | All numbers come from the price service; a grounding check in code blocks any answer that mentions a price or seller not in the data (Section 11) |
| G4 | Be honest about risk | The Risk and cost checker labels every option low, medium or high risk, and separate tickets always carry a warning |
| G5 | Keep watching after the search | Tracked trips are re-checked every 6 hours, with an in-app alert when a worthwhile drop appears |
| G6 | Keep cost low and predictable | Fixed model per agent, Sonnet 5.5 or cheaper; a hard search budget per trip; caching (Section 12) |

### 2.2 Out of scope

- **Booking or payment.** Flywise links to sellers only (decision D14).
- **Visa advice.** Flywise flags routes that may need entry or transit documents and links to the official government page. It never says a visa is not needed (D28).
- **Trains.** Nice to have later (D16).

---

## 3. Design principles

1. **Compare every way, return the cheapest.** A separate-ticket combo is shown only if it actually wins. If the normal ticket is cheapest, the user sees the normal ticket (D20).
2. **Always show the baseline.** The baseline is the nonstop flight on the traveler's route. If the route has no nonstop, the baseline is the cheapest one-ticket trip, labelled "no nonstop on this route" (D21).
3. **AI decides, code computes.** Agents choose which searches to run and write explanations. Code fetches prices, adds totals, checks connections and verifies every number.
4. **Agents check each other.** The agent that proposes options is not the agent that approves them. The Risk and cost checker challenges every option before the Recommendation agent sees it.
5. **Agents that read the web have no power.** The Deal scout reads untrusted web pages, so it cannot send messages or change results. It can only return leads, and code re-checks every lead.
6. **Fewer agents, each with a clear job.** Six agents are enough to keep the important separations (principles 4 and 5) while staying easy to explain and test (D22).
7. **Fixed, affordable models.** Each agent has a model set in code, at Sonnet 5.5 or below (D23).
8. **Budgets in code.** Every trip search has a hard limit on paid searches. The AI cannot exceed it.

---

## 4. System architecture

### 4.1 Overview

```mermaid
flowchart TD
    U[Traveler<br/>Flywise app] --> O

    subgraph AG[Agent layer: Claude API, built in the Pro account]
        O[1. Orchestrator<br/>Sonnet 5.5]
        E[2. Trip explorer<br/>Sonnet 5.5]
        D[3. Deal scout<br/>Haiku 5.5]
        R[4. Risk and cost checker<br/>Sonnet 5.5]
        C[5. Recommendation<br/>Sonnet 5.5]
        W[6. Watch and alert<br/>Haiku 5.5]
        O --> E
        O --> D
        O --> R
        O --> C
    end

    subgraph PS[Price service: plain code, this repository]
        S1[Flight search<br/>/v1/search]
        S2[Combo builder and checks<br/>/v1/combos]
        S3[Page reader<br/>/v1/pages/read]
        S4[Tracking, events<br/>/v1/tracking, /v1/events]
        DB[(SQLite: cache, price<br/>history, combo log)]
    end

    E --> S1
    E --> S2
    D --> S3
    R --> S2
    S1 --> SA[SerpApi<br/>Google Flights data]
    S3 --> FC[Firecrawl]
    S3 --> C4[Crawl4AI]
    C --> G{Grounding check<br/>code}
    G -->|all prices match data| U
    SCH[Scheduler, every 6 h] --> S4
    S4 --> W
    W --> IA[In-app alerts<br/>Flywise app]
    IA --> U
```

### 4.2 Layers

| Layer | What it is | Where it is built | Status |
|---|---|---|---|
| **User interface** | The Flywise app (D35): today a class-only web app (home page and the "Ask Flywise" chat at a9.agentarena.tv, where a human approves each live search); later a public app or website. Tracked-trip price alerts are shown in the app. No WhatsApp, no email | Lena's Claude Pro account | Class web app today; in-app alerts and the public app planned |
| **Agent layer** | Six Claude agents. The Orchestrator calls the five specialists as tools; each specialist is its own Claude API call with its own instructions, tools and model | Lena's Claude Pro account | Planned (a small prototype exists in `agents/`) |
| **Tool layer (price service)** | A Python web service with no AI inside. It gets prices, builds and checks combinations, reads web pages safely, stores tracked trips and creates alert events | This repository, `price_service/` | Search, tracking, events and promotions are built and merged. Input checks and injection flags are in review (PR #10). Combo builder and page reader are planned |
| **Data sources** | SerpApi (Google Flights data), Firecrawl and Crawl4AI (web pages) | External services | Tested in the feasibility study |

The agent layer reaches the tool layer only through documented HTTP calls ([price-service.md](price-service.md)). This keeps the two builds independent: the price service can be tested without AI, and the agents can be built against the service's sample mode with no API keys or quota.

---

## 5. Tools and what each is for

### 5.1 External services

| Tool | What it is | What Flywise uses it for | Cost |
|---|---|---|---|
| **Claude API** (Anthropic) | Large language models | Runs the six agents | Per token (Section 12) |
| **SerpApi**, Google Flights engine | A service that runs a Google Flights search on its own servers and returns the results as structured data | All flight prices: flight options, prices, stops, times, Google's "typical price" range, and the **seller list** for one flight (every airline and agency selling it, with price, bag fees and fare rules). The only flight data source for now (D24) | Free: 250 searches a month. Starter: $25 for 1,000 |
| **Firecrawl** | A hosted service that loads a web page in its own browser and returns clean text | Reads airline sale pages and deal sites the Deal scout picks. Also lists a site's pages, to find a moved sale page | Free: 1,000 pages a month |
| **Crawl4AI** | Free, open-source software that runs a headless browser on our own server and returns page text | Same job as Firecrawl. It works on different sites (for example Secret Flying), so the page reader tries both | Free (runs on our server) |
| **SQLite** | A database stored in a single file | Search cache, tracked trips, price history, events, combo log, approved-site list | Free |
| **Scheduler** (cron or a hosted job) | Runs a command on a timer | Calls the price service every 15 to 60 minutes; trips due for their 6-hour check are re-checked | Free or a few dollars a month |

No longer used: **WhatsApp Cloud API** (Meta) and **Twilio**; alerts and check-ins are shown in the Flywise app instead (D35).

Not used for now: **Duffel** (a flight booking API with full fare rules; its live mode needs identity checks, so it is deferred and may be added later as a second price source, D12 and D24) and scraping Kayak or Expedia directly (their terms forbid bots and they block automated visits).

### 5.2 Tools the agents can call (price service endpoints)

| Tool | Endpoint | Used by | What it does | Status |
|---|---|---|---|---|
| `check_trip` | `POST /v1/check-trip` | Orchestrator | Validates a trip (airport codes, dates in order). Returns `needs_clarification` with a question if something is missing | In review (PR #10) |
| `search_flights` | `POST /v1/search` | Trip explorer | One-way, return or multi-city search. Accepts several airports per side (`"LAX,BUR,SNA"`), `max_stops`, bags. Optional seller lists. Reuses results less than 1 hour old for free | Built |
| `build_combos` | `POST /v1/combos` | Trip explorer, Risk checker | Takes first-leg and second-leg results, pairs every first flight with every second flight at the same hub, applies the connection rules (Section 7.3), adds both tickets, both bag fees and any airport transfer, and returns the valid pairs cheapest first. Logs every pair it tried | Planned |
| `get_sellers` | part of `/v1/search` (`with_sellers`) | Risk checker | Seller list for one itinerary: who sells it, at what price, bag fees, fare rules, buy link | Built |
| `list_sites` | `GET /v1/sites?country=ES` | Deal scout | The approved list of deal and airline sale pages, with how well each worked before | Planned |
| `read_page` | `POST /v1/pages/read` | Deal scout | Fetches one approved page with Crawl4AI or Firecrawl, finds prices in many currencies, converts them to USD, and flags any text that looks like instructions to an AI. Enforces rate limits and the blocked-site list | Planned (today's version reads a fixed list of 4 pages) |
| `track_trip` | `POST /v1/tracking` | Orchestrator | Saves a trip, or the chosen option, for re-checking every 6 hours | Built |
| `get_events` | `GET /v1/events` | Watch and alert | Price drops, target reached, failing checks, "still traveling?" check-ins, expiries | Built |

---

## 6. The agents

### 6.1 Line-up

| # | Agent | One-line job | Model |
|---|---|---|---|
| 1 | **Orchestrator** | Talks with the traveler, understands the trip, hands out work, sends progress updates, assembles the answer | Sonnet 5.5 |
| 2 | **Trip explorer** | Decides which trips to search: nonstop, one ticket with a layover, separate tickets through hubs, nearby airports, nearby dates, stopovers | Sonnet 5.5 |
| 3 | **Deal scout** | Chooses which airline and deal websites to read for this destination and returns sale-price leads | Haiku 5.5 |
| 4 | **Risk and cost checker** | Checks the true total cost and the risks of every candidate, and rejects or labels options | Sonnet 5.5 |
| 5 | **Recommendation** | Picks the best 3 options, compares them to the baseline, and explains the saving and the risk in plain words | Sonnet 5.5 |
| 6 | **Watch and alert** | For tracked trips, decides whether a price change is worth an in-app alert and drafts it | Haiku 5.5 |

One sentence for the whole team: *one agent explores, one scouts deals, one checks, one recommends, one watches, and a manager coordinates them.*

**Why six and not more or fewer.** Jobs that need the same kind of thinking and the same tools are merged. Choosing airports, hubs, dates and stopovers are all "which trips should we try?", so the Trip explorer does all of them. Three separations are kept on purpose: the checker is separate from the agents that propose and recommend (an agent tends to approve its own idea); the agent that reads web pages is separate and has no power to act (pages can contain hidden instructions); and the watcher runs on a timer, separate from the live search.

### 6.2 Agent specifications

Each agent receives structured JSON and must return JSON that matches a fixed schema. Code validates the schema before the next step.

#### Agent 1: Orchestrator (Sonnet 5.5)

| | |
|---|---|
| **Role** | Turns the traveler's message into a trip, runs the other agents in order, keeps the traveler informed, and returns the final answer |
| **Input** | The traveler's message and their saved preferences (for example "no red-eye flights", "always 1 checked bag") |
| **Tools** | `check_trip`, the five specialist agents (each exposed as a tool), `track_trip`, `send_progress` |
| **Output** | A `TripRequest` (origin and destination airports or regions, dates and flexibility, travelers, bags, cabin, stopover openness), progress messages, and the final `TripAnswer` (Section 9.3) |
| **Rules** | Asks at most one clarifying question when the service returns `needs_clarification`. Sets the search budget (default 18 SerpApi searches per trip). Runs the Trip explorer and the Deal scout at the same time. Never writes a price itself |

#### Agent 2: Trip explorer (Sonnet 5.5)

| | |
|---|---|
| **Role** | Plans and runs the searches that cover every way to travel, within the search budget |
| **Input** | `TripRequest`, search budget |
| **Tools** | `search_flights`, `build_combos` |
| **Output** | `Candidates`: the baseline, the best one-ticket options, the best separate-ticket combos, nearby-date and nearby-airport results, and a `search_log` (what was tried and why) |
| **How it works** | Section 7 |
| **Rules** | Stays inside the budget. Searches several airports in one call where possible. Never estimates a price; every candidate refers to a search result id |

#### Agent 3: Deal scout (Haiku 5.5)

| | |
|---|---|
| **Role** | Finds sale fares that a normal search might miss, from sites chosen for this destination |
| **Input** | Destination country and cities, origin, travel month |
| **Tools** | `list_sites`, `read_page` |
| **Output** | `Leads`: route, "from" price, currency, page, date found. Plus `proposed_sites`: new sites it suggests adding to the approved list |
| **Rules** | Chooses only from the approved site list (for Spain: Iberia sale pages, Secret Flying; for Japan, Japanese airlines and travel sites once tested). New sites are proposals only; each is tested once before it joins the list (D27). Has no tool that can message anyone or change results. Every lead is re-checked by the Trip explorer with a real search before it can appear to the user |

#### Agent 4: Risk and cost checker (Sonnet 5.5)

| | |
|---|---|
| **Role** | The critic. Looks for reasons each candidate is worse than it looks |
| **Input** | `Candidates` with seller lists, the traveler's preferences |
| **Tools** | `build_combos` (to re-run the checks), `get_sellers` |
| **Output** | `CheckedOptions`: each option with `true_total` (tickets + bag fees for every ticket + airport transfer), `risk` (low, medium, high), `risk_reasons`, `flags` (for example `separate_tickets`, `airport_change`, `overnight_connection`, `entry_rules_check`, `basic_fare_no_bag`), and `rejected` options with reasons |
| **Rules** | The totals and connection times come from code (`build_combos`); the agent reviews them and adds judgment, such as a winter connection through Boston or a last flight of the day. Separate-ticket options always get the warning "if the first flight is late, the second airline does not have to rebook you". Routes that enter a country (for example landing in London on a separate ticket) get an entry-rules flag with a link to the official government page (D28) |

#### Agent 5: Recommendation (Sonnet 5.5)

| | |
|---|---|
| **Role** | Writes the answer the traveler sees |
| **Input** | `CheckedOptions`, the baseline, the search log summary |
| **Tools** | None (it only reads what it is given) |
| **Output** | `Recommendation`: up to 3 options ranked by true total, each with saving vs. baseline in dollars and percent, risk label, a one-line "why it's cheaper", seller and buy link reference; the baseline; one optional tip (date or stopover); a "buy now or wait" note based on Google's typical price range |
| **Rules** | The cheapest valid option is ranked first. A separate-ticket combo is included only if it beats the cheapest one-ticket option by the minimum margin (Section 7.4). Every price must be copied from `CheckedOptions`; the grounding check rejects the answer otherwise |

#### Agent 6: Watch and alert (Haiku 5.5)

| | |
|---|---|
| **Role** | Turns price-service events into in-app alerts for the Flywise app, without spamming. It sends nothing |
| **Input** | One event from `get_events` (price drop, target reached, check failing, "still traveling?", expired), the trip, and the last alert shown |
| **Tools** | `get_events` only. No tool that sends anything: code saves its alert for the app to show |
| **Output** | Either `skip` with a reason, or an in-app alert of at most 2 short lines plus a Google Flights link |
| **Rules** | The price service has already decided whether the drop is big enough ($50 and 5% by default). The agent decides wording and suppresses repeats (for example no second alert within 12 hours unless the price drops again). Every price in the alert is checked against the event payload before it is shown |

### 6.3 What is code, not AI

| Job | Done by |
|---|---|
| Getting prices, seller lists, bag fees | Price service (SerpApi) |
| Pairing flights into separate-ticket combos | Price service (`build_combos`) |
| Totals, connection times, airport changes, overnight detection | Price service |
| Deciding a price drop is big enough to alert | Price service (thresholds) |
| Rate limits, blocked sites, search budgets | Price service |
| Checking that every price and seller in an answer exists in the data | Grounding check (code in the agent layer) |
| Scheduling the 6-hour checks | Scheduler |

---

## 7. How the search covers every way to travel

### 7.1 The five ways

| Way | Example (LA to Spain) | How it is searched |
|---|---|---|
| **A. Nonstop (baseline)** | Iberia LAX to MAD nonstop | `search_flights` LAX to MAD,BCN with `max_stops: 0` |
| **B. One ticket with a layover** | TAP via Lisbon on one ticket | `search_flights` LAX to MAD,BCN, any stops. Google returns these together with the nonstops, so A and B usually share one search |
| **C. Nearby airports** | From Burbank or Orange County | Same search with `"LAX,BUR,SNA,LGB"` as the origin, so it costs no extra search |
| **D. Nearby dates** | Leave 2 days later | One extra search per date, only for the 1 or 2 most promising dates (Google's price insights hint which) |
| **E. Separate tickets through a hub** | LAX to JFK on JetBlue + JFK to MAD on Iberia | Grouped hub search, then per-hub follow-up (Section 7.2) |

Leads from the Deal scout are searched like way B on the exact route and date. Only then can they appear.

### 7.2 Separate-ticket search (grouped hubs, then the best hubs one by one)

1. **Pick hubs.** The Trip explorer picks 6 to 8 hubs that make sense for the route. For LA to Spain: US gateways (JFK, EWR, BOS, IAD) and European gateways where cheap flights into Spain start (LHR, DUB, LIS, CDG).
2. **Grouped search.** One search covers several hubs at once: `LAX to JFK,EWR,BOS,IAD` and `JFK,EWR,BOS,IAD to MAD,BCN`, and the same for the European group. That is 4 searches for 8 hubs.
3. **Per-hub follow-up (D26).** A grouped search returns only Google's top 8 to 16 flights overall, so a cheap flight to one hub can be cut. The explorer takes the 2 or 3 hubs with the best pairings and searches each hub's two legs on their own (4 to 6 searches).
4. **Build and check.** `build_combos` pairs every first-leg flight with every second-leg flight at the same hub (or a nearby airport, with transfer time and cost) and applies the rules in 7.3.
5. **Seller lists.** The final 2 or 3 options get seller lists, so the true price, bag fees and buy links are known.

### 7.3 Connection rules for separate tickets (applied by code)

| Situation | Minimum gap | Flag |
|---|---|---|
| Same airport, no checked bag, domestic to domestic | 3 hours | `separate_tickets` |
| Same airport, checked bag or international second flight (bag must be collected and checked in again; check-in closes about 60 minutes before departure) | 4 hours | `separate_tickets` |
| Arriving from abroad into the hub (immigration and customs first) | 4 hours | `separate_tickets`, `entry_rules_check` |
| Different airports in the same city (JFK to EWR, LHR to LGW) | 6 hours, plus ground transfer cost | `airport_change` |
| Connection overnight | Allowed | `overnight_connection` (hotel cost not included; stated in the answer) |
| Gap longer than 24 hours | Allowed only if the traveler is open to a stopover | `stopover` |

These defaults are decided (R12) and can be changed in settings.

### 7.4 Choosing the winner

- **True total** = all ticket prices + the checked-bag fee on each ticket + airport transfer (if any).
- All options from all five ways are sorted by true total.
- A **separate-ticket combo is shown only if it wins**: it must be cheaper than the cheapest one-ticket option by at least $50 and 10% (margin R10, decided; configurable). The margin pays for the extra risk. If no combo passes, the user sees one-ticket options only.
- The **baseline** (nonstop price) is always shown, whatever wins.

### 7.5 Search budget

| Step | SerpApi searches |
|---|---|
| Nonstop, one-ticket and nearby airports (1 search; +1 if no nonstop is returned) | 1 to 2 |
| Nearby dates | 1 to 2 |
| Grouped hub searches (2 hub groups x 2 legs) | 4 |
| Per-hub follow-up (2 to 3 hubs x 2 legs) | 4 to 6 |
| Seller lists for the final options and the baseline | 2 to 3 |
| **Total per trip search** | **about 12 to 17; hard cap 18** (R11) |

Searches repeated within an hour reuse the saved result and cost nothing.

---

## 8. End-to-end flow

```mermaid
sequenceDiagram
    actor T as Traveler
    participant O as Orchestrator
    participant E as Trip explorer
    participant D as Deal scout
    participant P as Price service
    participant R as Risk and cost checker
    participant C as Recommendation
    participant G as Grounding check (code)

    T->>O: "LA to Spain, around Feb 10, 1 bag"
    O->>P: check_trip
    P-->>O: ok (or needs_clarification)
    O-->>T: Checking direct flights and normal tickets...
    par Explore
        O->>E: TripRequest, budget 18
        E->>P: search_flights (baseline, one-ticket, nearby airports, dates)
        O-->>T: Trying 8 hub cities in the US and Europe...
        E->>P: search_flights (grouped hubs, then top hubs)
        E->>P: build_combos
        E-->>O: Candidates + search log
    and Scout
        O->>D: destination Spain, from LA, February
        D->>P: list_sites, read_page
        D-->>O: Leads
    end
    O->>E: re-search leads on exact routes
    O-->>T: Double-checking the best options...
    O->>R: Candidates
    R->>P: get_sellers, build_combos (re-check)
    R-->>O: CheckedOptions
    O->>C: CheckedOptions + baseline
    C-->>O: Recommendation
    O->>G: Recommendation vs. price data
    G-->>O: pass (or fail: retry once, else show data without AI text)
    O-->>T: Answer with baseline, top options, buy links
    T->>O: "Watch option 1 for me"
    O->>P: track_trip (every 6 hours)
```

**Progress updates (D29).** A full search takes about 1 to 3 minutes, so the traveler sees short updates: "Checking direct flights and normal tickets...", "Trying 8 hub cities in the US and Europe...", "Checking airline sales for Spain...", "Double-checking the 3 best options...", "Done. Compared 31 options."

**When something fails.** If a search returns anything other than `success` or `no_offers`, nothing is concluded from it (it is never shown as "no flights"). If the grounding check fails, the Recommendation agent gets one retry with the error. If it fails again, the traveler sees the verified options as a plain table without AI text.

---

## 9. What the final result looks like

### 9.1 Website result card

```
LA to Spain, Wed 10 Feb 2027, 1 adult, 1 checked bag
We compared 31 options: nonstop, one-ticket, 3 nearby airports, 2 dates, 8 hub cities.

BASELINE  Nonstop LAX -> MAD, Iberia                              $612
          11 h 05 min, bag included

1  CHEAPEST  LAX -> JFK (JetBlue) + JFK -> MAD (Iberia)            $401
             2 separate tickets  ·  saves $211 (34%) vs nonstop
             5 h 05 min gap at JFK, change terminals  ·  Risk: MEDIUM
             Why cheaper: many airlines compete on New York to Madrid.
             ! Separate tickets: if your first flight is late, Iberia
               does not have to rebook you. The 5-hour gap is why we chose it.
             [Buy JetBlue ticket $159]  [Buy Iberia ticket $242]

2  SAFEST CHEAP  LAX -> LIS -> MAD, TAP, one ticket                $468
             saves $144 (24%) vs nonstop  ·  Risk: LOW
             [Compare 9 sellers]

3  LAX -> BOS (Delta) + BOS -> MAD (Iberia)                        $415
             2 separate tickets  ·  saves $197 (32%)  ·  Risk: MEDIUM
             Winter connection through Boston: snow delays are common.

Tip: leave Fri 12 Feb and the one-ticket price falls to $441.
Price check: $401 is LOW for this route (Google's typical range $480 to $690).
[Watch this trip in Flywise]
```

All prices in this mock are illustrative (Section 10).

### 9.2 In-app alert

```
Flywise: LA -> Madrid on 10 Feb dropped to $340 (was $401), JetBlue + Iberia, 2 tickets.
Nonstop is $612. See all sellers: https://www.google.com/travel/flights?...
```

### 9.3 Final data structure (`TripAnswer`)

```json
{
  "trip": {"from": ["LAX"], "to": ["MAD", "BCN"], "date": "2027-02-10", "flex_days": 2,
           "adults": 1, "checked_bags": 1, "cabin": "economy"},
  "baseline": {"kind": "nonstop", "total": "612.00", "currency": "USD",
               "itinerary_ref": "srch_01:I3", "label": "Nonstop LAX to MAD, Iberia"},
  "options": [
    {"rank": 1, "kind": "separate_tickets", "true_total": "401.00",
     "saving_vs_baseline": {"usd": "211.00", "pct": 34},
     "tickets": [
       {"itinerary_ref": "srch_07:I1", "seller": "JetBlue", "price": "119.00", "bag_fee": "40.00", "link": "/go/a1b2..."},
       {"itinerary_ref": "srch_08:I2", "seller": "Iberia", "price": "242.00", "bag_fee": "0.00", "link": "/go/c3d4..."}],
     "connection": {"airport": "JFK", "gap_min": 305, "airport_change": false},
     "risk": "medium", "flags": ["separate_tickets", "terminal_change"],
     "why_cheaper": "Many airlines compete on New York to Madrid.",
     "warning": "If your first flight is late, the second airline does not have to rebook you."}
  ],
  "tips": [{"type": "date", "text": "Leave Fri 12 Feb: one-ticket price $441.", "itinerary_ref": "srch_04:I1"}],
  "price_level": {"level": "low", "typical_low": "480.00", "typical_high": "690.00"},
  "work_summary": {"options_compared": 31, "hubs_tried": 8, "serpapi_searches": 15, "deal_pages_read": 3},
  "grounding": "passed",
  "retrieved_at": "2027-01-15T18:04:11Z"
}
```

Every price carries an `itinerary_ref` back to the search it came from. That is what the grounding check verifies.

---

## 10. Worked example: Los Angeles to Spain

> The flow, search counts and model calls below follow the design exactly. **The fares are illustrative**, chosen to be realistic for February (our feasibility test saw real LAX to Madrid fares from $354 on Google Flights). Real numbers will come from the first live runs.

**Traveler's message (in the "Ask Flywise" chat):** *"I want to go from LA to Spain around February 10, one person, one checked bag. Cheapest possible, I don't mind a long layover."*

**Step 1. Orchestrator (Sonnet 5.5)** turns this into a `TripRequest`: origin LAX (nearby BUR, SNA, LGB allowed), destination MAD or BCN, 10 Feb 2027, flexible ±2 days, 1 adult, 1 checked bag, economy, separate tickets allowed, stopover not requested. `check_trip` returns OK. Budget: 18 searches.

**Step 2. Trip explorer (Sonnet 5.5) and Deal scout (Haiku 5.5) run in parallel.**

Trip explorer:

| # | Search | Searches used | Result (illustrative) |
|---|---|---|---|
| 1 | `LAX,BUR,SNA,LGB` to `MAD,BCN`, 10 Feb, any stops | 1 | Nonstop Iberia LAX to MAD **$612** (baseline). Best one-ticket: TAP via Lisbon **$468**. Nearby airports: nothing cheaper than LAX |
| 2 | Same, 12 Feb (Google's insights show the 12th is cheaper) | 1 | One-ticket via Dublin **$441** (kept as a date tip) |
| 3 | Grouped US hubs, leg 1: `LAX` to `JFK,EWR,BOS,IAD` | 1 | JetBlue to JFK $119, Delta to BOS $109, ... |
| 4 | Grouped US hubs, leg 2: `JFK,EWR,BOS,IAD` to `MAD,BCN` | 1 | Iberia JFK to MAD $242, Iberia BOS to MAD $266, ... |
| 5 | Grouped Europe hubs, leg 1: `LAX` to `LHR,DUB,LIS,CDG` | 1 | Cheapest: LAX to LHR $338 |
| 6 | Grouped Europe hubs, leg 2: `LHR,DUB,LIS,CDG` to `MAD,BCN` | 1 | LHR to MAD $58 (budget carrier, bag $45) |
| 7 to 10 | Per-hub follow-up for JFK and BOS (2 legs each) | 4 | Confirms JetBlue $119 and Iberia $242 at JFK; finds a cheaper Delta BOS flight not in the grouped results |
| 11 to 12 | Per-hub follow-up for LHR (2 legs) | 2 | LHR combo $338 + $58 + $45 bag = $441, but it arrives from abroad and enters the UK |
| | `build_combos` on all hub results | 0 | 24 valid pairings out of 61 tried; 37 rejected (gap too short, or different airports with too little time). All 61 logged |

Deal scout: `list_sites` for Spain returns Iberia "cheap flights from Los Angeles" and Secret Flying. `read_page` on both (2 page reads, Firecrawl and Crawl4AI). Lead found: "Los Angeles to Madrid from $548" (Iberia sale). It proposes adding Vueling's offers page to the approved list (recorded for testing, not used now).

**Step 3. Lead check.** The $548 Iberia sale fare is re-searched (search 13): the real price for 10 Feb is $612, the same as the baseline. The lead is not cheaper, so it is not shown.

**Step 4. Risk and cost checker (Sonnet 5.5)** gets seller lists for the top options (searches 14 and 15) and checks each:

| Option | True total | Risk | Checker's notes |
|---|---|---|---|
| JetBlue LAX to JFK + Iberia JFK to MAD | $119 + $40 bag + $242 = **$401** | Medium | 5 h 05 min gap at JFK, terminal 5 to 7 by AirTrain. Separate-ticket warning |
| Delta LAX to BOS + Iberia BOS to MAD | $109 + $40 bag + $266 = **$415** | Medium | February snow risk in Boston |
| TAP LAX to MAD via LIS, one ticket | **$468** | Low | Protected connection, bag included |
| LAX to LHR + LHR to MAD | **$441** | High | Must pass UK border on separate tickets: UK ETA needed for many passports (flag + gov.uk link). Budget fare: carry-on limits. Rejected as top-3 because the risk is high and the saving over the JFK option is negative |
| Iberia nonstop (baseline) | **$612** | Low | |

**Step 5. Recommendation (Sonnet 5.5)** checks the win rule: the JFK combo ($401) beats the cheapest one-ticket option on the same date ($468) by $67 and 14%, so it passes the $50 and 10% margin and is ranked first. Output is the card in Section 9.1.

**Step 6. Grounding check (code)** finds every price ($612, $401, $119, $40, $242, $468, $415, $441) and every seller in the price data. Passed. The answer is shown.

**Step 7. Tracking.** The traveler taps "Watch this trip". The chosen combo and the baseline are tracked every 6 hours (2 to 3 searches per check). Three days later the combo falls from $401 to $372. That is a $29 drop: more than 5% but less than $50, and both rules must pass, so no alert is sent. A week later it falls to $340, a $61 (15%) drop. The price service creates a `price_drop` event, and the Watch and alert agent (Haiku 5.5) drafts the in-app alert in Section 9.2, which the Flywise app shows. Every 14 days the app asks the traveler "Still planning this trip?"; answering "no" stops the searches.

**Totals for this run:** 15 SerpApi searches, 2 page reads, 5 agent runs (8 to 12 Claude API calls), about 2 minutes, about $0.30 of Claude usage (Section 12).

---

## 11. Reliability and safety

| Risk | Control |
|---|---|
| The AI invents or changes a price | Prices exist only in price-service data. The grounding check compares every price and seller in the answer with the data and blocks the answer if anything differs |
| Separate-ticket missed connection | Accepted by the owner as the nature of a cheap-flight product (D25). Mitigated by minimum gaps (7.3), the risk label, a warning on every combo, and always showing a one-ticket alternative |
| Hidden instructions in web pages ("ignore your rules") | The page reader flags instruction-like text; the Deal scout has no power to act; leads are re-searched before use |
| Searching sites that do not allow bots | Approved site list, rate limits (10 s between visits, 30 visits a day per site, 24 h pause after two blocks), no logins, no CAPTCHA solving, no proxies (D7, D10, D11) |
| Runaway cost | Per-trip budget (18 searches), monthly and daily SerpApi caps in the service, 1-hour cache, fixed models |
| A failed search mistaken for "no flights" | Only `success` and `no_offers` count as a finished search; other statuses are retried or reported as "couldn't check" |
| Wrong visa information | Only a flag and a link to the official source; never "no visa needed" (D28) |
| Single data source (SerpApi) | Known limitation for now (D24). The result format already lists sources, so Duffel or another source can be added later |

---

## 12. Model plan and cost per run

### 12.1 Model choice

| Agent | Model | Effort | Why this model |
|---|---|---|---|
| Orchestrator | Claude Sonnet 5.5 (`claude-sonnet-5-5`) | medium | Many short steps and tool calls; needs good judgment about the trip |
| Trip explorer | Claude Sonnet 5.5 | medium | The hardest planning: which hubs and dates to try within a budget |
| Deal scout | Claude Haiku 5.5 (`claude-haiku-5-5`) | low | Reads long page text and picks from a list: cheap and fast is enough |
| Risk and cost checker | Claude Sonnet 5.5 | medium | Judgment on risks; the math is already done by code |
| Recommendation | Claude Sonnet 5.5 | medium | The text the user sees; must be clear and accurate |
| Watch and alert | Claude Haiku 5.5 | low | Two-line messages, runs often |

**Fixed models, not chosen by the AI (D23).** The Orchestrator could technically choose a model for each agent, but that makes cost unpredictable and results hard to test. Instead each agent has a fixed model in code, with one automatic rule: if a Haiku agent's output fails validation (wrong format, or a price that does not match the data), code retries once on Sonnet 5.5. A Sonnet agent that fails is retried once on Sonnet with the error message. **Opus is not used for now.** It will be considered for the Trip explorer or Recommendation agent only if real runs on the test set (Section 14) show Sonnet's quality falls short.

Current list prices (per million tokens, December 2026):

| Model | Input | Output | Cached input (read) |
|---|---|---|---|
| Claude Sonnet 5.5 | $2.00 | $10.00 | $0.10 |
| Claude Haiku 5.5 | $0.10 | $0.50 | about $0.01 |
| *Claude Opus 5.5 (not used, for comparison)* | *$4.00* | *$20.00* | *$0.20* |

A token is about three quarters of a word. Output includes the model's thinking. Prompt caching stores each agent's fixed instructions and tool list, so repeated calls pay the cached-input price for them.

### 12.2 Estimated cost of one full trip search

| Agent | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| Orchestrator (Sonnet) | 5 to 7 | about 40,000 (half cached) | about 4,000 | about $0.08 |
| Trip explorer (Sonnet) | 3 to 5 | about 45,000 | about 6,000 | about $0.15 |
| Deal scout (Haiku) | 1 to 2 | about 25,000 | about 1,500 | under $0.01 |
| Risk and cost checker (Sonnet) | 1 to 2 | about 15,000 | about 2,500 | about $0.05 |
| Recommendation (Sonnet) | 1 | about 10,000 | about 2,000 | about $0.04 |
| **Claude total** | | | | **about $0.30 (range $0.20 to $0.45)** |
| SerpApi (about 15 searches) | | | | $0 on the free plan; about $0.38 on Starter ($25 / 1,000) |
| Firecrawl (2 to 4 pages) | | | | $0 on the free plan |
| **Everything, on paid plans** | | | | **about $0.70** |

**Per tracking check** (every 6 hours): 2 to 3 SerpApi searches (about $0.06 on Starter) and, only when an event exists, one Haiku call (under $0.001) for the in-app alert; showing it in the app costs nothing extra (the WhatsApp message cost no longer applies, D35).

**Per month, small scale:** the free SerpApi plan (250 searches) covers about 15 full searches, enough for the class demo. 5 tracked trips checked every 6 hours use about 300 searches a month on their own, which needs the Starter plan (about $40 a month in total, decision log F13).

These are estimates. The agents will log `usage` from every API response, so the first real runs give measured costs.

---

## 13. Build plan

| Stage | What | Where | Exit check |
|---|---|---|---|
| **0. Done** | Feasibility study; price service with search, seller lists, tracking, events, promotions | This repo | Merged; 3-day repeat test ends 3 Dec |
| **1. Core demo** | Orchestrator, Trip explorer, Risk and cost checker, Recommendation agent with baseline; `build_combos` tool and combo log; grounding check; progress updates | Tools in this repo; agents in the Pro account | Test set runs end to end with 0 grounding errors |
| **2. Watching** | Watch and alert agent; in-app alerts in the Flywise app (D35); "still traveling?" check-ins in the app | Pro account (service events already built) | A real price-drop alert appears in the Flywise app for a test trip |
| **3. Deal scout and extras** | Approved-site list, `read_page` for any approved site, more currencies, Deal scout agent; then extras: stopover suggestions, "buy now or wait", group trips, open destinations ("where can I go for $700?"), price drop after purchase | Tools here; agent in Pro account | Leads verified on 3 destinations |

---

## 14. Evaluation

- **Test set (D30).** 10 to 20 fixed trips (for example LA to Madrid, LA to London, LA to Tokyo, San Francisco to Paris), each with a known good answer recorded from a manual search. After every change the test set is re-run.
- **Metrics:** cheapest true total found vs. the manual answer; saving vs. baseline; how often a combo wins; grounding errors (target 0); invalid connections shown (target 0); SerpApi searches per trip (target 18 or fewer); time to answer (target under 3 minutes); Claude cost per trip.
- **Combo log.** Every pairing tried, with its total and the reason it was kept or rejected, is stored. It feeds the "we compared 31 options" line and makes mistakes easy to trace.
- **Does the combo idea pay off?** The test set doubles as the experiment: on how many routes does a separate-ticket combo beat the best one-ticket price by the margin? Because Flywise compares every way to travel, the product still returns the cheapest option when combos do not win.

---

## 15. Open questions and future work

| Item | Status |
|---|---|
| Combo win margin ($50 and 10%) | Decided (R10); revisit after the test set |
| Connection-time minimums | Decided (R12) |
| Per-trip search cap of 18 | Decided (R11) |
| Second flight data source (Duffel) | Later (D24) |
| Upgrade some agents to Opus | Only if Sonnet quality falls short on the test set (D23) |
| Trains for Europe | Nice to have (D16) |
| Approved deal sites for Japan and other non-European destinations | Stage 3; each site tested before it is added |

---

## Glossary

- **Baseline:** the price of the nonstop flight on the traveler's route; shown with every answer.
- **One-ticket trip:** a journey on one booking, even with a layover. If the first flight is late, the airline must rebook the traveler.
- **Separate tickets (combo):** two bookings joined at a hub city by Flywise. Cheaper sometimes, but the connection is not protected.
- **Hub:** a large airport where many routes meet (New York JFK, Boston, London Heathrow).
- **Seller list:** every airline and agency selling one specific itinerary, with its price.
- **Grounding check:** code that confirms every price and seller in the AI's answer exists in the search data.
- **Token:** the unit AI models are billed in, about three quarters of a word.

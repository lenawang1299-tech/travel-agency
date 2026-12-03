# Other risk checks (2026-12-01)

The checks beyond scraping, run alongside the 3-day Stage 3 repeat runs (that run was not touched). Claude's findings; decisions Lena made during the check are logged as D14 to D16 in `decision-log.md`.

Spend: $0. SerpApi searches used here: 7 (2 booking, 4 multi-city, 1 rail). No WhatsApp or email messages sent. No accounts created.

## Summary

| Check | Result | Needs Lena |
|---|---|---|
| 1. Where to buy (links to sellers) | **Works.** One SerpApi call lists every seller Google shows for a flight (11 for LAX to MAD: 2 airlines and 9 agencies) with price and bag fees. Google's own page for that itinerary is a plain link that lists all sellers. Direct seller links opened the right flight at the right price on 5 of 10 sites from a cloud robot browser; the other 5 blocked the robot browser, which a real person's phone would not hit | Nothing |
| 2. Multi-city | **Works**, at 4 SerpApi searches per itinerary (one per leg, plus one for sellers). Google even suggested separate tickets that were cheaper | Nothing |
| 2b. Trains | Timetables yes (Eurostar, SNCF via Google Maps data in SerpApi), **date-specific prices no**. Trainline route pages give "from" prices only | Nothing; trains are optional (D16) |
| 3. AI cost and reliability | Prototype built (`agents/`), with code that rejects any price or seller the AI did not get from the data. **Not run on a real model: there is no Anthropic API key in the environment.** Estimate: about $0.06 per full search on Claude Opus 5.5, $0.03 on Sonnet 5.5, under $0.01 on Haiku 5.5 | An Anthropic API key, from an account opened with a separate email |
| 4. WhatsApp alerts | **Feasible and cheap** (well under $1 a month for a handful of trips). Needs a Meta business setup, a phone number not used on WhatsApp, and approved message templates. Marketing messages to US numbers are blocked by Meta, so alerts must be about a trip the user asked to track | How to set up the Meta account given the no-personal-accounts rule (P10) |
| 5. Hosting and monthly cost | About **$40 a month** for 5 tracked trips checked every 6 hours; **about $10 a month** if checked once a day | Approve spending when the build needs it |

## 1. Where to buy: seller links

Lena's rule (D14): Flywise never books. It shows where to buy and links there.

**What SerpApi gives.** A flight search returns 8 to 16 flight options. A second call with an option's `booking_token` returns every seller Google lists for that exact flight. For LAX to MAD on 10 Feb 2027 (Aer Lingus EI 68 / EI 594):

| Seller | Google price | Link opened (cloud robot browser) |
|---|---|---|
| Aer Lingus (airline) | $354 | Right route and date on aerlingus.com, but its flight list came back empty ("cannot find flights") |
| Iberia (airline) | $474 | Iberia error page |
| FlightHub | $488 | Cloudflare robot check |
| Gotogate | $510 | **Right flight, $509.70, fare choices with bags** |
| OneTravel | $488 | Access denied |
| Travomint | $513 | **Right flight page, $512** |
| ScholarTrip | $488 | **Right flight, $487** |
| Ovago | $478 | **Right flight (8:25 pm, via DUB), $477.80, with fare upgrades** |
| Justfly.com | $488 | Cloudflare robot check |
| AranGrant | $477 | **Right flight, $476** |
| business-class.com | $5,390 | Not opened |

**Reading.** Every site that let the robot browser in showed the same flight at Google's price (within $1). The failures are robot-browser blocks, the kind a person's phone does not get; the Aer Lingus page may also need a person's browser session. This should be rechecked by hand from a phone before launch.

**Is it every seller?** It is every seller Google Flights shows, which covers the airlines and the large agencies that sell through Google. Sites that do not list on Google (for example Kayak, Trip.com, and some budget airlines) are not in it; the scraped aggregators from Stage 1 are the way to add those.

**How links should work in WhatsApp.**
- Google's per-seller links are form submissions (a URL plus form data), not plain links, so they cannot be pasted into a message. Flywise needs a small redirect page (`flywise.app/go/<id>`) that submits the form when tapped. This is what the test did.
- Better default: SerpApi's `google_flights_url` for the itinerary is a plain link to the Google Flights page that lists **all sellers with prices and bag fees** (checked: it showed the same 11 sellers, $354 lowest, and the "$354 is low, typical $425 to $660" note). Send that link in WhatsApp, and show the per-seller list on the Flywise website.
- Links can go stale as prices change; Flywise should re-check right before sending an alert (already in the plan, Section 4.7).

## 2. Multi-city and trains

**Multi-city (LAX→MAD 10 Feb, MAD→CDG 15 Feb, LHR→LAX 20 Feb).** SerpApi's multi-city search works leg by leg: the first call lists options for leg 1, each choice returns a token for the next leg, and the last leg gives a token for the seller list. Total 4 calls.

| Step | Cheapest option |
|---|---|
| Leg 1 | Aer Lingus EI 68 / EI 594, trip total from $818 |
| Leg 2 | Iberia IB 585, trip total $886 |
| Leg 3 | TAP TP 1363 / TP 247, trip total $886 |
| Sellers | Google suggested **separate tickets for $867**: Bravofly $334 + Iberia $129 + TAP $404, each with its own link |

Cost note: exploring several choices per leg multiplies the calls, so multi-city monitoring should re-check only the chosen itinerary, not every combination. Separate tickets carry the usual risk (a missed connection is not protected); the plan already requires showing this.

**Trains.** SerpApi's Google Maps directions (1 call, Paris Gare du Nord to London St Pancras) returned exact Eurostar and TGV times and train numbers but no fares. The Eurostar search page showed an error to the robot browser; Renfe's home page loads but needs form steps; Trainline's route page loads with a "from $65" price, not a date price. Conclusion: trains can be shown as timetable plus an indicative "from" price and a link, which fits D16 (trains are nice to have). Real date prices would need a rail partner API (Trainline and Rail Europe offer partner programmes) or browser automation of the booking forms, both left for later.

## 3. AI cost and reliability

**Prototype** (`agents/`, Python, Anthropic SDK):
- An **orchestrator agent** reads the trip request and calls two specialist tools: `search_flights` and `get_seller_prices`.
- A **deal analyst** turns the collected data into a `DealReport` (verdict, 1 to 3 picks, WhatsApp text) using structured output, so the reply always matches the schema.
- **Grounding check in code**: every pick's option, seller and price must exist in the data from SerpApi, or the alert is not sent. Tests show it rejects a made-up price, a made-up seller and a made-up option (`agents/tests/test_grounding.py`, 4 tests pass).
- Prices, links and seller lists never come from the AI; the AI only chooses and explains.

**Not run on a real model.** The environment has no Anthropic API key (`ANTHROPIC_API_KEY` is not set and no login profile exists), so no tokens were measured. The request code was checked as far as the API's sign-in step.

**Estimate** from the real data sizes (the search result is about 1,700 characters, each seller list about 1,400): about 7,700 input and 1,250 output tokens per full search (4 orchestrator turns plus the analyst).

| Model | Price per million tokens (in / out) | Per full search | 5 trips, 60 AI runs a month |
|---|---|---|---|
| Claude Opus 5.5 | $4 / $20 | about $0.06 | about $3.50 |
| Claude Sonnet 5.5 | $2 / $10 | about $0.03 | about $1.70 |
| Claude Haiku 5.5 | $0.10 / $0.50 | under $0.01 | under $0.10 |

Thinking tokens could double the output figure; still well under $10 a month. Routine monitoring checks do not need AI at all: code compares the new price with the last one and calls the AI only when there is something to explain.

**To run it** once a key exists: `cd agents && pip install anthropic pydantic httpx && python -m feiwise_agents.run --repeat 5` (uses saved samples, no SerpApi searches). It prints tokens, cost, and whether every report passed validation.

## 4. WhatsApp alerts (replaces email, D15)

Superseded 2026-12-02: WhatsApp was removed from Flywise (decision D35); kept as history.

Options: **Meta's WhatsApp Cloud API directly** (no middleman fee), or **Twilio** (adds $0.005 per message in or out, easier tooling). Both need a Meta business setup.

| Topic | Finding (sources below) |
|---|---|
| Pricing model | Per delivered message from the business, by category and country. Messages from users are free |
| Alert type | A price alert for a trip the user asked to track is a **utility** template. North America utility list rate is from $0.0034 per message |
| 24-hour window | When the user has messaged in the last 24 hours, replies are free-form "service" messages. Since 1 Oct 2026 the first 1,000 service messages a month per number are free, then charged; utility templates inside the window are now charged too |
| Outside 24 hours | Only pre-approved templates can be sent (e.g. "Price drop on your {{trip}}: now {{price}} with {{seller}}. See options: {{link}}") |
| US numbers | Meta does **not deliver marketing templates to US numbers** (paused since 1 Apr 2025, still in effect). Utility alerts are fine. So no general "deal of the week" blasts to US users |
| Limits | New, unverified businesses can start conversations with about 250 people a day; business verification and an approved display name raise this |
| Setup | A Meta developer account (Facebook login or a managed Meta account), a business portfolio, a phone number that is not on the WhatsApp app and can receive a code, approved templates, a payment method for paid messages. Meta provides a test number for development |
| Chat as the interface | Users can describe a trip, pause or stop tracking by messaging; the orchestrator agent reads the message. This works within the same API |

**Cost for 5 tracked trips** (about 10 alerts per trip per month): about $0.20 on Meta directly, about $0.45 through Twilio, plus a phone number (Twilio US numbers cost roughly $1 to $2 a month; not checked today).

**Conflict with D10 (no personal accounts):** Meta requires a Facebook account or a "managed Meta account" to own the developer app. Options for Lena (P10): a new Facebook account opened with the separate project email, a managed Meta account if Meta offers one to her business, or Twilio's sign-up flow (which still links a Meta business portfolio). Nothing was set up.

**Promotion inbox** (the plan's optional data source): still feasible as a separate project mailbox that receives airline newsletters; it is a source, not a way to reach users. Not tested today.

## 5. Hosting and monthly cost

Proposed layout for the prototype:

| Part | Where | Price (official pages, 2026-12-01) |
|---|---|---|
| Website | Vercel (Hobby free, Pro $20 a month) or Render web service ($7 a month, 512 MB) | $0 to $7 |
| Agents API + WhatsApp webhook | Same Render web service | included |
| Scheduled checks and browser worker (Crawl4AI) | Render cron job, 1 CPU / 2 GB at $0.00058 a minute; about 10 minutes a day | about $0.20 |
| Database | Supabase free (500 MB; pauses after a week with no activity) or Render Postgres $6 | $0 to $6 |
| Flight prices | SerpApi | see below |
| Promotions | Firecrawl free 1,000 credits a month (about 10 pages a day = 300) | $0 |
| AI | Anthropic API | about $2 to $4 |
| WhatsApp | Meta / Twilio | under $1 plus a number |

**SerpApi volume** decides the bill. 5 trips checked every 6 hours = 600 searches a month, plus seller lookups when a price moves (about 60) = about 660. That needs the **Starter plan, $25 a month for 1,000 searches**. Checking once a day = about 165 searches, which fits the free 250. Multi-city trips cost 4 searches per check. SerpApi's Legal Shield (cover for scraping claims) starts at the $150 Production plan, which matters for a public launch.

| Scenario | Monthly total |
|---|---|
| 5 trips, every 6 hours | about **$40** (SerpApi $25, Render $7, database $0 to $6, AI $3, WhatsApp $1 to $3) |
| 5 trips, once a day | about **$10** (SerpApi free, Render $7, AI $2, WhatsApp $1) |
| Public launch, 500 trips, once a day | SerpApi about 16,500 searches: Production $150 or Big Data $275; hosting about $50; AI about $50 to $100 |

Vercel notes Hobby is free with usage caps; its fair-use policy should be checked before any commercial use.

## Sources

- [Meta: WhatsApp Business Platform pricing](https://developers.facebook.com/docs/whatsapp/pricing)
- [Meta: marketing template per-user limits (US pause)](https://developers.facebook.com/documentation/business-messaging/whatsapp/templates/marketing-templates/per-user-limits/)
- [Meta: messaging limits](https://developers.facebook.com/documentation/business-messaging/whatsapp/messaging-limits)
- [Meta: Cloud API get started](https://developers.facebook.com/docs/whatsapp/cloud-api/get-started)
- [Twilio: WhatsApp pricing](https://www.twilio.com/en-us/whatsapp/pricing)
- [SerpApi pricing](https://serpapi.com/pricing), [Firecrawl pricing](https://www.firecrawl.dev/pricing), [Render pricing](https://render.com/pricing), [Supabase pricing](https://supabase.com/pricing), [Vercel pricing](https://vercel.com/pricing)
- Anthropic model prices: Claude API reference, cached 2026-11-03

Raw SerpApi responses and screenshots stay in the session scratch space (not committed); two cleaned samples are in `agents/samples/` (API key removed).

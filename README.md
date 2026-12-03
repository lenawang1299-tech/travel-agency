# Flywise

Flywise is a multi-agent bargain-flight research product, built as AI agents in code (no n8n): it explores alternative airports, dates, city orders, and ticket structures, prices the complete journey, and shows the traveler an alert in the Flywise app when a worthwhile option appears. It never books: it shows where to buy and links there.

The full product plan lives in the project files (`Flywise_Product_Implementation_Plan.md`). This repository tracks the build.

## Status

**In progress.** The price service and an agent prototype work today. The full agent system, the public Flywise app and its in-app price alerts are not built yet. The checklist at the bottom of this page tracks each stage.

## What works today

- **Price service** (`price_service/`): give it a trip and it returns normalized prices plus every place to buy. It covers one-way, return and multi-city searches, a one-call comparison of every way to fly (nonstop baseline, one ticket with stops, nearby dates, separate tickets through hub cities, with the cheapest returned and combos shown only when they win), seller lists with bag fees, tracked trips with price-drop events, and a search budget with caching. It refuses bad trips with a question to ask the traveller, and treats text from web pages as data only (instruction-like text is flagged, never followed). It is available as an HTTP API and a command line tool. Quick start for callers: [docs/price-service-quickstart.md](docs/price-service-quickstart.md). Full contract: [docs/price-service.md](docs/price-service.md).
- **Agent prototype** (`agents/`): an orchestrator agent calls the search tools and a deal analyst returns a structured report. Code then checks every price and seller in the report against the price data and refuses to alert if anything does not match.
- **Feasibility study** (`feasibility/`, `tracking/`, `docs/stage*-results.md`): the tests that decided which data sources the product is built on.

## Try it without API keys

Sample mode replays saved real responses, so it needs no keys and uses no quota.

```bash
cd price_service
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
PRICE_SERVICE_MODE=sample uvicorn feiwise_prices.api:app --port 8000
```

Then open http://localhost:8000/docs to try every endpoint, or run the offline tests with `python -m pytest`.

## How it fits together

```
traveller's request
      |
orchestrator agent  ->  specialist agents (planned)
      |
price service  ->  Google Flights data via SerpApi (prices, sellers, bag fees)
      |        ->  airline sale pages via Firecrawl / Crawl4AI (promotions)
      |
grounding check: every price and seller the AI mentions must exist in the price data
      |
result shown with links to each seller (Flywise never books)
```

## Repository layout

| Folder | Contents |
|---|---|
| `price_service/` | The price service package, its API, saved samples and tests |
| `agents/` | Agent prototype, output schemas and grounding tests |
| `feasibility/` | Test harness used for the data-source feasibility study |
| `tracking/` | Result logs from the feasibility runs |
| `docs/` | Decision log, price service contract, test plan and stage results |

## Current stage: scraping feasibility test

Building starts only after we confirm we can reliably get real prices from at least two independent sources.

- Plan: [docs/scraping-feasibility-test-plan.md](docs/scraping-feasibility-test-plan.md)
- Decision log: [docs/decision-log.md](docs/decision-log.md)
- Test harness: [feasibility/](feasibility/README.md)
- Per-source tracker: [tracking/scraping-test-tracker.csv](tracking/scraping-test-tracker.csv)
- Per-attempt log: [tracking/scraping-test-results.csv](tracking/scraping-test-results.csv)
- Other risk checks (seller links, multi-city, AI cost, WhatsApp (dropped, D35), hosting): [docs/other-risk-checks.md](docs/other-risk-checks.md)
- Agent prototype: [agents/](agents/feiwise_agents/run.py)
- **Price service** (trip in, prices and where to buy out; HTTP API + Python): [docs/price-service.md](docs/price-service.md), code in [price_service/](price_service/)
- **System design plan** (six agents, models, tools, end-to-end flow, LA to Spain worked example, cost per run): [docs/system-design.md](docs/system-design.md)
- Handoff prompt for the teacher-provided Claude (agents, Flywise app, in-app alerts): [docs/HANDOFF_PROMPT.md](docs/HANDOFF_PROMPT.md)

## Project checklist

### Feasibility test (before Phase 0/1)
- [x] Test plan written
- [x] Test harness built (offline tests pass; not yet run on real sites)
- [ ] Owner decisions on budget, prohibited sites, residential runs, accounts (plan Section 13)
- [ ] Stage 0: desk review of ToS, robots.txt, APIs for all sources
- [ ] Stage 1: reachability probe (cloud and residential)
- [ ] Stage 2: single-query extraction on ~15 sources
- [ ] Stage 3: 20-task gate run on 3–5 sources
- [ ] Stage 4: 72-hour soak
- [x] Other risk checks: seller links, multi-city, WhatsApp (later dropped, D35), hosting cost (AI cost estimated; live run waits on an Anthropic key)
- [ ] Feasibility report and GO / GO-narrow / NO-GO decision

### Product build (after GO)
- [ ] Phase 0: source capability matrix, schemas, env template, architecture, backlog
- [ ] Phase 1: reliable quote acquisition (two sources). Price service built on SerpApi + Firecrawl/Crawl4AI (`price_service/`), including `/v1/compare`, `/v1/combos`, `/v1/sellers`, `/v1/sites` and `/v1/pages/read`; second independent price source still to add
- [ ] Phase 2: route comparison and agent coordination. Stage 1 agents built (`agents/`, D31): Orchestrator, Trip explorer, Risk and cost checker, Recommendation, combo tool, grounding check; tested with a scripted model and sample data. First real-model run waits on `ANTHROPIC_API_KEY`
- [ ] Phase 3: promotions and monitoring
- [ ] Phase 4: visual website integration
- [ ] Phase 5: multi-city expansion and final delivery

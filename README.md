# Feiwise

Feiwise is a multi-agent bargain-flight research product, built as AI agents in code (no n8n): it explores alternative airports, dates, city orders, and ticket structures, prices the complete journey, and emails the traveler when a worthwhile option appears.

The full product plan lives in the project files (`Feiwise_Product_Implementation_Plan.md`). This repository tracks the build.

## Current stage: scraping feasibility test

Building starts only after we confirm we can reliably get real prices from at least two independent sources.

- Plan: [docs/scraping-feasibility-test-plan.md](docs/scraping-feasibility-test-plan.md)
- Decision log: [docs/decision-log.md](docs/decision-log.md)
- Test harness: [feasibility/](feasibility/README.md)
- Per-source tracker: [tracking/scraping-test-tracker.csv](tracking/scraping-test-tracker.csv)
- Per-attempt log: [tracking/scraping-test-results.csv](tracking/scraping-test-results.csv)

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
- [ ] Feasibility report and GO / GO-narrow / NO-GO decision

### Product build (after GO)
- [ ] Phase 0: source capability matrix, schemas, env template, architecture, backlog
- [ ] Phase 1: reliable quote acquisition (two sources)
- [ ] Phase 2: route comparison and seven-agent coordination
- [ ] Phase 3: promotions and monitoring
- [ ] Phase 4: visual website integration
- [ ] Phase 5: multi-city expansion and final delivery

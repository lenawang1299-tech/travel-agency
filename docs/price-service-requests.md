# Requests to the price service

Things the agent layer needs from `price_service/`. The agents' Claude does not edit the price service; the other Claude picks these up.

| # | Date | Request | Why | Workaround in the agent layer | Status |
|---|---|---|---|---|---|
| Q1 | 2026-12-02 | `POST /v1/combos` (design section 5.2): pair first-leg and second-leg results at the same hub, apply the R12 gaps, add both tickets and bag fees and any transfer, return valid pairs cheapest first, log every pair. | One place for the combo rules, shared by Trip explorer and Risk checker; log in the service database. | `agents/feiwise_agents/combos.py` does this in code with the same rules; log in `agents/logs/combos.jsonl`. Swap to the endpoint when it exists. | Open |
| Q2 | 2026-12-02 | Airport time zones (or UTC times) on each segment. | Connection gaps are computed from local times; correct when both flights use the same airport or city, which is all the combo tool allows, but a UTC time would make it safe in general. | Pairs only within one city. | Open |
| Q3 | 2026-12-02 | A way to get bag fees for more than the cheapest itinerary per search without a full seller lookup each. | In live data most itineraries have `checked_bag: unknown`, so for travellers with a bag only a few options have a confirmed total. | Options with an unknown bag fee are shown with the known subtotal, labelled, and get no savings badge; combos need confirmed bag fees to win. | Open |
| Q4 | 2026-12-02 | `POST /v1/pages/read` and `GET /v1/sites` (design 5.2). | Needed for the Deal scout (Stage 3). | Not needed for Stage 1. | Open |
| Q5 | 2026-12-02 | Docs wording only, no code change: in `docs/price-service.md` and `docs/price-service-quickstart.md`, change "turn events into WhatsApp messages" to "turn events into in-app alerts", and the other WhatsApp mentions the same way ("use it in WhatsApp", "the agent/WhatsApp side", "after the WhatsApp message is sent", "(agents, website, WhatsApp)"). | D35: WhatsApp was removed from Flywise; price alerts are shown in the Flywise app. | None needed: the agent layer already reads these docs as in-app alerts. | Open |

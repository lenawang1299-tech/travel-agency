# Flywise agents (Stage 1)

The agent team from [`docs/system-design.md`](../docs/system-design.md), built as Claude API calls in Python (no n8n, D13). Stage 1 (D31): **Orchestrator** (Chief of Staff), **Trip explorer**, **Risk and cost checker**, **Recommendation**, plus the separate-ticket **combo tool**. Deal scout (Stage 3) and Watch and alert (Stage 2) have a `core.md` but are not built yet.

Each agent has a folder in `team/`: `core.md` (who it is, its rules; used as its system prompt) and `record.jsonl` (one line per action, appended by code).

## What is AI and what is code

| Job | Who |
|---|---|
| Turn the message into a trip, decide the order of work | Orchestrator (Sonnet 5.5) |
| Choose which searches to run (main route, hubs, dates) | Trip explorer (Sonnet 5.5) |
| Label risk, reject bad options | Risk and cost checker (Sonnet 5.5) |
| Pick up to 3 options, explain why and the trade-off | Recommendation (Sonnet 5.5) |
| Prices, sellers, links | Price service only |
| 18-search budget (R11), connection gaps (R12), totals, combo win rule $50 and 10% (R10), baseline (D21) | Code (`session.py`, `combos.py`) |
| Grounding: every $ amount in AI text must exist in the data; else one retry, then a plain table | Code (`session.ungrounded_amounts`) |
| Stop and ask on bad input; outside text is data only | Code guards plus the agents' rules |

Models are fixed in `config.py` (D23). Output that fails a code check is retried once with the errors.

## Run the class demo

Two terminals, from the repository root. Keys go in the environment settings, never in chat or in git.

```bash
cd price_service && pip install -r requirements.txt
```

```bash
PRICE_SERVICE_MODE=sample uvicorn feiwise_prices.api:app --port 8000
```

For live prices, drop `PRICE_SERVICE_MODE=sample` (needs `SERPAPI_API_KEY`) and set `PUBLIC_BASE_URL` to where the demo app is reachable (e.g. `https://a9.agentarena.tv`), because the app passes seller links (`/go/...`) through.

```bash
cd agents && pip install -r requirements.txt
```

```bash
uvicorn feiwise_agents.webapp:app --host 0.0.0.0 --port 3000
```

Open port 3000: (1) Meet the team, (2) Plan a trip, (3) Stopped cases. The same steps from the command line:

```bash
python -m feiwise_agents.demo intro
```

```bash
python -m feiwise_agents.demo trip "One way from Los Angeles to Madrid on 10 February 2027, one checked bag"
```

```bash
python -m feiwise_agents.demo stop-bad
```

```bash
python -m feiwise_agents.demo stop-injection
```

Notes:
- Sample mode always answers with the saved LAX to Madrid data, whatever route is asked. Hub searches then return non-matching flights, which the code drops, so **combos only appear with live prices**. The page and the CLI label sample results "demo data".
- A live trip uses up to 18 SerpApi searches (typically fewer). Repeating the same trip within an hour is free (cache).
- Without `ANTHROPIC_API_KEY` only the intro works (read straight from the files, labelled offline).
- `PRICE_SERVICE_URL` (default `http://localhost:8000`) points the agents at the price service; `PRICE_SERVICE_API_KEY` if the service requires one.

## Tests

```bash
cd agents && python -m pytest -q
```

They use the real price service in sample mode and a scripted stand-in for Claude, so they need no keys: bad input stops before any search; the budget is enforced; a made-up price is rejected and retried; a hidden instruction's $89 fare is rejected; connection gaps and the win rule follow R10 and R12.

`feiwise_agents/run.py` is the earlier one-agent prototype and still works.

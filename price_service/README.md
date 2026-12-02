# Feiwise price service

Trip in, normalized flight prices and where to buy out. **Short version for callers (agents): [../docs/price-service-quickstart.md](../docs/price-service-quickstart.md).** Full guide: **read [../docs/price-service.md](../docs/price-service.md)**: it is the full guide (how to run, every endpoint, request and response fields, tracking, events, settings).

Quick start without any keys:

```bash
pip install -r requirements.txt
PRICE_SERVICE_MODE=sample uvicorn feiwise_prices.api:app --port 8000   # then open http://localhost:8000/docs
python -m pytest                                                        # offline tests
```

Layout: `feiwise_prices/models.py` (the contract), `service.py` (search, tracking, events), `api.py` (HTTP), `sources/serpapi.py` (Google Flights via SerpApi), `sources/promos.py` (sale pages via Firecrawl/Crawl4AI), `limits.py` (budgets and site limits), `store.py` (SQLite), `checks.py` (trip checks and prompt-injection flags), `samples/` (saved real responses), `examples/` (test page with a hidden instruction).

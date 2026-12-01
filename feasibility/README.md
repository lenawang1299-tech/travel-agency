# Feasibility test harness

Code for the scraping feasibility test described in [../docs/scraping-feasibility-test-plan.md](../docs/scraping-feasibility-test-plan.md).

## Safety rules built into the code

- **No personal accounts.** Nothing here logs in to any site. The browser probe starts from an empty profile every time. API keys must come from accounts opened with a separate email, and live only in `.env`, which is never committed.
- **Polite by default.** At least 10 seconds between requests to a site, at most 30 a day per site, and a 24-hour stop for a site after two challenges in a row (`feasibility/ratelimit.py`).
- **A block is never "no flights".** CAPTCHAs, access-denied pages, login walls and suspiciously empty pages are logged as `blocked` (`feasibility/detect.py`). No CAPTCHA solving, no proxies, no stealth mode.
- **Ruled-out sources are never contacted.** `sources.yaml` marks them `in_scope: false`.
- **Home-connection protection.** List a source id under `residential_skip` in `sources.yaml` and it never runs when `ORIGIN_NETWORK=residential`.
- **Spend cap.** `run_queries` stops at `--max-cost` (default $1).

## Setup

```bash
cd feasibility
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # fill in keys from separate-email accounts
python -m pytest -q tests   # offline tests, no network
```

Optional: `pip install playwright && playwright install chromium` for the browser probe, `pip install "crawl4ai>=0.8.7"` for promotion pages.

## Running the stages

| Stage | Command | Cost | Touches |
|---|---|---|---|
| 0 Desk check | `python -m feasibility.stage0_robots` | $0 | Only each site's `robots.txt` |
| 1 Reachability | `python -m feasibility.stage1_probe --methods M1,M3` | $0 | One page per site per method |
| 2–3 Duffel | `python -m feasibility.run_queries --source duffel` | $0 in test mode, $0.005 per live search | Duffel API |
| 2–3 SerpApi | `python -m feasibility.run_queries --source serpapi` | Free up to 250 searches a month | SerpApi |
| 2 Promotions | `python -m feasibility.run_queries --source promo` | $0, or Firecrawl credits | One sale page per airline per tool |

Rate-limit state (per-site request times and 24-hour stops) is kept in `tracking/ratelimit-state.json` and committed, so the stops survive a fresh cloud container.

Use `--ids D1,D10` or `--groups airline,promo` to limit a run. Results append to `tracking/scraping-test-results.csv`; raw evidence goes to `evidence/` (not committed).

## Status

- Offline tests pass. The robots check, the web-request probe and the promotion-page fetch were exercised against a local test page.
- **Not yet run against any real site or API.** The Duffel, SerpApi and Firecrawl adapters are written from public documentation and must be confirmed on the first real call.
- Per-site price extractors for airline and booking websites (Stage 2) are written after Stage 1 shows which sites are reachable.

Crawl4AI in the cloud environment: install `crawl4ai`, then pin `playwright==1.63.0` so it matches the pre-installed browser, and run with `PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers`. Do not run `playwright install`.

Run log: Duffel (test token), SerpApi and Firecrawl/Crawl4AI were first run on 2026-12-01; see `../docs/stage2-api-results.md`.

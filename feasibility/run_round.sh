#!/usr/bin/env bash
# One Stage 3 repeat round: SerpApi standard searches (+ seller-by-seller prices for one-way
# searches) and the promotion pages. About 12 SerpApi searches and 6 Firecrawl credits per round.
# Safe to run in a fresh cloud container. Usage: bash feasibility/run_round.sh
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt "crawl4ai>=0.8.7"
  .venv/bin/pip install -q "playwright==1.63.0"   # match the pre-installed browser; never `playwright install`
fi
export PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers
.venv/bin/python -m feasibility.run_queries --source serpapi --booking
.venv/bin/python -m feasibility.run_queries --source promo

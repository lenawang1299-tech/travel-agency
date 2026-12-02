"""Fixed settings for the Stage 1 agent team. Change values here or with environment variables.

Every rule below is a decision in docs/decision-log.md; the AI cannot change any of them.
"""
from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEAM_DIR = Path(os.environ.get("FLYWISE_TEAM_DIR", ROOT / "team"))
LOG_DIR = Path(os.environ.get("FLYWISE_LOG_DIR", ROOT / "logs"))

PRICE_SERVICE_URL = os.environ.get("PRICE_SERVICE_URL", "http://localhost:8000").rstrip("/")
PRICE_SERVICE_API_KEY = os.environ.get("PRICE_SERVICE_API_KEY", "")

# D23: fixed model per agent, Sonnet 5.5 or cheaper. A failed validation is retried once.
SONNET = "claude-sonnet-5-5"
HAIKU = "claude-haiku-5-5"
MODELS = {
    "orchestrator": SONNET,
    "trip_explorer": SONNET,
    "risk_checker": SONNET,
    "recommendation": SONNET,
    "deal_scout": HAIKU,      # Stage 3, not built yet
    "watch_alert": HAIKU,     # Stage 2, not built yet
}
RETRY_MODEL = {HAIKU: SONNET, SONNET: SONNET}
EFFORT = {"orchestrator": "low", "trip_explorer": "medium", "risk_checker": "low", "recommendation": "low"}
# $ per million tokens (input, output), list prices checked 2026-12-01.
PRICES = {SONNET: (2.0, 10.0), HAIKU: (0.10, 0.50)}

# R11: hard cap on SerpApi searches per trip search.
SEARCH_BUDGET = int(os.environ.get("FLYWISE_SEARCH_BUDGET", "18"))
# R10: a separate-ticket combo wins only if cheaper than the best one ticket by BOTH margins.
COMBO_MIN_USD = Decimal(os.environ.get("FLYWISE_COMBO_MIN_USD", "50"))
COMBO_MIN_PCT = Decimal(os.environ.get("FLYWISE_COMBO_MIN_PCT", "10"))
# R12: minimum connection gaps for separate tickets, in minutes.
GAP_SAME_AIRPORT_NO_BAG_DOMESTIC = 180
GAP_SAME_AIRPORT_BAG_OR_INTL = 240
GAP_AIRPORT_CHANGE = 360
GAP_STOPOVER = 24 * 60

MAX_TOOL_TURNS = 14  # stops a runaway agent loop
SEPARATE_TICKET_WARNING = "If your first flight is late, the second airline does not have to rebook you."

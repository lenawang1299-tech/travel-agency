"""Settings, all from environment variables (see price_service/.env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PKG = Path(__file__).resolve().parent


def load_dotenv(path: Path = Path(".env")) -> None:
    """Read KEY=value lines from .env into the environment (values already set win)."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _f(name: str, default: float) -> float:
    v = os.environ.get(name, "")
    return float(v) if v.strip() else default


def _i(name: str, default: int) -> int:
    return int(_f(name, default))


@dataclass
class Settings:
    # "live" calls SerpApi/Firecrawl; "sample" replays saved responses (no keys, no quota).
    mode: str = "live"
    serpapi_key: str = ""
    firecrawl_key: str = ""
    db_path: Path = Path("price_service.db")
    public_base_url: str = "http://localhost:8000"   # used to build /go/<id> seller links
    api_key: str = ""                                 # if set, callers must send X-API-Key

    # Paid-quota guards. SerpApi free plan = 250 searches a month, shared with every test.
    serpapi_monthly_budget: int = 150
    serpapi_daily_budget: int = 40
    max_searches_per_request: int = 6
    serpapi_min_gap_s: float = 1.0

    search_cache_ttl_s: int = 3600          # identical searches within an hour reuse the result
    check_interval_hours: float = 6.0       # default re-check period for tracked trips
    checkin_every_days: int = 14            # "still travelling?" reminder (decision log R7)
    min_drop_usd: float = 50.0              # alert when cheaper by at least this much...
    min_drop_pct: float = 5.0               # ...and at least this percent (the larger rule wins)

    promo_refresh_hours: float = 24.0
    promo_min_gap_s: float = 10.0           # politeness limits for scraped pages (decision log R3)
    promo_max_per_day: int = 30
    http_timeout_s: float = 60.0

    # Comparing every way to travel (POST /v1/compare, /v1/combos). All decided in docs/decision-log.md.
    compare_max_searches: int = 18          # R11: hard cap per comparison
    combo_min_usd: float = 50.0             # R10: a separate-ticket combo wins only if cheaper than the best
    combo_min_pct: float = 10.0             #      one-ticket option by at least $50 AND 10%
    gap_domestic_no_bag_min: int = 180      # R12: minimum connection gaps for separate tickets
    gap_bag_or_intl_min: int = 240
    gap_airport_change_min: int = 360
    stopover_min: int = 24 * 60             # gaps this long count as a stopover
    airport_transfer_usd: float = 50.0      # estimate added when the hub airports differ (JFK -> EWR)
    extra: dict = field(default_factory=dict)

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        return cls(
            mode=os.environ.get("PRICE_SERVICE_MODE", "live").strip().lower() or "live",
            serpapi_key=os.environ.get("SERPAPI_API_KEY", ""),
            firecrawl_key=os.environ.get("FIRECRAWL_API_KEY", ""),
            db_path=Path(os.environ.get("PRICE_SERVICE_DB", "price_service.db")),
            public_base_url=os.environ.get("PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/"),
            api_key=os.environ.get("PRICE_SERVICE_API_KEY", ""),
            serpapi_monthly_budget=_i("SERPAPI_MONTHLY_BUDGET", 150),
            serpapi_daily_budget=_i("SERPAPI_DAILY_BUDGET", 40),
            max_searches_per_request=_i("MAX_SEARCHES_PER_REQUEST", 6),
            search_cache_ttl_s=_i("SEARCH_CACHE_TTL_SECONDS", 3600),
            check_interval_hours=_f("CHECK_INTERVAL_HOURS", 6.0),
            checkin_every_days=_i("CHECKIN_EVERY_DAYS", 14),
            min_drop_usd=_f("ALERT_MIN_DROP_USD", 50.0),
            min_drop_pct=_f("ALERT_MIN_DROP_PCT", 5.0),
            promo_refresh_hours=_f("PROMO_REFRESH_HOURS", 24.0),
            compare_max_searches=_i("COMPARE_MAX_SEARCHES", 18),
            combo_min_usd=_f("COMBO_MIN_USD", 50.0),
            combo_min_pct=_f("COMBO_MIN_PCT", 10.0),
            gap_domestic_no_bag_min=_i("GAP_DOMESTIC_NO_BAG_MIN", 180),
            gap_bag_or_intl_min=_i("GAP_BAG_OR_INTL_MIN", 240),
            gap_airport_change_min=_i("GAP_AIRPORT_CHANGE_MIN", 360),
            airport_transfer_usd=_f("AIRPORT_TRANSFER_USD", 50.0),
        )

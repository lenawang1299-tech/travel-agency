"""Limits enforced in code, so a bug or a busy day cannot burn the quota or hammer a site.

- Paid APIs (SerpApi): monthly and daily search budgets, a small gap between calls.
- Scraped pages: at least 10 s between visits to one site, at most 30 a day, and a
  24-hour stop after two blocks in a row (decision log R3, same rules as feasibility/).
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

from .store import Store

DAY = 86400.0


class LimitReached(Exception):
    """Not allowed right now. The message says why; callers report status rate_limited."""


def month_start(now: float) -> float:
    d = datetime.fromtimestamp(now, timezone.utc)
    return datetime(d.year, d.month, 1, tzinfo=timezone.utc).timestamp()


class QuotaGuard:
    def __init__(self, store: Store, source: str, monthly: int, daily: int, min_gap_s: float = 0.0,
                 sleep=time.sleep):
        self.store, self.source = store, source
        self.monthly, self.daily, self.min_gap_s = monthly, daily, min_gap_s
        self.sleep = sleep

    def usage(self) -> dict:
        now = self.store.clock()
        return {"source": self.source,
                "used_this_month": self.store.uses_since(self.source, month_start(now)),
                "monthly_budget": self.monthly,
                "used_last_24h": self.store.uses_since(self.source, now - DAY),
                "daily_budget": self.daily}

    def remaining(self) -> int:
        u = self.usage()
        return max(0, min(u["monthly_budget"] - u["used_this_month"], u["daily_budget"] - u["used_last_24h"]))

    def acquire(self) -> None:
        u = self.usage()
        if u["used_this_month"] >= self.monthly:
            raise LimitReached(f"{self.source}: monthly budget of {self.monthly} searches used")
        if u["used_last_24h"] >= self.daily:
            raise LimitReached(f"{self.source}: daily budget of {self.daily} searches used")
        s = self.store.source_state(self.source)
        wait = self.min_gap_s - (self.store.clock() - s["last_ts"])
        if wait > 0:
            self.sleep(wait)
        s["last_ts"] = self.store.clock()
        self.store.save_source_state(s)
        self.store.record_use(self.source)


class SiteLimiter:
    STRIKES_TO_STOP = 2
    COOLDOWN_S = DAY

    def __init__(self, store: Store, min_gap_s: float = 10.0, max_per_day: int = 30, sleep=time.sleep):
        self.store, self.min_gap_s, self.max_per_day, self.sleep = store, min_gap_s, max_per_day, sleep

    def acquire(self, site: str) -> None:
        key = f"site:{site}"
        s, now = self.store.source_state(key), self.store.clock()
        if now < s["stopped_until"]:
            raise LimitReached(f"{site}: paused for 24 hours after repeated blocks")
        if self.store.uses_since(key, now - DAY) >= self.max_per_day:
            raise LimitReached(f"{site}: daily limit of {self.max_per_day} visits reached")
        wait = self.min_gap_s - (now - s["last_ts"])
        if s["last_ts"] and wait > 0:
            self.sleep(wait)
        s["last_ts"] = self.store.clock()
        self.store.save_source_state(s)
        self.store.record_use(key)

    def record(self, site: str, blocked: bool) -> None:
        s = self.store.source_state(f"site:{site}")
        s["strikes"] = s["strikes"] + 1 if blocked else 0
        if s["strikes"] >= self.STRIKES_TO_STOP:
            s["stopped_until"] = self.store.clock() + self.COOLDOWN_S
            s["strikes"] = 0
        self.store.save_source_state(s)

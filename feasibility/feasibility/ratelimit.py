"""Politeness limits, enforced in code so a mistake cannot hammer a site.

Defaults (decision log R3): at least 10 s between requests to a site, at most 30 a
day, and a 24-hour stop for a site after two challenges in a row.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

MIN_GAP_S = 10.0
MAX_PER_DAY = 30
STRIKES_TO_STOP = 2
COOLDOWN_S = 24 * 3600


class Refused(Exception):
    """Raised when a request is not allowed right now."""


class Limiter:
    def __init__(self, state_path: Path, clock=time.time, sleep=time.sleep):
        self.path = Path(state_path)
        self.clock, self.sleep = clock, sleep
        self.state = json.loads(self.path.read_text()) if self.path.exists() else {}

    def _s(self, source_id: str) -> dict:
        return self.state.setdefault(source_id, {"times": [], "strikes": 0, "stopped_until": 0})

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.state))

    def acquire(self, source_id: str) -> None:
        """Wait for the minimum gap, or raise Refused if the site is stopped or over quota."""
        s, now = self._s(source_id), self.clock()
        if now < s["stopped_until"]:
            raise Refused(f"{source_id}: stopped after repeated challenges, retry after cooldown")
        s["times"] = [t for t in s["times"] if now - t < 86400]
        if len(s["times"]) >= MAX_PER_DAY:
            raise Refused(f"{source_id}: daily limit of {MAX_PER_DAY} reached")
        if s["times"]:
            wait = MIN_GAP_S - (now - s["times"][-1])
            if wait > 0:
                self.sleep(wait)
        s["times"].append(self.clock())
        self._save()

    def record(self, source_id: str, challenged: bool) -> None:
        s = self._s(source_id)
        s["strikes"] = s["strikes"] + 1 if challenged else 0
        if s["strikes"] >= STRIKES_TO_STOP:
            s["stopped_until"] = self.clock() + COOLDOWN_S
            s["strikes"] = 0
        self._save()

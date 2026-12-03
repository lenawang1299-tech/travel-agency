"""The agents' only door to prices: the price service HTTP API (docs/price-service-quickstart.md).

Agents never see raw SerpApi data and never write a price; everything comes back from here."""
from __future__ import annotations

from typing import Any

import httpx

from . import config


class NeedsClarification(Exception):
    def __init__(self, body: dict):
        super().__init__(body.get("message", "needs clarification"))
        self.body = body
        self.problems = body.get("problems", [])


class PriceClient:
    def __init__(self, client: httpx.Client | None = None, base_url: str | None = None):
        headers = {"X-API-Key": config.PRICE_SERVICE_API_KEY} if config.PRICE_SERVICE_API_KEY else {}
        self.http = client or httpx.Client(base_url=base_url or config.PRICE_SERVICE_URL, timeout=180, headers=headers)

    def _post(self, path: str, body: dict) -> dict:
        r = self.http.post(path, json=body)
        if r.status_code == 422:
            raise NeedsClarification(r.json())
        r.raise_for_status()
        return r.json()

    def check_trip(self, trip: dict) -> dict:
        return self._post("/v1/check-trip", trip)

    def search(self, trip: dict) -> dict:
        return self._post("/v1/search", trip)

    def scan(self, text: str, places: list[str]) -> dict:
        return self._post("/v1/promotions/scan", {"text": text, "places": places})

    def track(self, trip: dict, **kw: Any) -> dict:
        return self._post("/v1/tracking", {"trip": trip, **kw})

    def health(self) -> dict:
        r = self.http.get("/health")
        r.raise_for_status()
        return r.json()

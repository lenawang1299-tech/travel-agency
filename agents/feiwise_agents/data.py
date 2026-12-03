"""Turns SerpApi Google Flights responses into short, token-cheap tool results.

Live mode calls SerpApi (needs SERPAPI_API_KEY). Sample mode reads saved responses from
agents/samples/, so the agents can be tested without spending searches.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import httpx

from .schemas import FlightOption, SellerOffer

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
URL = "https://serpapi.com/search.json"


class FlightData:
    def __init__(self, live: bool = False):
        self.live = live
        self.options: dict[str, FlightOption] = {}
        self.sellers: dict[str, list[SellerOffer]] = {}
        self.links: dict[str, str] = {}  # option_id -> Google Flights page listing every seller
        self._tokens: dict[str, str] = {}
        self._params: dict = {}
        self.serpapi_calls = 0

    def _get(self, params: dict, sample: str) -> dict:
        if not self.live:
            return json.loads((SAMPLES / sample).read_text())
        self.serpapi_calls += 1
        r = httpx.get(URL, params=params | {"api_key": os.environ["SERPAPI_API_KEY"]}, timeout=90)
        r.raise_for_status()
        return r.json()

    def search(self, origin: str, destination: str, date: str) -> list[FlightOption]:
        self._params = {"engine": "google_flights", "type": "2", "departure_id": origin,
                        "arrival_id": destination, "outbound_date": date,
                        "currency": "USD", "hl": "en", "adults": "1"}
        d = self._get(self._params, "search_lax_mad.json")
        out = []
        for i, o in enumerate((d.get("best_flights") or []) + (d.get("other_flights") or [])):
            if o.get("price") is None:
                continue
            fl = o.get("flights", [])
            opt = FlightOption(
                option_id=f"F{i + 1}", price_usd=float(o["price"]),
                carriers=sorted({f.get("airline", "") for f in fl}),
                flight_numbers=[f.get("flight_number", "") for f in fl],
                stops=max(len(fl) - 1, 0), duration_min=int(o.get("total_duration") or 0),
                departs=(fl[0].get("departure_airport") or {}).get("time", "") if fl else "",
                arrives=(fl[-1].get("arrival_airport") or {}).get("time", "") if fl else "")
            self.options[opt.option_id] = opt
            if o.get("booking_token"):
                self._tokens[opt.option_id] = o["booking_token"]
            out.append(opt)
        self.price_insights = d.get("price_insights") or {}
        return out

    def seller_prices(self, option_id: str) -> list[SellerOffer]:
        tok = self._tokens.get(option_id)
        if not tok:
            return []
        d = self._get(self._params | {"booking_token": tok}, "sellers_lax_mad.json")
        self.links[option_id] = (d.get("search_metadata") or {}).get("google_flights_url", "")
        offers = []
        for bo in d.get("booking_options") or []:
            t = bo.get("together") or {}
            if t.get("price") is None:
                continue
            offers.append(SellerOffer(seller=t.get("book_with", ""), price_usd=float(t["price"]),
                                      airline_direct=bool(t.get("airline")),
                                      baggage=t.get("baggage_prices") or []))
        self.sellers[option_id] = offers
        return offers

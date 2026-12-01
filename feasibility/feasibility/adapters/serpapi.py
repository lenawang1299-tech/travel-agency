"""SerpApi Google Flights adapter (source A2, method M0).

Written from SerpApi's public documentation; NOT yet run against a live account.
Confirm parameter names and response shape on the first real call.

Known limit: Google Flights results carry little baggage detail, so
checked_bag_status stays "unknown" unless the response says otherwise.
For return trips the first response lists outbound options with the round-trip price;
return-leg details need a second call with the departure token (not done here).
"""
from __future__ import annotations

import json
import os
import time

import httpx

from .. import log
from ..contract import AttemptResult, Offer, Outcome, QuoteRequest, Segment

URL = "https://serpapi.com/search.json"
TYPE = {"return": "1", "one_way": "2", "multi_city": "3"}


def build_params(q: QuoteRequest) -> dict:
    p = {"engine": "google_flights", "type": TYPE[q.type], "adults": str(q.adults),
         "currency": q.currency, "hl": "en", "travel_class": "1"}
    if q.type == "multi_city":
        p["multi_city_json"] = json.dumps(
            [{"departure_id": s.origin, "arrival_id": s.destination, "date": s.date} for s in q.slices])
    else:
        p |= {"departure_id": q.slices[0].origin, "arrival_id": q.slices[0].destination,
              "outbound_date": q.slices[0].date}
        if q.type == "return":
            p["return_date"] = q.slices[1].date
    return p


def parse_offers(payload: dict, q: QuoteRequest, source_id: str = "A2") -> list[Offer]:
    offers = []
    for o in (payload.get("best_flights") or []) + (payload.get("other_flights") or []):
        if o.get("price") is None:
            continue
        segs = [Segment(
            origin=(f.get("departure_airport") or {}).get("id", ""),
            destination=(f.get("arrival_airport") or {}).get("id", ""),
            departs_local=(f.get("departure_airport") or {}).get("time", ""),
            arrives_local=(f.get("arrival_airport") or {}).get("time", ""),
            carrier=f.get("airline", ""),
            flight_number=f.get("flight_number", ""),
        ) for f in o.get("flights", [])]
        offers.append(Offer(
            source_id=source_id, total=str(o["price"]), currency=q.currency, segments=segs,
            passengers=q.adults, checked_bag_status="unknown",
            offer_ref=o.get("booking_token") or o.get("departure_token"),
            retrieved_at_utc=log.now_utc(),
        ))
    return offers


def search(q: QuoteRequest) -> AttemptResult:
    key = os.environ.get("SERPAPI_API_KEY")
    if not key:
        return AttemptResult(Outcome.ERROR, notes="SERPAPI_API_KEY not set")
    if q.type not in TYPE:
        return AttemptResult(Outcome.UNSUPPORTED, notes="flights only")
    t = time.time()
    try:
        r = httpx.get(URL, params=build_params(q) | {"api_key": key}, timeout=q.timeout_s)
    except httpx.TimeoutException:
        return AttemptResult(Outcome.TIMEOUT, latency_s=time.time() - t)
    except httpx.HTTPError as e:
        return AttemptResult(Outcome.ERROR, latency_s=time.time() - t, notes=type(e).__name__)
    res = AttemptResult(Outcome.ERROR, http_status=r.status_code, latency_s=time.time() - t)
    res.evidence_path = log.save_evidence("A2", q.query_id, "M0", r.text, "json")
    if r.status_code == 429:
        res.outcome = Outcome.RATE_LIMITED
        return res
    if r.status_code in (401, 403):
        res.outcome, res.notes = Outcome.BLOCKED, "auth rejected"
        return res
    try:
        data = r.json()
    except ValueError:
        res.notes = "non-JSON response"
        return res
    err = str(data.get("error", ""))
    res.offers = parse_offers(data, q)
    if res.offers:
        res.outcome = Outcome.SUCCESS
    elif "hasn't returned any results" in err:
        res.outcome, res.notes = Outcome.NO_OFFERS, err[:120]
    elif err:
        res.notes = err[:200]
    else:
        res.outcome = Outcome.NO_OFFERS
    if q.type == "return":
        res.notes = (res.notes + " outbound list only; price is round-trip total").strip()
    return res


def _bag_status(baggage: list[str]) -> str:
    """'1st checked bag free' -> included; '1st checked bag: 55' -> not_included."""
    for b in baggage or []:
        t = b.lower()
        if "checked bag" in t:
            return "included" if "free" in t or "included" in t else "not_included"
    return "unknown"


def parse_booking_options(payload: dict, q: QuoteRequest, source_id: str = "A2") -> list[Offer]:
    """One Offer per seller of the same itinerary (Google's booking options)."""
    segs = [Segment(
        origin=(f.get("departure_airport") or {}).get("id", ""),
        destination=(f.get("arrival_airport") or {}).get("id", ""),
        departs_local=(f.get("departure_airport") or {}).get("time", ""),
        arrives_local=(f.get("arrival_airport") or {}).get("time", ""),
        carrier=f.get("airline", ""),
        flight_number=f.get("flight_number", ""),
    ) for sf in payload.get("selected_flights") or [] for f in sf.get("flights", [])]
    offers = []
    for bo in payload.get("booking_options") or []:
        t = bo.get("together") or bo.get("departing") or {}
        if t.get("price") is None:
            continue
        bags = t.get("baggage_prices") or []
        offers.append(Offer(
            source_id=source_id, total=str(t["price"]), currency=q.currency, segments=segs,
            passengers=q.adults, checked_bag_status=_bag_status(bags),
            # fare_name and features (change/refund rules, seat) appear when the airline sells directly
            conditions={"seller": t.get("book_with", ""), "baggage": bags,
                        "airline_direct": bool(t.get("airline")),
                        "fare_name": t.get("option_title", ""), "features": t.get("extensions") or []},
            retrieved_at_utc=log.now_utc(),
        ))
    return offers


def booking_options(q: QuoteRequest, booking_token: str) -> AttemptResult:
    """Second call: the same itinerary's price from each seller, with bag fees.

    Works for one-way searches. Return trips need a departure_token call first (not done here).
    """
    key = os.environ.get("SERPAPI_API_KEY")
    if not key:
        return AttemptResult(Outcome.ERROR, notes="SERPAPI_API_KEY not set")
    t = time.time()
    try:
        r = httpx.get(URL, params=build_params(q) | {"booking_token": booking_token, "api_key": key},
                      timeout=q.timeout_s)
    except httpx.TimeoutException:
        return AttemptResult(Outcome.TIMEOUT, latency_s=time.time() - t)
    except httpx.HTTPError as e:
        return AttemptResult(Outcome.ERROR, latency_s=time.time() - t, notes=type(e).__name__)
    res = AttemptResult(Outcome.ERROR, http_status=r.status_code, latency_s=time.time() - t)
    res.evidence_path = log.save_evidence("A2", q.query_id, "M0booking", r.text, "json")
    try:
        data = r.json()
    except ValueError:
        res.notes = "non-JSON response"
        return res
    res.offers = parse_booking_options(data, q)
    if res.offers:
        res.outcome = Outcome.SUCCESS
        sellers = sorted({o.conditions["seller"] for o in res.offers})
        prices = sorted(float(o.total) for o in res.offers)
        res.notes = f"{len(sellers)} sellers, ${prices[0]:.0f} to ${prices[-1]:.0f}: " + ", ".join(sellers[:8])
    else:
        res.outcome = Outcome.NO_OFFERS
        res.notes = str(data.get("error", ""))[:200]
    return res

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

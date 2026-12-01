"""Duffel adapter (source A1, method M0).

Written from Duffel's public API reference; NOT yet run against a live account.
Confirm the request and response shapes on the first real call.
"""
from __future__ import annotations

import json
import os
import time

import httpx

from .. import log
from ..contract import AttemptResult, Offer, Outcome, QuoteRequest, Segment

URL = "https://api.duffel.com/air/offer_requests"
COST_PER_SEARCH_USD = 0.005  # excess-search fee; applies to every search with no bookings


def build_body(q: QuoteRequest) -> dict:
    return {
        "data": {
            "slices": [
                {"origin": s.origin, "destination": s.destination, "departure_date": s.date}
                for s in q.slices
            ],
            "passengers": [{"type": "adult"} for _ in range(q.adults)],
            "cabin_class": q.cabin,
        }
    }


def parse_offers(payload: dict, q: QuoteRequest, source_id: str = "A1") -> list[Offer]:
    offers = []
    for o in (payload.get("data") or {}).get("offers") or []:
        segs, bags = [], []
        for sl in o.get("slices", []):
            for sg in sl.get("segments", []):
                mc = sg.get("marketing_carrier") or {}
                segs.append(Segment(
                    origin=(sg.get("origin") or {}).get("iata_code", ""),
                    destination=(sg.get("destination") or {}).get("iata_code", ""),
                    departs_local=sg.get("departing_at", ""),
                    arrives_local=sg.get("arriving_at", ""),
                    carrier=mc.get("iata_code", ""),
                    flight_number=str(sg.get("marketing_carrier_flight_number", "")),
                    origin_tz=(sg.get("origin") or {}).get("time_zone"),
                    destination_tz=(sg.get("destination") or {}).get("time_zone"),
                ))
                for p in sg.get("passengers", []):
                    bags.append(sum(b.get("quantity", 0) for b in p.get("baggages", []) if b.get("type") == "checked"))
        # A bag counts as included only if every segment includes one.
        bag = "unknown" if not bags else ("included" if min(bags) >= 1 else "not_included")
        offers.append(Offer(
            source_id=source_id,
            total=str(o.get("total_amount", "")),
            currency=o.get("total_currency", ""),
            taxes=o.get("tax_amount"),
            segments=segs,
            passengers=len(o.get("passengers", [])) or q.adults,
            checked_bag_status=bag,
            conditions=o.get("conditions") or {},
            offer_ref=o.get("id"),
            retrieved_at_utc=log.now_utc(),
        ))
    return offers


def search(q: QuoteRequest) -> AttemptResult:
    token = os.environ.get("DUFFEL_API_TOKEN")
    if not token:
        return AttemptResult(Outcome.ERROR, notes="DUFFEL_API_TOKEN not set")
    if q.type == "rail":
        return AttemptResult(Outcome.UNSUPPORTED, notes="flights only")
    t = time.time()
    try:
        r = httpx.post(
            URL,
            params={"return_offers": "true"},
            headers={"Authorization": f"Bearer {token}", "Duffel-Version": "v2", "Accept": "application/json"},
            json=build_body(q),
            timeout=q.timeout_s,
        )
    except httpx.TimeoutException:
        return AttemptResult(Outcome.TIMEOUT, latency_s=time.time() - t)
    except httpx.HTTPError as e:
        return AttemptResult(Outcome.ERROR, latency_s=time.time() - t, notes=type(e).__name__)
    res = AttemptResult(Outcome.ERROR, http_status=r.status_code, latency_s=time.time() - t)
    res.evidence_path = log.save_evidence("A1", q.query_id, "M0", r.text, "json")
    if r.status_code == 429:
        res.outcome = Outcome.RATE_LIMITED
    elif r.status_code in (401, 403):
        res.outcome, res.notes = Outcome.BLOCKED, "auth rejected"
    elif r.status_code >= 400:
        res.notes = r.text[:200]
    else:
        live = token.startswith("duffel_live_")
        res.offers = parse_offers(r.json(), q)
        res.outcome = Outcome.SUCCESS if res.offers else Outcome.NO_OFFERS
        res.cost_usd = COST_PER_SEARCH_USD if live else 0.0
        res.notes = "live" if live else "TEST MODE: not real fares, never count toward the gate"
    return res

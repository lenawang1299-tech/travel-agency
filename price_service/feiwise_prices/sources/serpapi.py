"""Flight prices from Google Flights through SerpApi (engine=google_flights).

How Google Flights answers, step by step (each step is one paid search):
  1. Search: a list of options for the first leg, each with a price for the WHOLE trip.
     One-way options carry a `booking_token`; return and multi-city options carry a
     `departure_token` for choosing the next leg.
  2. (return / multi-city) Each `departure_token` call lists options for the next leg,
     until the last leg's options carry a `booking_token`.
  3. Booking options: the `booking_token` call lists every seller (airlines and agencies)
     for that exact itinerary, with prices, bag fees and, for airlines, fare types.

To keep searches down, only the cheapest options are followed to a complete itinerary
(`sellers_for_top`), choosing the cheapest option at each later leg.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Callable, Optional

import httpx

from .. import airports
from ..limits import LimitReached, QuotaGuard
from ..models import Itinerary, PriceInsights, Segment, Seller, SourceReport, Status, TripRequest

URL = "https://serpapi.com/search.json"
SOURCE = "serpapi_google_flights"
TYPE = {"return": "1", "one_way": "2", "multi_city": "3"}
CLASS = {"economy": "1", "premium_economy": "2", "business": "3", "first": "4"}
STOPS = {None: "0", 0: "1", 1: "2", 2: "3"}  # SerpApi: 0 any, 1 nonstop, 2 <=1 stop, 3 <=2 stops


@dataclass
class Reply:
    status: Status
    data: Optional[dict] = None
    note: str = ""


Fetcher = Callable[[dict], Reply]


def money(v) -> Optional[str]:
    try:
        return str(Decimal(str(v)).quantize(Decimal("0.01")))
    except (InvalidOperation, ValueError, TypeError):
        return None


def live_fetcher(api_key: str, timeout_s: float = 60.0) -> Fetcher:
    def fetch(params: dict) -> Reply:
        try:
            r = httpx.get(URL, params=params | {"api_key": api_key}, timeout=timeout_s)
        except httpx.TimeoutException:
            return Reply(Status.TIMEOUT, note="SerpApi did not answer in time")
        except httpx.HTTPError as e:
            return Reply(Status.ERROR, note=f"network error: {type(e).__name__}")
        try:
            data = r.json()
        except ValueError:
            data = None
        err = str((data or {}).get("error", ""))
        if r.status_code == 429 or "run out of searches" in err.lower():
            return Reply(Status.RATE_LIMITED, data, err[:200] or "SerpApi rate limit")
        if r.status_code in (401, 403):
            return Reply(Status.BLOCKED, data, err[:200] or "SerpApi rejected the API key")
        if data is None:
            return Reply(Status.ERROR, note=f"HTTP {r.status_code}, not JSON")
        if "hasn't returned any results" in err or "no results" in err.lower():
            return Reply(Status.NO_OFFERS, data, err[:200])
        if err:
            return Reply(Status.ERROR, data, err[:200])
        return Reply(Status.SUCCESS, data)

    return fetch


def account(api_key: str) -> dict:
    """SerpApi's own count of searches used this month, across every tool sharing the key (free call)."""
    try:
        d = httpx.get("https://serpapi.com/account.json", params={"api_key": api_key}, timeout=20).json()
    except (httpx.HTTPError, ValueError) as e:
        return {"error": type(e).__name__}
    return {k: d.get(k) for k in ("plan_name", "searches_per_month", "this_month_usage", "plan_searches_left")}


def base_params(t: TripRequest) -> dict:
    p = {"engine": "google_flights", "type": TYPE[t.trip_type], "adults": str(t.adults),
         "currency": t.currency, "hl": "en", "gl": "us", "travel_class": CLASS[t.cabin],
         "stops": STOPS[t.max_stops]}
    if t.trip_type == "multi_city":
        p["multi_city_json"] = json.dumps(
            [{"departure_id": l.from_, "arrival_id": l.to, "date": l.date.isoformat()} for l in t.legs])
    else:
        p |= {"departure_id": t.legs[0].from_, "arrival_id": t.legs[0].to,
              "outbound_date": t.legs[0].date.isoformat()}
        if t.trip_type == "return":
            p["return_date"] = t.legs[1].date.isoformat()
    return p


# ------------------------------------------------------------------ parsing


def _segments(option: dict) -> list[Segment]:
    out = []
    for f in option.get("flights") or []:
        dep, arr = f.get("departure_airport") or {}, f.get("arrival_airport") or {}
        out.append(Segment(origin=dep.get("id", ""), destination=arr.get("id", ""),
                           departs_local=dep.get("time", ""), arrives_local=arr.get("time", ""),
                           carrier=f.get("airline", ""), flight_number=f.get("flight_number", ""),
                           duration_min=f.get("duration"), overnight=bool(f.get("overnight")),
                           departs_utc=airports.to_utc(dep.get("time", ""), dep.get("id", "")),
                           arrives_utc=airports.to_utc(arr.get("time", ""), arr.get("id", ""))))
    return out


@dataclass
class Option:
    """One row of a Google Flights list: the flights for the current leg and the trip price."""

    price: Optional[str]
    segments: list[Segment]
    duration_min: Optional[int]
    booking_token: Optional[str] = None
    departure_token: Optional[str] = None


def parse_options(data: dict) -> list[Option]:
    out = []
    for o in (data.get("best_flights") or []) + (data.get("other_flights") or []):
        out.append(Option(price=money(o.get("price")) if o.get("price") is not None else None,
                          segments=_segments(o), duration_min=o.get("total_duration"),
                          booking_token=o.get("booking_token"), departure_token=o.get("departure_token")))
    return out


def parse_insights(data: dict) -> Optional[PriceInsights]:
    pi = data.get("price_insights") or {}
    if not pi:
        return None
    rng = pi.get("typical_price_range") or [None, None]
    return PriceInsights(lowest_price=money(pi.get("lowest_price")), price_level=pi.get("price_level"),
                         typical_low=money(rng[0]) if rng[0] is not None else None,
                         typical_high=money(rng[1]) if len(rng) > 1 and rng[1] is not None else None)


def bag_status(baggage: list[str]) -> tuple[str, Optional[str]]:
    """('1st checked bag free') -> included; ('1st checked bag: 55') -> fee, '55.00'."""
    for b in baggage or []:
        t = b.lower()
        if "checked bag" not in t:
            continue
        if "free" in t or "included" in t:
            return "included", None
        m = re.search(r"checked bag[^0-9]*?([0-9]+(?:\.[0-9]+)?)", t)
        return "fee", money(m.group(1)) if m else None
    return "unknown", None


def parse_sellers(data: dict, trip: TripRequest, link_maker: Callable[[str, str, str], str]) -> list[Seller]:
    """One Seller per ticket offered. Separate-ticket offers produce one Seller per part."""
    sellers = []
    for bo in data.get("booking_options") or []:
        parts = [(k, v) for k, v in bo.items() if isinstance(v, dict) and v.get("price") is not None]
        for key, t in parts:
            covers = "whole_trip" if key == "together" else key
            bags = t.get("baggage_prices") or []
            status, fee = bag_status(bags)
            price = money(t["price"])
            with_bags = None
            if trip.trip_type == "one_way" and covers == "whole_trip":
                if trip.checked_bags == 0 or status == "included":
                    with_bags = price
                elif fee is not None:
                    with_bags = money(Decimal(price) + Decimal(fee) * trip.checked_bags * trip.adults)
            req = t.get("booking_request") or None
            link = None
            if req and req.get("url"):
                link = link_maker(req["url"], req.get("post_data", ""), t.get("book_with", ""))
            sellers.append(Seller(
                name=t.get("book_with", "") or "unknown", price=price, currency=trip.currency, covers=covers,
                airline_direct=bool(t.get("airline")), fare_name=t.get("option_title", "") or "",
                fare_features=t.get("extensions") or [], baggage=bags, checked_bag=status,
                checked_bag_fee=fee, price_with_bags=with_bags, link=link, booking_request=req))
    return sorted(sellers, key=lambda s: (s.covers != "whole_trip", Decimal(s.price)))


def itinerary_key(segments: list[Segment]) -> str:
    return "|".join(f"{s.flight_number.replace(' ', '')}@{s.departs_local[:10]}" for s in segments)


# ------------------------------------------------------------------ search


@dataclass
class _Run:
    trip: TripRequest
    fetch: Fetcher
    quota: QuotaGuard
    max_calls: int
    calls: int = 0
    worst: Optional[Reply] = None
    notes: list[str] = field(default_factory=list)

    def call(self, params: dict) -> Reply:
        if self.calls >= self.max_calls:
            return Reply(Status.RATE_LIMITED, note=f"per-request limit of {self.max_calls} searches reached")
        try:
            self.quota.acquire()
        except LimitReached as e:
            return Reply(Status.RATE_LIMITED, note=str(e))
        self.calls += 1
        rep = self.fetch(params)
        if rep.status not in (Status.SUCCESS, Status.NO_OFFERS):
            self.worst = rep
        return rep


def search(trip: TripRequest, fetch: Fetcher, quota: QuotaGuard, max_calls: int,
           link_maker: Callable[[str, str, str], str]) -> tuple[list[Itinerary], SourceReport, dict]:
    """Returns (itineraries cheapest first, source report, extras {insights, google_flights_url, notes})."""
    run = _Run(trip, fetch, quota, max_calls)
    params = base_params(trip)
    first = run.call(params)
    extras = {"insights": None, "google_flights_url": None, "notes": run.notes}
    if first.status is not Status.SUCCESS:
        return [], SourceReport(source=SOURCE, status=first.status, calls=run.calls, note=first.note), extras
    extras["insights"] = parse_insights(first.data)
    extras["google_flights_url"] = (first.data.get("search_metadata") or {}).get("google_flights_url")
    options = sorted((o for o in parse_options(first.data) if o.price is not None), key=lambda o: Decimal(o.price))
    if not options:
        return [], SourceReport(source=SOURCE, status=Status.NO_OFFERS, calls=run.calls), extras

    n_legs = len(trip.legs) if trip.trip_type != "one_way" else 1
    follow = max(trip.sellers_for_top, 1) if n_legs > 1 else 0
    built: list[tuple[Itinerary, Optional[str]]] = []   # (itinerary, booking_token)
    for i, opt in enumerate(options):
        if n_legs == 1:
            built.append((_itin(trip, opt.price, [opt.segments], True, opt.duration_min), opt.booking_token))
            continue
        legs, cur = [opt.segments], opt
        if i < follow:
            while len(legs) < n_legs and cur.departure_token:
                rep = run.call(params | {"departure_token": cur.departure_token})
                nxt = sorted((o for o in parse_options(rep.data or {}) if o.price is not None),
                             key=lambda o: Decimal(o.price)) if rep.status is Status.SUCCESS else []
                if not nxt:
                    run.notes.append(f"could not choose leg {len(legs) + 1} after option {i + 1}: "
                                     f"{rep.note or rep.status.value}")
                    break
                cur = nxt[0]
                legs.append(cur.segments)
        if len(legs) == n_legs and cur.booking_token:
            built.append((_itin(trip, cur.price, legs, True, None), cur.booking_token))
        else:
            built.append((_itin(trip, opt.price, [opt.segments], False, opt.duration_min), None))
    built.sort(key=lambda b: (not b[0].complete, Decimal(b[0].total)))

    # Seller lists for the cheapest complete itineraries.
    n_sellers = trip.sellers_for_top if trip.with_sellers else 0
    for it, token in [b for b in built if b[0].complete and b[1]][:n_sellers]:
        rep = run.call(params | {"booking_token": token})
        if rep.status is not Status.SUCCESS:
            run.notes.append(f"seller list for {it.key} not available: {rep.note or rep.status.value}")
            continue
        apply_sellers(it, rep.data, trip, link_maker, run.notes)
    for it, token in built:
        it.booking_token = token
    itins = [b[0] for b in built]
    itins.sort(key=lambda it: (not it.complete, Decimal(it.total)))
    for n, it in enumerate(itins, 1):
        it.id = f"I{n}"

    status = Status.SUCCESS if itins else Status.NO_OFFERS
    note = "; ".join(run.notes)
    if run.worst and run.worst.status is Status.RATE_LIMITED:
        note = (note + "; " if note else "") + run.worst.note
    return itins, SourceReport(source=SOURCE, status=status, calls=run.calls, note=note), extras


def apply_sellers(it: Itinerary, data: dict, trip: TripRequest, link_maker: Callable[[str, str, str], str],
                  notes: list[str]) -> None:
    """Fill an itinerary's seller list from a booking_token reply and update its total and bag facts."""
    it.sellers = parse_sellers(data, trip, link_maker)
    it.sellers_checked = True
    it.google_flights_url = (data.get("search_metadata") or {}).get("google_flights_url") or it.google_flights_url
    whole = [s for s in it.sellers if s.covers == "whole_trip"]
    parts = _cheapest_per_part([s for s in it.sellers if s.covers != "whole_trip"])
    if whole:
        it.checked_bag = whole[0].checked_bag
        it.total = whole[0].price
        with_bags = [Decimal(s.price_with_bags) for s in whole if s.price_with_bags]
        it.total_with_bags = money(min(with_bags)) if with_bags else None
    if parts and len(parts) > 1:
        split = money(sum(Decimal(s.price) for s in parts))
        if not whole or Decimal(split) < Decimal(it.total):
            it.total, it.separate_tickets = split, True
            notes.append(f"{it.key}: cheapest as separate tickets ({split}); a missed connection is not protected")


def sellers_for_token(trip: TripRequest, token: str, fetch: Fetcher, quota: QuotaGuard,
                      link_maker: Callable[[str, str, str], str], it: Optional[Itinerary] = None
                      ) -> tuple[Optional[Itinerary], SourceReport]:
    """One seller-list call for a booking_token. Updates `it` in place when given (1 search)."""
    run = _Run(trip, fetch, quota, 1)
    rep = run.call(base_params(trip) | {"booking_token": token})
    if rep.status is not Status.SUCCESS:
        return it, SourceReport(source=SOURCE, status=rep.status, calls=run.calls, note=rep.note)
    if it is None:
        sel = rep.data.get("selected_flights") or []
        segs = [s for f in sel for s in _segments(f)]
        it = _itin(trip, "0.00", [segs], True, None)
        it.id, it.booking_token = "S1", token
    apply_sellers(it, rep.data, trip, link_maker, run.notes)
    if not it.sellers:
        return it, SourceReport(source=SOURCE, status=Status.NO_OFFERS, calls=run.calls, note="no sellers listed")
    if Decimal(it.total) == 0:
        it.total = it.sellers[0].price
    return it, SourceReport(source=SOURCE, status=Status.SUCCESS, calls=run.calls, note="; ".join(run.notes))


def _cheapest_per_part(sellers: list[Seller]) -> list[Seller]:
    best: dict[str, Seller] = {}
    for s in sellers:
        if s.covers not in best or Decimal(s.price) < Decimal(best[s.covers].price):
            best[s.covers] = s
    return list(best.values())


def _itin(trip: TripRequest, price: str, legs: list[list[Segment]], complete: bool,
          duration: Optional[int]) -> Itinerary:
    segs = [s for leg in legs for s in leg]
    idx, k = [], 0
    for leg in legs:
        idx.append(list(range(k, k + len(leg))))
        k += len(leg)
    return Itinerary(
        id="", key=itinerary_key(segs), total=price, currency=trip.currency,
        price_scope="whole_trip" if complete else "whole_trip_from", complete=complete,
        segments=segs, legs=idx, stops=sum(max(len(l) - 1, 0) for l in legs), duration_min=duration,
        carriers=sorted({s.carrier for s in segs if s.carrier}))


def link_id(url: str, post_data: str) -> str:
    return hashlib.sha256(f"{url}\n{post_data}".encode()).hexdigest()[:20]

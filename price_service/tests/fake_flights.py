"""A route-aware stand-in for SerpApi's Google Flights answers, so the comparison can be tested
offline on made-up routes (the saved real samples only cover LAX to Madrid).

Prices and flights here are invented for tests. Each option's booking token encodes the
seller price and bag text, so a seller lookup returns matching data.
"""
from __future__ import annotations

import json

from feiwise_prices.models import Status
from feiwise_prices.sources.serpapi import Reply


def seg(frm, to, dep, arr, airline="Test Air", num="TA 1", dur=300):
    return {"departure_airport": {"id": frm, "time": dep}, "arrival_airport": {"id": to, "time": arr},
            "airline": airline, "flight_number": num, "duration": dur}


def opt(price, *segs, bag="1st checked bag free", seller=None):
    token = json.dumps({"price": price, "bag": bag, "seller": seller or segs[0]["airline"], "segs": list(segs)})
    return {"price": price, "flights": list(segs), "total_duration": sum(s["duration"] for s in segs),
            "booking_token": token}


D1, D2 = "2027-02-10", "2027-02-11"

# (departure_id, arrival_id, date, max stops param) -> options. stops "0" = any, "1" = nonstop only.
ROUTES = {
    ("LAX", "MAD", D1): [
        opt(900, seg("LAX", "MAD", f"{D1} 15:00", f"{D2} 11:00", "Iberia", "IB 352", 680)),
        opt(700, seg("LAX", "LHR", f"{D1} 17:00", f"{D2} 11:20", "British Airways", "BA 268", 620),
            seg("LHR", "MAD", f"{D2} 13:00", f"{D2} 16:20", "British Airways", "BA 460", 140),
            bag="1st checked bag: 75"),
    ],
    ("LAX", "JFK,EWR,BOS,IAD", D1): [
        opt(120, seg("LAX", "JFK", f"{D1} 06:00", f"{D1} 14:30", "JetBlue", "B6 24", 330), bag="1st checked bag: 40"),
        opt(150, seg("LAX", "BOS", f"{D1} 07:00", f"{D1} 15:30", "Delta", "DL 900", 330)),
    ],
    ("JFK,EWR,BOS,IAD", "MAD", D1): [
        opt(280, seg("JFK", "MAD", f"{D1} 19:30", f"{D2} 08:45", "Iberia", "IB 6252", 435)),
        opt(260, seg("BOS", "MAD", f"{D1} 16:30", f"{D2} 05:40", "Iberia", "IB 6166", 430)),   # 60 min gap: too short
    ],
    ("LAX", "LHR,DUB,LIS,CDG", D1): [
        opt(450, seg("LAX", "DUB", f"{D1} 20:25", f"{D2} 14:40", "Aer Lingus", "EI 146", 615)),
    ],
    ("LHR,DUB,LIS,CDG", "MAD", D2): [
        opt(60, seg("DUB", "MAD", f"{D2} 19:00", f"{D2} 22:45", "Ryanair Test", "FR 7311", 165)),
    ],
    ("LAX", "JFK", D1): [
        opt(110, seg("LAX", "JFK", f"{D1} 08:00", f"{D1} 16:30", "Alaska", "AS 26", 330)),
        opt(120, seg("LAX", "JFK", f"{D1} 06:00", f"{D1} 14:30", "JetBlue", "B6 24", 330), bag="1st checked bag: 40"),
    ],
    ("JFK", "MAD", D1): [
        opt(280, seg("JFK", "MAD", f"{D1} 19:30", f"{D2} 08:45", "Iberia", "IB 6252", 435)),
    ],
    ("LAX", "DUB", D1): [
        opt(450, seg("LAX", "DUB", f"{D1} 20:25", f"{D2} 14:40", "Aer Lingus", "EI 146", 615)),
    ],
    ("DUB", "MAD", D2): [
        opt(60, seg("DUB", "MAD", f"{D2} 19:00", f"{D2} 22:45", "Ryanair Test", "FR 7311", 165)),
    ],
}


class FakeFlights:
    """Callable fetcher. `scale` multiplies prices on one route (to make combos win or lose)."""

    def __init__(self, routes=None):
        self.routes = routes or ROUTES
        self.calls: list[dict] = []
        self.scale: dict[tuple, float] = {}

    def __call__(self, params: dict) -> Reply:
        self.calls.append(params)
        if "booking_token" in params:
            t = json.loads(params["booking_token"])
            return Reply(Status.SUCCESS, {
                "search_metadata": {"google_flights_url": "https://www.google.com/travel/flights?test=1"},
                "selected_flights": [{"flights": t["segs"]}],
                "booking_options": [{"together": {
                    "book_with": t["seller"], "price": t["price"], "airline": True, "baggage_prices": [t["bag"]],
                    "booking_request": {"url": "https://www.google.com/travel/clk/f", "post_data": "u=test"}}}]})
        key = (params["departure_id"], params["arrival_id"], params["outbound_date"])
        opts = [dict(o) for o in self.routes.get(key, [])]
        f = self.scale.get(key, 1.0)
        for o in opts:
            o["price"] = round(o["price"] * f)
            t = json.loads(o["booking_token"])
            t["price"] = o["price"]
            o["booking_token"] = json.dumps(t)
        if params.get("stops") == "1":
            opts = [o for o in opts if len(o["flights"]) == 1]
        if not opts:
            return Reply(Status.NO_OFFERS, {"error": "Google Flights hasn't returned any results for this query."})
        return Reply(Status.SUCCESS, {"best_flights": opts, "search_metadata": {
            "google_flights_url": f"https://www.google.com/travel/flights?q={key[0]}-{key[1]}"}})

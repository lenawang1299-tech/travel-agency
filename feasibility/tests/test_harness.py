"""Offline tests. Sample payloads are hand-written to the documented shapes, not captured from live calls."""
import csv

import pytest

from feasibility import log
from feasibility.adapters import duffel, serpapi
from feasibility.config import load_queries, load_sources
from feasibility.contract import AttemptResult, Challenge, Outcome
from feasibility.detect import bot_vendor, classify
from feasibility.ratelimit import MAX_PER_DAY, Limiter, Refused

REAL_PAGE = "<html><body>" + "<div>LAX to MAD from $512</div>" * 400 + "</body></html>"


@pytest.mark.parametrize("status,body,expected", [
    (200, REAL_PAGE, Challenge.NONE),
    (200, "<html><div class='g-recaptcha'></div>" + "x" * 9000, Challenge.CAPTCHA),
    (200, "<html>Press & Hold to confirm you are a human</html>", Challenge.CAPTCHA),
    (403, "<html><title>Just a moment...</title></html>", Challenge.JS_CHALLENGE),
    (403, "<html>nope</html>", Challenge.ACCESS_DENIED),
    (200, "<html><h1>Access Denied</h1>You don't have permission to access</html>", Challenge.ACCESS_DENIED),
    (200, "<html>Please sign in to continue</html>" + " " * 600, Challenge.LOGIN_WALL),
    (200, "<html></html>", Challenge.EMPTY_SUSPECTED),
    # A long real page that mentions the word "forbidden" is not a block.
    (200, REAL_PAGE + "forbidden items in baggage", Challenge.NONE),
])
def test_classify(status, body, expected):
    assert classify(status, body) is expected


def test_bot_vendor():
    assert bot_vendor({"cf-ray": "abc", "server": "cloudflare"}) == "cloudflare"
    assert bot_vendor({"set-cookie": "_abck=1; datadome=2"}) == "akamai+datadome"
    assert bot_vendor({"server": "nginx"}) == "none_seen"


class Clock:
    def __init__(self): self.t = 1_000_000.0
    def time(self): return self.t
    def sleep(self, s): self.t += s


def test_limiter_gap_quota_and_strikes(tmp_path):
    c = Clock()
    lim = Limiter(tmp_path / "s.json", clock=c.time, sleep=c.sleep)
    lim.acquire("D1")
    t0 = c.t
    lim.acquire("D1")
    assert c.t - t0 == pytest.approx(10.0)  # waited the minimum gap
    for _ in range(MAX_PER_DAY - 2):
        lim.acquire("D1")
    with pytest.raises(Refused):
        lim.acquire("D1")  # daily limit
    lim.acquire("D2")  # other sites unaffected
    lim.record("D2", challenged=True)
    lim.record("D2", challenged=False)  # a clean response resets the count
    lim.record("D2", challenged=True)
    lim.acquire("D2")
    lim.record("D2", challenged=True)  # second in a row: stop for 24 h
    with pytest.raises(Refused):
        lim.acquire("D2")
    # State survives a restart.
    with pytest.raises(Refused):
        Limiter(tmp_path / "s.json", clock=c.time, sleep=c.sleep).acquire("D2")
    c.t += 24 * 3600 + 1
    lim.acquire("D2")


def test_config_excludes_ruled_out_sources(monkeypatch):
    monkeypatch.setenv("ORIGIN_NETWORK", "cloud")
    ids = {s["id"] for s in load_sources()}
    assert {"A1", "A2", "D1", "G1"} <= ids
    assert not ids & {"A3", "A4", "A5", "A6", "A8"}  # unavailable or ruled out by Lena
    qs = {q.query_id: q for q in load_queries()}
    assert len(qs) == 9 and qs["Q3"].checked_bags == 1 and len(qs["Q5"].slices) == 3


def _seg(o, d, bags):
    return {"origin": {"iata_code": o, "time_zone": "America/Los_Angeles"}, "destination": {"iata_code": d},
            "departing_at": "2027-02-10T17:35:00", "arriving_at": "2027-02-11T14:00:00",
            "marketing_carrier": {"iata_code": "IB"}, "marketing_carrier_flight_number": "6170",
            "passengers": [{"baggages": [{"type": "checked", "quantity": bags}, {"type": "carry_on", "quantity": 1}]}]}


def test_duffel_build_and_parse():
    q = load_queries({"Q5"})[0]
    body = duffel.build_body(q)["data"]
    assert [s["origin"] for s in body["slices"]] == ["LAX", "MAD", "LHR"]
    assert body["passengers"] == [{"type": "adult"}] and body["cabin_class"] == "economy"
    payload = {"data": {"offers": [
        {"id": "off_1", "total_amount": "612.40", "total_currency": "USD", "tax_amount": "98.10",
         "passengers": [{}], "slices": [{"segments": [_seg("LAX", "MAD", 1)]}], "conditions": {"refund_before_departure": None}},
        {"id": "off_2", "total_amount": "540.00", "total_currency": "USD", "passengers": [{}],
         "slices": [{"segments": [_seg("LAX", "JFK", 1), _seg("JFK", "MAD", 0)]}]},
    ]}}
    offers = duffel.parse_offers(payload, q)
    assert offers[0].total == "612.40" and offers[0].checked_bag_status == "included"
    assert offers[0].segments[0].flight_number == "6170" and offers[0].segments[0].origin_tz == "America/Los_Angeles"
    assert offers[1].checked_bag_status == "not_included"  # one segment without a bag
    assert AttemptResult(Outcome.SUCCESS, offers=offers).cheapest.offer_ref == "off_2"
    assert duffel.parse_offers({"data": {"offers": []}}, q) == []


def test_serpapi_build_and_parse():
    ret, multi = load_queries({"Q2"})[0], load_queries({"Q5"})[0]
    p = serpapi.build_params(ret)
    assert p["type"] == "1" and p["departure_id"] == "LAX" and p["return_date"] == "2027-02-24"
    assert "api_key" not in p
    assert '"arrival_id": "CDG"' in serpapi.build_params(multi)["multi_city_json"]
    payload = {"best_flights": [{"price": 733, "departure_token": "tok", "flights": [
        {"departure_airport": {"id": "LAX", "time": "2027-02-10 17:35"}, "arrival_airport": {"id": "MAD", "time": "2027-02-11 14:00"},
         "airline": "Iberia", "flight_number": "IB 6170"}]}], "other_flights": [{"flights": []}]}
    offers = serpapi.parse_offers(payload, ret)
    assert len(offers) == 1 and offers[0].total == "733" and offers[0].checked_bag_status == "unknown"


def test_missing_keys_do_not_call_out(monkeypatch):
    monkeypatch.delenv("DUFFEL_API_TOKEN", raising=False)
    monkeypatch.delenv("SERPAPI_API_KEY", raising=False)
    q = load_queries({"Q1"})[0]
    assert duffel.search(q).outcome is Outcome.ERROR
    assert serpapi.search(q).outcome is Outcome.ERROR
    assert duffel.search(load_queries({"Q7"})[0]).outcome is Outcome.ERROR  # no key wins over rail check


def test_log_append(tmp_path, monkeypatch):
    monkeypatch.setenv("ORIGIN_NETWORK", "cloud")
    out = tmp_path / "r.csv"
    log.append("D1", "reach", "M1", AttemptResult(Outcome.BLOCKED, challenge=Challenge.CAPTCHA, http_status=403), path=out)
    log.append("D1", "reach", "M3", AttemptResult(Outcome.SUCCESS, http_status=200), path=out)
    rows = list(csv.DictReader(out.open()))
    assert list(rows[0]) == log.COLUMNS and len(rows) == 2
    assert rows[0]["outcome"] == "blocked" and rows[0]["challenge_type"] == "captcha" and rows[0]["origin_network"] == "cloud"


def test_stage1b_price_count():
    from feasibility.stage1b_search import count_prices
    assert count_prices("Fly from $1,234 or US$ 689; bags $35, $9") == 2


def test_queue_page_is_blocked():
    from feasibility.detect import classify
    from feasibility.contract import Challenge
    body = "# Welcome to ba.com\nWe are experiencing high demand on ba.com at the moment.\nThank you for your patience."
    assert classify(200, body) is Challenge.ACCESS_DENIED


def test_serpapi_booking_options_parse():
    from feasibility.contract import QuoteRequest
    q = QuoteRequest.from_dict({"id": "Q1", "type": "one_way", "slices": [{"from": "LAX", "to": "MAD", "date": "2027-02-10"}]})
    payload = {
        "selected_flights": [{"flights": [{"departure_airport": {"id": "LAX", "time": "2027-02-10 15:00"},
                                           "arrival_airport": {"id": "MAD", "time": "2027-02-11 11:00"},
                                           "airline": "Iberia", "flight_number": "IB 352"}]}],
        "booking_options": [
            {"together": {"book_with": "Aer Lingus", "airline": True, "price": 354,
                          "baggage_prices": ["1 free carry-on", "1st checked bag: 55"]}},
            {"together": {"book_with": "Gotogate", "price": 510,
                          "baggage_prices": ["1 free carry-on", "1st checked bag free"]}},
            {"together": {"book_with": "No price"}},
        ],
    }
    offers = serpapi.parse_booking_options(payload, q)
    assert [o.total for o in offers] == ["354", "510"]
    assert [o.checked_bag_status for o in offers] == ["not_included", "included"]
    assert offers[0].conditions["seller"] == "Aer Lingus" and offers[0].segments[0].carrier == "Iberia"

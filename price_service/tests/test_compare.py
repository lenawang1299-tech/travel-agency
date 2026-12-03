"""Offline tests for comparing every way to travel (/v1/compare), the combo rules (/v1/combos) and
seller lookups (/v1/sellers). Uses made-up routes from fake_flights.py; no keys, no network."""
from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

from fake_flights import D1, ROUTES, FakeFlights, opt, seg
from feiwise_prices import airports, api, checks
from feiwise_prices.models import Status
from test_service import make

TRIP = {"from": "LAX", "to": "MAD", "date": D1}


def svc_with(routes=None, **kw):
    f = FakeFlights(routes)
    svc, _ = make(fetcher=f, **kw)
    return svc, f


def test_combo_wins_and_baseline_is_shown():
    svc, f = svc_with()
    r = svc.compare(TRIP)
    assert r.status is Status.SUCCESS
    assert r.best.kind == "separate_tickets" and r.best.label == "Separate tickets via JFK"
    assert r.best.true_total == "400.00" and r.best.verified and r.best.cost_complete
    assert "separate_tickets" in r.best.flags and r.best.warnings  # D25: always warn
    assert r.baseline.kind == "nonstop" and r.baseline_kind == "nonstop" and r.baseline.true_total == "900.00"
    assert r.saving_vs_baseline == "500.00"
    # every ticket shown has buy links
    for t in r.best.combo.tickets:
        assert t.sellers and t.sellers[0].link.startswith("https://feiwise.test/go/")
    assert [o.true_total for o in r.options] == sorted(o.true_total for o in r.options)
    assert r.work_summary["searches_used"] == len(f.calls) <= 18
    assert len(svc.store.combo_log(r.run_id)) == r.combo_summary["pairs_tried"] > 0


def test_connection_rules_reject_short_gaps():
    svc, _ = svc_with()
    r = svc.compare(TRIP)
    log = svc.store.combo_log(r.run_id)
    # Alaska LAX-JFK lands 16:30, Iberia leaves 19:30: 3 h, but an international second flight needs 4 h (R12)
    short = [e for e in log if e["first"].startswith("AS26") and e["second"].startswith("IB6252")]
    assert short and short[0]["reason"] == "connection_too_short" and short[0]["min_gap"] == 240
    boston = [e for e in log if e["first"].startswith("DL900") and e["second"].startswith("IB6166")]
    assert boston[0]["reason"] == "connection_too_short"


def test_combo_not_shown_when_it_does_not_win_by_the_margin():
    svc, f = svc_with()
    f.scale[("LAX", "MAD", D1)] = 0.6          # one ticket with a stop becomes 420; combo 400 saves only 20
    r = svc.compare(TRIP)
    assert r.best.kind == "one_ticket" and r.best.true_total == "420.00"
    assert all(o.kind != "separate_tickets" for o in r.options)
    assert r.combo_summary["combo_won"] is False and "not at least" in r.combo_summary["why_not"]
    assert r.baseline.true_total == "540.00"


def test_combo_needs_confirmed_bag_fees_to_win():
    routes = copy.deepcopy(ROUTES)
    for key in [("JFK,EWR,BOS,IAD", "MAD", D1), ("JFK", "MAD", D1)]:
        routes[key] = [opt(280, seg("JFK", "MAD", f"{D1} 19:30", "2027-02-11 08:45", "Iberia", "IB 6252", 435),
                           bag="1 free carry-on")]   # no checked-bag fee stated
    svc, _ = svc_with(routes)
    r = svc.compare(TRIP | {"checked_bags": 1})
    # the cheaper JFK combo (bag fee unknown) is passed over for the fully priced Dublin combo
    assert r.best.label == "Separate tickets via DUB" and r.best.true_total == "510.00" and r.best.cost_complete
    assert "entry_rules_check" in r.best.flags and len(r.best.warnings) == 2   # D28: entering Ireland
    # without a bag the JFK combo wins
    svc2, _ = svc_with(routes)
    assert svc2.compare(TRIP).best.kind == "separate_tickets"


def test_bag_fees_are_added_to_the_true_total():
    svc, _ = svc_with()
    r = svc.compare(TRIP | {"checked_bags": 1})
    assert r.best.kind == "separate_tickets" and r.best.combo.ticket_costs == ["160.00", "280.00"]
    one = next(o for o in r.options if o.kind == "one_ticket")
    assert one.true_total == "775.00"   # 700 + 75 bag fee


def test_search_cap_is_never_exceeded():
    svc, f = svc_with()
    r = svc.compare(TRIP | {"max_searches": 5})
    assert len(f.calls) <= 5 and r.work_summary["searches_used"] <= 5
    assert r.best is not None and any("skipped" in n for n in r.notes)


def test_plan_only_spends_nothing():
    svc, f = svc_with()
    r = svc.compare(TRIP | {"plan_only": True})
    assert f.calls == [] and r.plan[-1]["step"] == "total" and r.plan[-1]["max_searches"] <= 18


def test_repeat_within_an_hour_is_free():
    svc, f = svc_with()
    svc.compare(TRIP)
    n = len(f.calls)
    r = svc.compare(TRIP)
    assert len(f.calls) == n and r.work_summary["searches_used"] == 0
    assert r.best.true_total == "400.00"


def test_no_nonstop_uses_cheapest_one_ticket_as_baseline():
    routes = copy.deepcopy(ROUTES)
    routes[("LAX", "MAD", D1)] = routes[("LAX", "MAD", D1)][1:]
    svc, f = svc_with(routes)
    r = svc.compare(TRIP | {"include_combos": False})
    assert r.baseline_kind == "cheapest_one_ticket" and r.baseline.true_total == "700.00"
    assert [s.step for s in r.search_log][:2] == ["one_ticket", "baseline"]
    assert any("no nonstop" in n for n in r.notes)


def test_nearby_dates_and_hubs_from_caller():
    svc, f = svc_with()
    r = svc.compare(TRIP | {"hubs": ["JFK"], "nearby_dates": ["2027-02-12"], "follow_up_hubs": 0})
    queries = [s.query for s in r.search_log]
    assert "LAX to MAD on 2027-02-12" in queries and "LAX to JFK on 2027-02-10" in queries
    assert r.best.label == "Separate tickets via JFK"


def test_failed_main_search_is_not_no_flights():
    svc, f = svc_with()
    svc.fetch = lambda p: __import__("feiwise_prices.sources.serpapi", fromlist=["Reply"]).Reply(
        Status.TIMEOUT, note="simulated")
    r = svc.compare(TRIP | {"include_combos": False})
    assert r.status is Status.TIMEOUT and r.best is None


def test_bad_trip_needs_clarification_before_any_search():
    svc, f = svc_with()
    with pytest.raises(checks.NeedsClarification):
        svc.compare(TRIP | {"date": "2020-01-01"})
    with pytest.raises(checks.NeedsClarification):
        svc.compare(TRIP | {"from": "Los Angeles"})
    assert f.calls == []


def test_sample_mode_runs_without_keys():
    from feiwise_prices.config import Settings
    from feiwise_prices.service import PriceService
    from feiwise_prices.store import Store
    s = Settings(mode="sample", db_path=":memory:")
    svc = PriceService(s, store=Store(":memory:"), page_fetchers={}, sleep=lambda x: None)
    r = svc.compare(TRIP | {"date": "2027-02-10"})
    assert r.sample_data and r.best is not None and r.baseline is not None
    assert r.combo_summary["combo_won"] is False


def test_utc_times_on_segments():
    assert airports.to_utc("2027-02-10 08:30", "LAX") == "2027-02-10T16:30Z"
    assert airports.to_utc("2027-02-11 11:00", "MAD") == "2027-02-11T10:00Z"
    assert airports.to_utc("2027-02-10 08:30", "XXX") is None
    svc, _ = svc_with()
    it = svc.search({"trip_type": "one_way", "legs": [{"from": "LAX", "to": "MAD", "date": D1}],
                     "with_sellers": False}).itineraries[0]
    assert it.segments[0].departs_utc and it.booking_token


def test_default_hubs():
    assert airports.default_hubs(["LAX"], ["MAD"]) == [["JFK", "EWR", "BOS", "IAD"], ["LHR", "DUB", "LIS", "CDG"]]
    assert airports.default_hubs(["JFK"], ["MAD"])[0] == ["BOS", "IAD", "ORD", "MIA"]   # NYC skipped
    assert airports.default_hubs(["ZZZ"], ["MAD"]) == []


def test_api_compare_combos_and_sellers():
    svc, f = svc_with()
    api.set_service(svc)
    c = TestClient(api.app)
    r = c.post("/v1/compare", json=TRIP)
    assert r.status_code == 200 and r.json()["best"]["kind"] == "separate_tickets"
    run_id = r.json()["run_id"]
    assert c.get(f"/v1/combos/log/{run_id}").json()
    assert c.post("/v1/compare", json=TRIP | {"from": "Los Angeles"}).status_code == 422

    one = {"trip_type": "one_way", "with_sellers": False}
    a = c.post("/v1/search", json=one | {"legs": [{"from": "LAX", "to": "JFK", "date": D1}]}).json()["itineraries"]
    b = c.post("/v1/search", json=one | {"legs": [{"from": "JFK", "to": "MAD", "date": D1}]}).json()["itineraries"]
    out = c.post("/v1/combos", json={"first": a, "second": b, "checked_bags": 0}).json()
    assert out["summary"] == {"pairs_tried": 2, "valid": 1, "rejected": {"connection_too_short": 1}}
    assert out["combos"][0]["true_total"] == "400.00"

    n = len(f.calls)
    s = c.post("/v1/sellers", json={"trip": one | {"legs": [{"from": "LAX", "to": "JFK", "date": D1}]},
                                    "booking_token": a[0]["booking_token"]}).json()
    assert s["status"] == "success" and s["itinerary"]["sellers"][0]["link"] and len(f.calls) == n + 1
    api.set_service(None)


def test_sites_and_read_page():
    from feiwise_prices import samples
    svc, _ = svc_with()
    svc.page_fetchers = {"firecrawl": samples.page_fetcher, "crawl4ai": samples.page_fetcher}
    ids = {s["id"] for s in svc.approved_sites("ES")}
    assert {"iberia", "vueling", "secret_flying"} <= ids and "norse" not in ids
    out = svc.read_page("iberia", ["MAD"])
    assert out["report"]["status"] == "success" and out["leads"]
    assert all(l["page_id"] == "iberia" for l in out["leads"])
    assert svc.approved_sites("ES")[0]["last_status"] == "success"
    with pytest.raises(KeyError):
        svc.read_page("https://evil.example")
    api.set_service(svc)
    c = TestClient(api.app)
    assert c.post("/v1/pages/read", json={"site_id": "nope"}).status_code == 404
    assert c.get("/v1/sites?country=GB").status_code == 200
    api.set_service(None)

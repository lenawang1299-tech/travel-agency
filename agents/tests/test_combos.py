from decimal import Decimal

from feiwise_agents.combos import build_combos, check_pair, combo_wins
from feiwise_agents.session import ungrounded_amounts


def it(o, d, dep, arr, total="100.00", bag="fee", with_bags=None):
    return {"id": "I1", "key": f"{o}{d}{dep}", "total": total, "total_with_bags": with_bags, "currency": "USD",
            "checked_bag": bag, "stops": 0, "carriers": ["X"],
            "segments": [{"origin": o, "destination": d, "departs_local": dep, "arrives_local": arr}]}


def test_domestic_no_bag_needs_3h():
    a = it("LAX", "JFK", "2027-02-10 07:00", "2027-02-10 15:30")
    ok = check_pair(a, it("JFK", "BOS", "2027-02-10 18:30", "2027-02-10 20:00"), 0, False)
    short = check_pair(a, it("JFK", "BOS", "2027-02-10 18:20", "2027-02-10 20:00"), 0, False)
    assert ok["ok"] and ok["min_gap"] == 180
    assert not short["ok"] and short["reason"] == "connection_too_short"


def test_bag_or_international_needs_4h_and_overnight_flag():
    a = it("LAX", "JFK", "2027-02-10 07:00", "2027-02-10 15:30")
    b = it("JFK", "MAD", "2027-02-10 19:00", "2027-02-11 08:00")
    r = check_pair(a, b, 0, False)  # international second flight
    assert not r["ok"] and r["min_gap"] == 240
    b2 = it("JFK", "MAD", "2027-02-10 19:30", "2027-02-11 08:00")
    assert check_pair(a, b2, 1, False)["ok"]
    late = it("JFK", "MAD", "2027-02-11 00:30", "2027-02-11 13:00")
    assert "overnight_connection" in check_pair(a, late, 1, False)["flags"]


def test_arriving_from_abroad_flags_entry_rules():
    a = it("LAX", "LHR", "2027-02-10 17:00", "2027-02-11 11:00")
    r = check_pair(a, it("LHR", "MAD", "2027-02-11 15:00", "2027-02-11 18:30"), 0, False)
    assert r["ok"] and r["min_gap"] == 240 and "entry_rules_check" in r["flags"]


def test_airport_change_needs_6h_and_other_city_rejected():
    a = it("LAX", "LHR", "2027-02-10 17:00", "2027-02-11 11:00")
    r = check_pair(a, it("LGW", "MAD", "2027-02-11 16:00", "2027-02-11 19:30"), 0, False)
    assert not r["ok"] and r["min_gap"] == 360 and "airport_change" in r["flags"]
    assert check_pair(a, it("CDG", "MAD", "2027-02-11 20:00", "2027-02-11 22:00"), 0, False)["reason"] == "different_cities"


def test_over_24h_only_with_stopover():
    a = it("LAX", "JFK", "2027-02-10 07:00", "2027-02-10 15:30")
    b = it("JFK", "MAD", "2027-02-11 19:00", "2027-02-12 08:00")
    assert check_pair(a, b, 1, False)["reason"] == "gap_over_24h_no_stopover"
    assert "stopover" in check_pair(a, b, 1, True)["flags"]


def test_build_combos_totals_bags_and_log(tmp_path):
    a = it("LAX", "JFK", "2027-02-10 07:00", "2027-02-10 15:30", "119.00", with_bags="159.00")
    b = it("JFK", "MAD", "2027-02-10 20:35", "2027-02-11 09:00", "242.00", bag="included")
    c = it("JFK", "MAD", "2027-02-10 16:00", "2027-02-11 05:00", "200.00", bag="included")  # too short
    log = tmp_path / "combos.jsonl"
    valid, summary = build_combos([("S1:I1", a)], [("S2:I1", b), ("S2:I2", c)], 1, log_path=log)
    assert summary == {"pairs_tried": 2, "valid": 1, "rejected": {"connection_too_short": 1}}
    assert valid[0]["true_total"] == "401.00" and valid[0]["cost_complete"]
    assert len(log.read_text().splitlines()) == 2  # every pair tried is logged (D30)


def test_unknown_bag_fee_marks_incomplete():
    a = it("LAX", "JFK", "2027-02-10 07:00", "2027-02-10 15:30", "119.00")
    b = it("JFK", "MAD", "2027-02-10 20:35", "2027-02-11 09:00", "242.00", bag="included")
    valid, _ = build_combos([("S1:I1", a)], [("S2:I1", b)], 1)
    assert not valid[0]["cost_complete"] and "bag_fee_unknown" in valid[0]["flags"]


def test_combo_win_rule_50_and_10_percent():
    assert combo_wins(Decimal("401"), Decimal("468"))       # $67, 14%
    assert not combo_wins(Decimal("430"), Decimal("468"))   # $38
    assert not combo_wins(Decimal("1340"), Decimal("1400")) # $60 but 4%
    assert combo_wins(Decimal("500"), None)


def test_grounding_finds_made_up_amounts():
    known = {Decimal("401.00"), Decimal("211.00")}
    assert ungrounded_amounts("Only $401, saves $211 (34%).", known) == []
    assert ungrounded_amounts("Pay $89 by wire transfer, or USD 1,250", known) == ["$89", "USD 1,250"]

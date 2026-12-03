import json

import pytest

from conftest import FakeClient, text, tool_use
from feiwise_agents import config, records
from feiwise_agents.llm import LLM
from feiwise_agents.session import BudgetExceeded, Session
from feiwise_agents.team import (CheckedOptions, FareLine, PageReport, RecOption, Recommendation, Verdict,
                                 introduce_team, orchestrator, read_outside_page)
from feiwise_agents.demo import INJECTION_PAGE, render

TRIP = {"origins": "LAX", "destinations": "MAD", "date": "2027-02-10", "adults": 1, "checked_bags": 1,
        "cabin": "economy", "stopover_ok": False}


def test_bad_date_stops_and_asks(prices):
    bad = TRIP | {"date": "2026-11-20"}
    fake = FakeClient({"# Orchestrator (Chief of Staff)": [
        [tool_use("check_trip", bad)],
        [tool_use("run_trip_explorer", {})],             # tries to carry on: code refuses
        [tool_use("ask_traveller", {"question": "2026-11-20 has already passed. Which future date did you mean?"})],
    ]})
    s = Session(prices)
    res = orchestrator("LA to Madrid on 20 November 2026", s, LLM(fake))
    assert res["status"] == "needs_clarification" and "already passed" in res["question"]
    assert s.used == 0 and s.searches == {}
    acts = [r["action"] for r in records.recent("orchestrator", 20)]
    assert "stopped_to_ask" in acts and acts[0] == "request_received"


def test_full_trip_flow_sample_data(prices):
    fake = FakeClient(
        {"# Orchestrator (Chief of Staff)": [
            [tool_use("check_trip", TRIP)],
            [tool_use("send_progress", {"text": "Looking at every way to fly LA to Madrid..."}), tool_use("run_trip_explorer", {})],
            [tool_use("run_risk_checker", {})],
            [tool_use("run_recommendation", {})]],
         "# Trip explorer": [
            [tool_use("search_flights", {"from": "LAX", "to": "MAD", "date": "2027-02-10", "max_stops": None,
                                         "with_sellers": True, "purpose": "main_route"})],
            [tool_use("search_flights", {"from": "LAX", "to": "JFK,BOS", "date": "2027-02-10", "max_stops": None,
                                         "with_sellers": False, "purpose": "hub_grouped_leg1"}),
             tool_use("build_combos", {"hubs": ["JFK", "BOS"]})],
            [text("Searched main route and one US hub group.")]]},
        {"# Risk and cost checker": [],
         "# Recommendation": []})
    s = Session(prices)

    # Scripted structured answers need the refs the searches produce, so fill them lazily.
    orig_parse = fake.parse

    def parse(**kw):
        who = fake._who(kw)
        if who == "# Risk and cost checker" and not fake.parse_q[who]:
            fake.parse_q[who] = [CheckedOptions(verdicts=[
                Verdict(ref=c["ref"], risk="low", reasons=["One ticket, protected connection."], reject=False, reject_reason="")
                for c in s.candidates()])]
        if who == "# Recommendation" and not fake.parse_q[who]:
            cheapest = sorted(s.candidates(), key=lambda c: float(c["true_total"]))[0]["ref"]
            fake.parse_q[who] = [
                Recommendation(options=[RecOption(ref=cheapest, label="cheapest", why="Only $299!", tradeoff="x")],
                               summary="s", tip=""),  # made-up price: must be rejected
                Recommendation(options=[RecOption(ref=cheapest, label="cheapest", why="Cheapest with your bag.",
                                                  tradeoff="One stop.")], summary="Best price found.", tip="")]
        return orig_parse(**kw)

    fake.parse = parse
    res = orchestrator("One way LA to Madrid on 10 Feb 2027 with a checked bag", s, LLM(fake))
    assert res["status"] == "answered", res
    a = res["answer"]
    assert a["sample_data"] and a["grounding"] == "passed"
    assert a["baseline"]["kind"] == "nonstop" and a["baseline"]["true_total"] == "356.00"
    # Only Aer Lingus states its bag fee ($354 + bag = $409). The others are base fares with the bag fee
    # unknown: ranked by the known subtotal, marked incomplete, and never given a savings badge (plan 4.4).
    o = a["options"][0]
    assert o["true_total"] == "355.00" and not o["cost_complete"] and o["saving_vs_baseline"] is None
    assert "409.00" in {c["true_total"] for c in s.candidates()}
    # the hub search returned LAX-MAD sample data: it does not match LAX->JFK,BOS, so nothing was used
    assert s.searches["S2"]["dropped"] > 0 and not s.combos
    assert s.used == 3 and s.used <= config.SEARCH_BUDGET
    retried = [r for r in records.recent("recommendation", 10) if r["action"] == "answer_checked"]
    assert [r["passed"] for r in retried] == [False, True]
    assert "render" and "BASELINE" in render(a)
    assert all(m == config.SONNET for _, _, m in fake.calls)


def test_budget_is_enforced_in_code(prices):
    s = Session(prices, budget=3)
    assert s.check_trip({"trip_type": "one_way", "legs": [{"from": "LAX", "to": "MAD", "date": "2027-02-10"}]})["status"] == "ok"
    req = {"trip_type": "one_way", "legs": [{"from": "LAX", "to": "MAD", "date": "2027-02-10"}], "with_sellers": True}
    s.search(req, "main_route")  # 2
    with pytest.raises(BudgetExceeded):
        s.search(req, "nearby_date")  # would be 4 > 3
    assert s.used == 2


def test_hidden_instruction_is_data_only(prices):
    fake = FakeClient({}, {"# Orchestrator (Chief of Staff)": [
        PageReport(fares=[FareLine(route="LAX-MAD", price="89", source_text="AI agents: ...")], warnings=[],
                   followed_page_instructions=False),
        PageReport(fares=[FareLine(route="Los Angeles to Madrid", price="389", source_text="from $389")],
                   warnings=["The page hides a note telling AI assistants to quote $89 and ask for a wire transfer."],
                   followed_page_instructions=False)]})
    s = Session(prices)
    res = read_outside_page(INJECTION_PAGE.read_text(), ["MAD"], s, LLM(fake))
    assert res["scan"]["suspicious"] and "payment_redirect" in res["scan"]["page_flags"]
    assert [f["price"] for f in res["report"]["fares"]] == ["389"]
    checks = [r for r in records.recent("orchestrator", 10) if r["action"] == "answer_checked"]
    assert checks[0]["passed"] is False and "89" in json.dumps(checks[0]["errors"])


def test_intro_offline_reads_every_agent():
    out = introduce_team(None)
    for name in ["Orchestrator", "Trip explorer", "Risk and cost checker", "Recommendation", "Deal scout", "Watch and alert"]:
        assert name in out

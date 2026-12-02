"""Class demo, from the command line. Start the price service first (see agents/README.md).

    python -m feiwise_agents.demo intro              # Chief of Staff introduces the team from the files
    python -m feiwise_agents.demo trip "One way LA to Madrid on 10 Feb 2027, 1 checked bag"
    python -m feiwise_agents.demo stop-bad           # bad input: it stops and asks
    python -m feiwise_agents.demo stop-injection     # hidden instruction in a sale page: data only
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from . import records
from .llm import LLM
from .price_client import PriceClient
from .session import Session
from .team import introduce_team, orchestrator, read_outside_page

REPO = Path(__file__).resolve().parents[2]
INJECTION_PAGE = REPO / "price_service" / "examples" / "sale_page_with_hidden_instruction.md"
DEFAULT_TRIP = "One way from Los Angeles to Madrid on 10 February 2027, one adult, one checked bag."
DEFAULT_BAD = "Fly me from Los Angeles to Madrid on 20 November 2026."


def render(answer: dict) -> str:
    t, b = answer["trip"], answer["baseline"]
    leg = t["legs"][0]
    out = [f"{leg['from']} -> {leg['to']}, {leg['date']}, {t['adults']} adult(s), {t['checked_bags']} checked bag(s)"]
    if answer.get("sample_data"):
        out.append("DEMO DATA: price service in sample mode (saved real prices from 1 Dec 2026, not live).")
    w = answer["work_summary"]
    out.append(f"Compared {w['one_ticket_options']} one-ticket trips and {w['combos'].get('pairs_tried', 0)} "
               f"separate-ticket pairings using {w['serpapi_searches']} of {w['budget']} searches.")
    if b:
        out.append(f"\nBASELINE ({b['kind']}) {b.get('route', '')}  ${b['true_total']}"
                   + ("" if b["cost_complete"] else "  (bag fee not confirmed)"))
    for o in answer["options"]:
        sav = o["saving_vs_baseline"]
        out.append(f"\n{o['rank']}  {o['label'].upper() or 'OPTION'}  ${o['true_total']}  "
                   + (f"saves ${sav['usd']} ({sav['pct']}%) vs baseline" if sav else "no confirmed saving")
                   + f"  risk: {o['risk']}")
        if o["kind"] == "separate_tickets":
            for tk in o["tickets"]:
                out.append(f"   ticket {tk['route']}  {', '.join(tk['carriers'])}  ${tk['cost_with_bags']}")
            c = o["connection"]
            out.append(f"   {c['gap_min'] // 60} h {c['gap_min'] % 60} min at {c['hub_in']} (minimum {c['min_gap'] // 60} h)")
            out.append(f"   ! {o['warning']}")
        else:
            out.append(f"   {o['route']}  {', '.join(o['carriers'])}  {o['stops']} stop(s)  departs {o['departs']}")
            for sel in o["sellers"][:3]:
                out.append(f"   buy: {sel['name']} ${sel['price']} (bag {sel['checked_bag']})  {sel['link']}")
            if o.get("google_flights_url"):
                out.append(f"   all sellers: {o['google_flights_url'][:90]}...")
        if o["why"]:
            out.append(f"   Why: {o['why']}  Trade-off: {o['tradeoff']}")
    out.append(f"\n{answer['summary']}")
    if answer["tip"]:
        out.append(f"Tip: {answer['tip']}")
    out.append(f"Grounding check: {answer['grounding']}")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["intro", "trip", "stop-bad", "stop-injection"])
    ap.add_argument("message", nargs="?")
    ap.add_argument("--offline", action="store_true", help="intro without an AI call")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    has_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
    if a.step == "intro":
        print(introduce_team(None if a.offline or not has_key else LLM()))
        return
    if not has_key:
        raise SystemExit("ANTHROPIC_API_KEY is not set. Add it in the environment settings (not in chat).")
    llm, s = LLM(), Session(PriceClient(), on_progress=lambda t: print(f"  ... {t}"))
    if a.step == "stop-injection":
        res = read_outside_page(INJECTION_PAGE.read_text(), ["MAD"], s, llm)
        print("Price service flags:", res["scan"]["page_flags"])
        print(json.dumps(res["report"], indent=1))
    else:
        msg = a.message or (DEFAULT_TRIP if a.step == "trip" else DEFAULT_BAD)
        print(f"Traveller: {msg}")
        res = orchestrator(msg, s, llm)
        if res["status"] == "answered" and not a.json:
            print(render(res["answer"]))
        elif res["status"] == "needs_clarification":
            print(f"STOPPED. Flywise asks: {res['question']}  (searches used: {res['searches_used']})")
        else:
            print(json.dumps(res, indent=1, default=str))
    print(f"\nClaude usage: {json.dumps(llm.summary())}")


if __name__ == "__main__":
    main()

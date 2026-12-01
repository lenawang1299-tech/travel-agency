"""Tiny Feiwise prototype: an orchestrator agent that calls specialist tools, then a deal analyst.

    python -m feiwise_agents.run --trip "LAX to Madrid on 10 Feb 2027, one way" [--live] [--model ...]

* Orchestrator agent (tool runner): reads the user's request and calls the specialist tools
  search_flights and get_seller_prices.
* Deal analyst (structured output): turns the gathered data into a validated DealReport.
* Code then checks every price and seller in the report against the tool data
  (grounding_errors) and refuses to alert if anything does not match.

Prints token usage and cost for the whole search. Needs an Anthropic API key
(ANTHROPIC_API_KEY or an `ant auth login` profile). Without --live it uses saved SerpApi
samples and spends no SerpApi searches.
"""
from __future__ import annotations

import argparse
import json
import time

import anthropic
from anthropic import beta_tool

from .data import FlightData
from .schemas import DealReport, grounding_errors

# $ per million tokens (input, output), Anthropic list prices, checked 2026-12-01.
PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}

ORCH_SYSTEM = """You are Feiwise's orchestrator. A traveller describes a trip. Work out origin and
destination airport codes and the date (YYYY-MM-DD), call search_flights once, then call
get_seller_prices for the two or three most promising options (cheapest, and cheapest non-stop
if any). Do not invent prices. When done, reply with one short line: DONE."""

ANALYST_SYSTEM = """You are Feiwise's deal analyst. Using ONLY the JSON data given, pick the best
1 to 3 ways to buy this trip. Copy option ids, sellers and prices exactly. Prefer the airline
itself when it costs at most $20 more than an agency. Mention checked-bag costs when they change
the ranking. Verdict: great_deal if the price is below Google's typical range, wait if above,
otherwise fair. whatsapp_text is a short plain-text alert for WhatsApp, without links."""


def run(trip: str, model: str, live: bool) -> dict:
    client = anthropic.Anthropic()
    data = FlightData(live=live)

    @beta_tool
    def search_flights(origin: str, destination: str, date: str) -> str:
        """Search one-way economy flights for one adult. Returns options with ids and prices in USD.

        Args:
            origin: IATA airport code, e.g. LAX.
            destination: IATA airport code, e.g. MAD.
            date: Departure date, YYYY-MM-DD.
        """
        opts = data.search(origin, destination, date)
        return json.dumps({"options": [o.model_dump() for o in opts[:10]],
                           "typical_price_range_usd": data.price_insights.get("typical_price_range")})

    @beta_tool
    def get_seller_prices(option_id: str) -> str:
        """List every website selling one flight option (airline and travel agencies), with price and bag fees.

        Args:
            option_id: An option_id from search_flights, e.g. F1.
        """
        return json.dumps([s.model_dump() for s in data.seller_prices(option_id)])

    t0 = time.time()
    usage = {"input": 0, "output": 0, "cache_read": 0, "calls": 0}

    def add(u):
        usage["input"] += u.input_tokens + (u.cache_creation_input_tokens or 0)
        usage["cache_read"] += u.cache_read_input_tokens or 0
        usage["output"] += u.output_tokens
        usage["calls"] += 1

    runner = client.beta.messages.tool_runner(
        model=model, max_tokens=16000, system=ORCH_SYSTEM,
        output_config={"effort": "low"},
        tools=[search_flights, get_seller_prices],
        messages=[{"role": "user", "content": trip}],
    )
    for message in runner:
        add(message.usage)

    payload = {"options": [o.model_dump() for o in data.options.values()][:10],
               "sellers": {k: [s.model_dump() for s in v] for k, v in data.sellers.items()},
               "typical_price_range_usd": data.price_insights.get("typical_price_range")}
    resp = client.messages.parse(
        model=model, max_tokens=16000, system=ANALYST_SYSTEM,
        output_config={"effort": "low"},
        messages=[{"role": "user", "content": f"Trip: {trip}\n\nData:\n{json.dumps(payload)}"}],
        output_format=DealReport,
    )
    add(resp.usage)
    report = resp.parsed_output
    errors = grounding_errors(report, data.options, data.sellers) if report else ["no parsed output"]

    pin, pout = PRICES.get(model, (0, 0))
    cost = (usage["input"] * pin + usage["output"] * pout + usage["cache_read"] * pin * 0.05) / 1e6
    return {"model": model, "seconds": round(time.time() - t0, 1), "usage": usage,
            "cost_usd": round(cost, 4), "serpapi_calls": data.serpapi_calls,
            "valid": not errors, "errors": errors,
            "report": report.model_dump() if report else None,
            "buy_links": data.links}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trip", default="One way from Los Angeles to Madrid on 10 February 2027, economy, 1 adult")
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--live", action="store_true", help="call SerpApi (uses 1 + up to 3 searches)")
    ap.add_argument("--repeat", type=int, default=1)
    a = ap.parse_args()
    for _ in range(a.repeat):
        print(json.dumps(run(a.trip, a.model, a.live), indent=1))


if __name__ == "__main__":
    main()

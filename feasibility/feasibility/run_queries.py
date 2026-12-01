"""Stage 2/3 runner for the API sources and promotion pages.

    python -m feasibility.run_queries --source duffel  [--queries Q1,Q2]
    python -m feasibility.run_queries --source serpapi [--queries Q1,Q2]
    python -m feasibility.run_queries --source promo   [--ids G1,G3]

Each search on a paid source costs money. --max-cost stops the run (default $1).
"""
from __future__ import annotations

import argparse

from . import log
from .adapters import duffel, promo_pages, serpapi
from .config import load_queries, load_sources
from .contract import Outcome
from .ratelimit import Limiter, Refused

APIS = {"duffel": ("A1", duffel.search), "serpapi": ("A2", serpapi.search)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, choices=[*APIS, "promo"])
    ap.add_argument("--queries")
    ap.add_argument("--ids")
    ap.add_argument("--max-cost", type=float, default=1.0)
    ap.add_argument("--booking", action="store_true",
                    help="serpapi: also fetch seller-by-seller prices for one-way searches (1 extra search each)")
    a = ap.parse_args()
    limiter = Limiter(log.REPO / "tracking" / "ratelimit-state.json")
    spent = 0.0

    if a.source == "promo":
        for src in load_sources(groups={"promo"}, ids=set(a.ids.split(",")) if a.ids else None):
            for name, fn in promo_pages.available():
                try:
                    limiter.acquire(src["id"])
                except Refused as e:
                    print(e)
                    break
                try:
                    r = fn(src)
                except Exception as e:  # one tool failing must not stop the others
                    print(src["id"], name, "error", type(e).__name__)
                    continue
                limiter.record(src["id"], challenged=r.outcome is Outcome.BLOCKED)
                log.append(src["id"], "promo", name, r)
                print(src["id"], name, r.outcome.value, r.challenge.value)
        return

    source_id, search = APIS[a.source]
    for q in load_queries(set(a.queries.split(",")) if a.queries else None):
        if spent >= a.max_cost:
            print(f"stopped: reached --max-cost ${a.max_cost:.2f}")
            break
        r = search(q)
        spent += r.cost_usd
        log.append(source_id, q.query_id, "M0", r)
        best = r.cheapest
        print(q.query_id, r.outcome.value, len(r.offers), best.total + " " + best.currency if best else "", r.notes)
        if a.booking and a.source == "serpapi" and q.type == "one_way" and best and best.offer_ref:
            b = serpapi.booking_options(q, best.offer_ref)
            log.append(source_id, q.query_id, "M0booking", b)
            print(q.query_id, "booking", b.outcome.value, b.notes)


if __name__ == "__main__":
    main()

"""Command line.

    python -m feiwise_prices search --from LAX --to MAD --date 2027-02-10 [--return 2027-02-20]
    python -m feiwise_prices compare --from LAX --to MAD --date 2027-02-10 [--bags 1] [--plan]
    python -m feiwise_prices run-due            # the scheduled job: check tracked trips that are due
    python -m feiwise_prices promotions --refresh
    python -m feiwise_prices usage              # SerpApi searches used vs budget
    python -m feiwise_prices scan-page FILE     # fare leads + prompt-injection flags for a saved page
"""
from __future__ import annotations

import argparse
import json
import sys

from .checks import NeedsClarification
from .service import PriceService


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="feiwise_prices")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--from", dest="origin", required=True)
    s.add_argument("--to", required=True)
    s.add_argument("--date", required=True)
    s.add_argument("--return", dest="ret")
    s.add_argument("--adults", type=int, default=1)
    s.add_argument("--bags", type=int, default=0)
    s.add_argument("--no-sellers", action="store_true")
    s.add_argument("--fresh", action="store_true", help="ignore the cache")
    s.add_argument("--json", action="store_true", help="print the full result")
    c = sub.add_parser("compare", help="every way to fly a one-way trip; cheapest first, baseline beside it")
    c.add_argument("--from", dest="origin", required=True)
    c.add_argument("--to", required=True)
    c.add_argument("--date", required=True)
    c.add_argument("--adults", type=int, default=1)
    c.add_argument("--bags", type=int, default=0)
    c.add_argument("--hubs", default="", help="comma-separated; default: gateways for the route")
    c.add_argument("--nearby-dates", default="", help="comma-separated extra dates, 1 search each")
    c.add_argument("--max-searches", type=int)
    c.add_argument("--no-combos", action="store_true")
    c.add_argument("--plan", action="store_true", help="show the plan and its cost; search nothing")
    c.add_argument("--json", action="store_true")
    r = sub.add_parser("run-due")
    r.add_argument("--no-promotions", action="store_true")
    p = sub.add_parser("promotions")
    p.add_argument("--refresh", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--places", default="")
    sub.add_parser("usage")
    sp = sub.add_parser("scan-page")
    sp.add_argument("file")
    sp.add_argument("--places", default="")
    a = ap.parse_args(argv)
    svc = PriceService.from_env()

    if a.cmd == "search":
        legs = [{"from": a.origin, "to": a.to, "date": a.date}]
        if a.ret:
            legs.append({"from": a.to, "to": a.origin, "date": a.ret})
        try:
            res = svc.search({"trip_type": "return" if a.ret else "one_way", "legs": legs, "adults": a.adults,
                              "checked_bags": a.bags, "with_sellers": not a.no_sellers}, 0 if a.fresh else None)
        except NeedsClarification as e:
            print(e.body().model_dump_json(indent=2))
            return 3
        if a.json:
            print(res.model_dump_json(indent=2))
            return 0
        print(f"status={res.status.value} searches_used={res.searches_used} cached={res.from_cache} "
              f"sample={res.sample_data}")
        for it in res.itineraries[:8]:
            fl = ", ".join(f"{x.flight_number} {x.origin}-{x.destination} {x.departs_local}" for x in it.segments)
            print(f"  {it.id} {it.currency} {it.total:>9} {'complete' if it.complete else 'from    '} {fl}")
            for sl in it.sellers[:12]:
                print(f"       {sl.price:>9} {sl.name} [{sl.covers}] bag={sl.checked_bag} {sl.link or ''}")
        for n in res.notes + [x.note for x in res.sources if x.note]:
            print("  note:", n)
        for w in res.data_warnings:
            print("  WARNING:", w)
        return 0 if res.status.value in ("success", "no_offers") else 1
    if a.cmd == "compare":
        req = {"from": a.origin, "to": a.to, "date": a.date, "adults": a.adults, "checked_bags": a.bags,
               "include_combos": not a.no_combos, "plan_only": a.plan,
               "nearby_dates": [x for x in a.nearby_dates.split(",") if x]}
        if a.hubs:
            req["hubs"] = a.hubs.split(",")
        if a.max_searches:
            req["max_searches"] = a.max_searches
        try:
            res = svc.compare(req)
        except NeedsClarification as e:
            print(e.body().model_dump_json(indent=2))
            return 3
        if a.json or a.plan:
            print(res.model_dump_json(indent=2, exclude={"request"}) if a.json else json.dumps(res.plan, indent=2))
            return 0
        print(f"status={res.status.value} searches_used={res.work_summary.get('searches_used')} "
              f"sample={res.sample_data} run_id={res.run_id}")
        for o in res.options:
            tag = "BEST " if res.best and o.true_total == res.best.true_total and o.kind == res.best.kind else "     "
            base = " (baseline)" if res.baseline and o.true_total == res.baseline.true_total and \
                o.kind == res.baseline.kind else ""
            tickets = [o.itinerary] if o.itinerary else (o.combo.tickets if o.combo else [])
            fl = " + ".join(", ".join(f"{x.flight_number} {x.origin}-{x.destination} {x.departs_local}"
                                      for x in t.segments) for t in tickets)
            print(f"  {tag}{o.currency} {o.true_total:>9} {o.label}{base}{'' if o.cost_complete else ' (bag fee not confirmed)'}")
            print(f"       {fl}")
            for t in tickets:
                for sl in t.sellers[:3]:
                    print(f"       buy: {sl.price:>9} {sl.name} {sl.link or ''}")
            for w in o.warnings:
                print(f"       ! {w}")
        if res.baseline and res.baseline not in res.options:
            print(f"  baseline ({res.baseline_kind}): {res.baseline.true_total}")
        print(f"  saving vs baseline: {res.saving_vs_baseline}   combos: {res.combo_summary.get('valid')} valid of "
              f"{res.combo_summary.get('pairs_tried')} tried; {res.combo_summary.get('why_not') or 'combo won'}")
        for n in res.notes:
            print("  note:", n)
        for w in res.data_warnings:
            print("  WARNING:", w)
        return 0 if res.status.value in ("success", "no_offers") else 1
    if a.cmd == "run-due":
        out = svc.run_due_checks()
        if not a.no_promotions:
            out["promotions"] = [r.model_dump(mode="json") for r in svc.refresh_promotions()]
        json.dump(out, sys.stdout, indent=2)
        print()
        return 0
    if a.cmd == "promotions":
        if a.refresh:
            for rep in svc.refresh_promotions(force=a.force):
                print(rep.model_dump_json())
        places = [x for x in a.places.split(",") if x] or None
        for lead in svc.promotions(places):
            print(f"{lead.page_id:16} {lead.currency or ''} {lead.price or '':>7}  {lead.text[:110]}")
        return 0
    if a.cmd == "scan-page":
        from pathlib import Path
        out = svc.scan_page(Path(a.file).read_text(), [x for x in a.places.split(",") if x] or None, a.file)
        print(json.dumps(out, indent=2))
        return 0
    if a.cmd == "usage":
        print(json.dumps(svc.health(account=True), indent=2))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())

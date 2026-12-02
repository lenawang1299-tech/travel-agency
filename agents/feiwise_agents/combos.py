"""Separate-ticket combo builder (the `build_combos` tool), plain code.

Pairs every first-leg flight (origin -> hub) with every second-leg flight (hub -> destination),
applies the connection rules of decision R12, adds both tickets and bag fees, and logs every
pair it tried (D30). It stands in for the price service's planned POST /v1/combos; see
docs/price-service-requests.md.
"""
from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal

from . import airports, config

FMT = "%Y-%m-%d %H:%M"


def ticket_cost(it: dict, checked_bags: int) -> tuple[Decimal, bool]:
    """Price of one ticket for the bags the traveller needs, and whether that cost is complete."""
    total = Decimal(it["total"])
    if checked_bags == 0 or it.get("checked_bag") == "included":
        return total, True
    if it.get("total_with_bags"):
        return Decimal(it["total_with_bags"]), True
    return total, False  # bag fee unknown


def _t(s: str) -> datetime:
    return datetime.strptime(s[:16], FMT)


def min_gap(first_origin: str, hub_in: str, hub_out: str, final_dest: str, checked_bags: int) -> tuple[int, list[str]]:
    """R12 minimum gap in minutes and the flags it implies."""
    flags = ["separate_tickets"]
    from_abroad = not airports.same_country(first_origin, hub_in)
    if from_abroad:
        flags.append("entry_rules_check")
    if hub_in != hub_out:
        flags.append("airport_change")
        return config.GAP_AIRPORT_CHANGE, flags
    intl_second = not airports.same_country(hub_out, final_dest)
    if checked_bags > 0 or intl_second or from_abroad:
        return config.GAP_SAME_AIRPORT_BAG_OR_INTL, flags
    return config.GAP_SAME_AIRPORT_NO_BAG_DOMESTIC, flags


def check_pair(a: dict, b: dict, checked_bags: int, stopover_ok: bool) -> dict:
    """Connection check for leg A then leg B. Returns {ok, gap_min, min_gap, flags, reason}."""
    arr, dep = a["segments"][-1], b["segments"][0]
    hub_in, hub_out = arr["destination"], dep["origin"]
    if hub_in != hub_out and airports.city(hub_in) != airports.city(hub_out):
        return {"ok": False, "reason": "different_cities", "hub_in": hub_in, "hub_out": hub_out}
    need, flags = min_gap(a["segments"][0]["origin"], hub_in, hub_out, b["segments"][-1]["destination"], checked_bags)
    # Both times are local at the same airport (or same city), so they share a time zone.
    gap = int((_t(dep["departs_local"]) - _t(arr["arrives_local"])).total_seconds() // 60)
    out = {"hub_in": hub_in, "hub_out": hub_out, "gap_min": gap, "min_gap": need, "flags": flags}
    if gap < need:
        return out | {"ok": False, "reason": "connection_too_short"}
    if gap >= config.GAP_STOPOVER:
        if not stopover_ok:
            return out | {"ok": False, "reason": "gap_over_24h_no_stopover"}
        flags.append("stopover")
    if _t(dep["departs_local"]).date() != _t(arr["arrives_local"]).date():
        flags.append("overnight_connection")
    return out | {"ok": True, "reason": ""}


def build_combos(first: list[tuple[str, dict]], second: list[tuple[str, dict]], checked_bags: int,
                 stopover_ok: bool = False, log_path=None, run_id: str = "") -> tuple[list[dict], dict]:
    """first/second: (ref, itinerary) pairs. Returns (valid combos cheapest first, summary)."""
    valid, tried, rejected = [], 0, {}
    log = []
    for ra, a in first:
        for rb, b in second:
            tried += 1
            chk = check_pair(a, b, checked_bags, stopover_ok)
            entry = {"run_id": run_id, "first": ra, "second": rb, **chk}
            if chk["ok"]:
                ca, oka = ticket_cost(a, checked_bags)
                cb, okb = ticket_cost(b, checked_bags)
                combo = {"kind": "separate_tickets", "tickets": [ra, rb],
                         "ticket_costs": [str(ca), str(cb)], "true_total": str(ca + cb),
                         "cost_complete": oka and okb, "currency": a.get("currency", "USD"),
                         "connection": {k: chk[k] for k in ("hub_in", "hub_out", "gap_min", "min_gap")},
                         "flags": chk["flags"] + ([] if oka and okb else ["bag_fee_unknown"])}
                valid.append(combo)
                entry["true_total"] = combo["true_total"]
            else:
                rejected[chk["reason"]] = rejected.get(chk["reason"], 0) + 1
            log.append(entry)
    if log_path:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, "a") as fh:
            for e in log:
                fh.write(json.dumps(e) + "\n")
    valid.sort(key=lambda c: Decimal(c["true_total"]))
    return valid, {"pairs_tried": tried, "valid": len(valid), "rejected": rejected}


def combo_wins(combo_total: Decimal, best_one_ticket: Decimal | None) -> bool:
    """R10: cheaper than the best one-ticket option by at least $50 AND 10%."""
    if best_one_ticket is None:
        return True  # nothing to beat: no one-ticket trip was found
    saving = best_one_ticket - combo_total
    return saving >= config.COMBO_MIN_USD and saving * 100 >= config.COMBO_MIN_PCT * best_one_ticket

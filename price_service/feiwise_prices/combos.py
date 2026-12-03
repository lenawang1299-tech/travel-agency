"""Separate-ticket combos: pair a flight into a hub with a flight out of it, on two tickets.

Plain code, no AI. The rules are decisions in docs/decision-log.md:
- R12 minimum connection gaps (3 h same airport, no bag, domestic; 4 h with a checked bag, an
  international second flight or arriving from abroad; 6 h plus a transfer when changing airports).
  Overnight connections are allowed and flagged; gaps of 24 h or more need `stopover_ok`.
- R13 a combo's cost is complete only when the bag fee is known on both tickets (for travellers with a bag).
- R10 a combo wins only if cheaper than the best one-ticket option by at least $50 AND 10%.
Every pairing tried is logged with the reason it was kept or rejected (D30).
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field

from . import airports
from .config import Settings
from .models import Itinerary

SEPARATE_TICKET_WARNING = ("Separate tickets: if your first flight is late and you miss the second, the second "
                           "airline does not have to rebook or refund you. Collect and re-check bags at the hub.")
ENTRY_RULES_NOTE = ("This route enters another country at the hub on a separate ticket: check entry and transit "
                    "rules on the official government site before buying.")


class Connection(BaseModel):
    hub_in: str
    hub_out: str
    gap_min: int = Field(description="Minutes between landing at the hub and the second flight's departure")
    min_gap: int = Field(description="Minimum gap the rules require for this connection")


class Combo(BaseModel):
    kind: str = "separate_tickets"
    tickets: list[Itinerary] = Field(description="First ticket (to the hub), then second ticket (from the hub)")
    ticket_costs: list[str] = Field(description="Each ticket's price including the requested checked bags when known")
    transfer_cost: str = Field("0.00", description="Estimated ground transfer when the hub airports differ")
    true_total: str = Field(description="Both tickets + bag fees + transfer, decimal string")
    cost_complete: bool = Field(description="False when a bag fee is unknown on either ticket (R13)")
    currency: str = "USD"
    connection: Connection
    flags: list[str] = Field(description="separate_tickets always; entry_rules_check, airport_change, "
                             "overnight_connection, stopover, bag_fee_unknown, transfer_cost_estimated when they apply")
    warnings: list[str] = Field(default_factory=list)


def ticket_cost(it: Itinerary, checked_bags: int) -> tuple[Decimal, bool]:
    """Price of one ticket for the bags the traveller needs, and whether that cost is complete."""
    total = Decimal(it.total)
    if checked_bags == 0 or it.checked_bag == "included":
        return total, True
    if it.total_with_bags:
        return Decimal(it.total_with_bags), True
    return total, False  # bag fee unknown


def _t(s: str) -> datetime:
    return datetime.strptime(s[:16], "%Y-%m-%d %H:%M")


def _gap_minutes(a: Itinerary, b: Itinerary) -> int:
    arr, dep = a.segments[-1], b.segments[0]
    if arr.arrives_utc and dep.departs_utc:
        f = "%Y-%m-%dT%H:%MZ"
        return int((datetime.strptime(dep.departs_utc, f) - datetime.strptime(arr.arrives_utc, f)).total_seconds() // 60)
    # Same airport or same city, so both local times share a time zone.
    return int((_t(dep.departs_local) - _t(arr.arrives_local)).total_seconds() // 60)


def min_gap(s: Settings, first_origin: str, hub_in: str, hub_out: str, final_dest: str,
            checked_bags: int) -> tuple[int, list[str]]:
    """R12 minimum gap in minutes and the flags it implies."""
    flags = ["separate_tickets"]
    from_abroad = not airports.same_country(first_origin, hub_in)
    if from_abroad:
        flags.append("entry_rules_check")
    if hub_in != hub_out:
        flags.append("airport_change")
        return s.gap_airport_change_min, flags
    intl_second = not airports.same_country(hub_out, final_dest)
    if checked_bags > 0 or intl_second or from_abroad:
        return s.gap_bag_or_intl_min, flags
    return s.gap_domestic_no_bag_min, flags


def check_pair(s: Settings, a: Itinerary, b: Itinerary, checked_bags: int, stopover_ok: bool) -> dict:
    """Connection check for ticket A then ticket B. Returns {ok, reason, hub_in, hub_out, gap_min, min_gap, flags}."""
    if not a.segments or not b.segments or not a.complete or not b.complete:
        return {"ok": False, "reason": "incomplete_itinerary"}
    arr, dep = a.segments[-1], b.segments[0]
    hub_in, hub_out = arr.destination, dep.origin
    base = {"hub_in": hub_in, "hub_out": hub_out}
    if a.segments[0].origin == b.segments[-1].destination or \
            airports.city(a.segments[0].origin) == airports.city(b.segments[-1].destination):
        return base | {"ok": False, "reason": "round_trip_not_a_combo"}
    if hub_in != hub_out and airports.city(hub_in) != airports.city(hub_out):
        return base | {"ok": False, "reason": "different_cities"}
    need, flags = min_gap(s, a.segments[0].origin, hub_in, hub_out, b.segments[-1].destination, checked_bags)
    gap = _gap_minutes(a, b)
    out = base | {"gap_min": gap, "min_gap": need, "flags": flags}
    if gap < need:
        return out | {"ok": False, "reason": "connection_too_short"}
    if gap >= s.stopover_min:
        if not stopover_ok:
            return out | {"ok": False, "reason": "gap_over_24h_no_stopover"}
        flags.append("stopover")
    if _t(dep.departs_local).date() != _t(arr.arrives_local).date():
        flags.append("overnight_connection")
    return out | {"ok": True, "reason": ""}


def build(s: Settings, first: list[Itinerary], second: list[Itinerary], checked_bags: int,
          stopover_ok: bool = False) -> tuple[list[Combo], dict, list[dict]]:
    """Pair every first ticket with every second ticket. Returns (valid combos cheapest first, summary, log)."""
    valid: list[Combo] = []
    rejected: dict[str, int] = {}
    log: list[dict] = []
    for a in first:
        for b in second:
            chk = check_pair(s, a, b, checked_bags, stopover_ok)
            entry = {"first": a.key, "second": b.key, **{k: v for k, v in chk.items() if k != "flags"},
                     "flags": chk.get("flags", [])}
            if not chk["ok"]:
                rejected[chk["reason"]] = rejected.get(chk["reason"], 0) + 1
                log.append(entry)
                continue
            ca, oka = ticket_cost(a, checked_bags)
            cb, okb = ticket_cost(b, checked_bags)
            flags = list(chk["flags"])
            transfer = Decimal("0")
            if "airport_change" in flags:
                transfer = Decimal(str(s.airport_transfer_usd))
                flags.append("transfer_cost_estimated")
            if not (oka and okb):
                flags.append("bag_fee_unknown")
            warnings = [SEPARATE_TICKET_WARNING] + ([ENTRY_RULES_NOTE] if "entry_rules_check" in flags else [])
            total = (ca + cb + transfer).quantize(Decimal("0.01"))
            valid.append(Combo(tickets=[a, b], ticket_costs=[f"{ca:.2f}", f"{cb:.2f}"], transfer_cost=f"{transfer:.2f}",
                               true_total=str(total), cost_complete=oka and okb, currency=a.currency,
                               connection=Connection(hub_in=chk["hub_in"], hub_out=chk["hub_out"],
                                                     gap_min=chk["gap_min"], min_gap=chk["min_gap"]),
                               flags=flags, warnings=warnings))
            entry["true_total"] = str(total)
            log.append(entry)
    valid.sort(key=lambda c: Decimal(c.true_total))
    return valid, {"pairs_tried": len(log), "valid": len(valid), "rejected": rejected}, log


def wins(s: Settings, combo_total: Decimal, best_one_ticket: Optional[Decimal]) -> bool:
    """R10: cheaper than the best one-ticket option by at least COMBO_MIN_USD AND COMBO_MIN_PCT."""
    if best_one_ticket is None:
        return True  # nothing to beat: no one-ticket trip was found
    saving = best_one_ticket - combo_total
    return saving >= Decimal(str(s.combo_min_usd)) and saving * 100 >= Decimal(str(s.combo_min_pct)) * best_one_ticket

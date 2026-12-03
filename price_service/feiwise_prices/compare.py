"""Compare every way to fly a one-way trip and return the cheapest (POST /v1/compare).

The ways (design section 7, decisions D20, D21, D26):
  A. nonstop (the baseline, always returned for comparison)
  B. one ticket with a layover            } one search; Google returns A and B together
  C. nearby airports                      } pass several codes: "LAX,BUR,SNA"
  D. nearby dates                         one search per extra date the caller asks for
  E. separate tickets through a hub city  grouped hub searches, then the best hubs one by one

Then seller lists for the finalists, so every price shown has buy links and a known bag cost.
A separate-ticket combo is returned only when it wins (R10, R13). Plain code, no AI; the
search budget is capped (R11) and identical searches within an hour come from the cache.
"""
from __future__ import annotations

import secrets
from collections import Counter
from datetime import date as Date
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from . import airports, combos
from .models import IATA, Itinerary, PromotionLead, Status, TripRequest


class CompareRequest(BaseModel):
    """A one-way trip to compare every way. For a return trip, compare each direction."""

    model_config = {"populate_by_name": True}

    from_: str = Field(alias="from", examples=["LAX"], description="Airport code(s), comma-separated for nearby airports")
    to: str = Field(examples=["MAD"])
    date: Date
    adults: int = Field(1, ge=1, le=9)
    cabin: Literal["economy", "premium_economy", "business", "first"] = "economy"
    checked_bags: int = Field(0, ge=0, le=2)
    currency: str = Field("USD", min_length=3, max_length=3)
    hubs: Optional[list[str]] = Field(
        None, description="Hub airports to try for separate tickets. Default: gateways for the route (up to 4 on "
        "each side). Hubs in the origin's region form one group, the rest another; at most 8 are used")
    nearby_dates: list[Date] = Field(default_factory=list, max_length=2,
                                     description="Extra departure dates to try (1 search each)")
    stopover_ok: bool = Field(False, description="Allow separate-ticket connections of 24 hours or more")
    include_combos: bool = True
    follow_up_hubs: int = Field(2, ge=0, le=3, description="Best hubs searched one by one after the grouped search (D26)")
    max_searches: Optional[int] = Field(None, ge=1, le=30, description="Default and ceiling COMPARE_MAX_SEARCHES (18)")
    plan_only: bool = Field(False, description="Return the search plan and its maximum cost without searching")

    @field_validator("from_", "to")
    @classmethod
    def _codes(cls, v: str) -> str:
        codes = [c.strip().upper() for c in v.split(",") if c.strip()]
        if not codes or not all(IATA.match(c) for c in codes):
            raise ValueError("use 3-letter airport codes, comma-separated for several (e.g. 'LAX,BUR')")
        return ",".join(codes)

    @field_validator("hubs")
    @classmethod
    def _hubs(cls, v: Optional[list[str]]) -> Optional[list[str]]:
        if v is None:
            return v
        out = [h.strip().upper() for h in v if h.strip()]
        if not all(IATA.match(h) for h in out):
            raise ValueError("hubs must be 3-letter airport codes")
        return list(dict.fromkeys(out))[:8]

    @model_validator(mode="after")
    def _cur(self) -> "CompareRequest":
        self.currency = self.currency.upper()
        return self

    def trip(self, frm: Optional[str] = None, to: Optional[str] = None, day: Optional[Date] = None,
             max_stops: Optional[int] = None) -> TripRequest:
        return TripRequest.model_validate({
            "trip_type": "one_way", "legs": [{"from": frm or self.from_, "to": to or self.to,
                                              "date": (day or self.date).isoformat()}],
            "adults": self.adults, "cabin": self.cabin, "checked_bags": self.checked_bags,
            "currency": self.currency, "max_stops": max_stops, "with_sellers": False, "sellers_for_top": 0})


class WayOption(BaseModel):
    kind: Literal["nonstop", "one_ticket", "separate_tickets"]
    label: str = Field(description="Plain words, e.g. 'Nonstop', 'One ticket, 1 stop', 'Separate tickets via JFK'")
    date: str
    true_total: str = Field(description="Whole trip incl. requested checked bags when known (and transfer for combos)")
    cost_complete: bool = Field(description="False: a bag fee is unknown, show 'bag fee not confirmed' (R13)")
    currency: str
    verified: bool = Field(description="True when the seller list was fetched in this comparison (prices + buy links)")
    itinerary: Optional[Itinerary] = Field(None, description="The ticket, for nonstop and one_ticket options")
    combo: Optional[combos.Combo] = Field(None, description="Both tickets, for separate_tickets")
    flags: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class StepLog(BaseModel):
    step: str
    query: str
    status: Status
    searches: int
    found: int = 0
    note: str = ""


class CompareResult(BaseModel):
    status: Status = Field(description="success when an option was found; only success and no_offers mean finished")
    run_id: str = Field(description="Look up every pairing tried: GET /v1/combos/log/{run_id}")
    request: CompareRequest
    retrieved_at: str
    sample_data: bool = False
    best: Optional[WayOption] = Field(None, description="The cheapest way that passed every rule")
    baseline: Optional[WayOption] = Field(None, description="Always show next to `best` (D21)")
    baseline_kind: Optional[Literal["nonstop", "cheapest_one_ticket"]] = Field(
        None, description="cheapest_one_ticket when the route has no nonstop; label it so")
    saving_vs_baseline: Optional[str] = None
    options: list[WayOption] = Field(default_factory=list, description="Shortlist to show, cheapest first. Combos "
                                     "appear only when they win")
    combo_summary: dict = Field(default_factory=dict, description="Hubs tried, pairs tried and why the best combo "
                                "did or did not win. For logs and 'we compared N options'; not a price to show")
    work_summary: dict = Field(default_factory=dict)
    search_log: list[StepLog] = Field(default_factory=list)
    plan: list[dict] = Field(default_factory=list, description="Filled when plan_only is true")
    promotion_leads: list[PromotionLead] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    data_warnings: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- helpers


def hub_groups(req: CompareRequest) -> list[list[str]]:
    origins, dests = req.from_.split(","), req.to.split(",")
    if req.hubs is None:
        return airports.default_hubs(origins, dests)
    skip = {airports.city(c) for c in origins + dests}
    hubs = [h for h in req.hubs if airports.city(h) not in skip]
    o_reg = airports.region(origins[0])
    near = [h for h in hubs if o_reg and airports.region(h) == o_reg]
    far = [h for h in hubs if h not in near]
    return [g for g in (near[:4], far[:4]) if g]


def _cities(codes: str) -> set[str]:
    return {airports.city(c) for c in codes.split(",")}


def _from_to(it: Itinerary, frm: str, to: str) -> bool:
    """The itinerary really starts in `frm` and ends in `to` (sample data or Google can return other routes)."""
    if not it.complete or not it.segments:
        return False
    return airports.city(it.segments[0].origin) in _cities(frm) and \
        airports.city(it.segments[-1].destination) in _cities(to)


def _arrival_date(its: list[Itinerary], default: Date) -> Date:
    days = Counter(it.segments[-1].arrives_local[:10] for it in its if it.segments)
    if not days:
        return default
    return Date.fromisoformat(days.most_common(1)[0][0])


def _one(it: Itinerary, req: CompareRequest, day: Date, verified: bool) -> WayOption:
    cost, ok = combos.ticket_cost(it, req.checked_bags)
    stops = it.stops
    label = "Nonstop" if stops == 0 else f"One ticket, {stops} stop{'s' if stops > 1 else ''}"
    flags = [] if ok else ["bag_fee_unknown"]
    warn = []
    if it.separate_tickets:
        flags.append("separate_tickets")
        warn.append(combos.SEPARATE_TICKET_WARNING)
    return WayOption(kind="nonstop" if stops == 0 else "one_ticket", label=label, date=day.isoformat(),
                     true_total=f"{cost:.2f}", cost_complete=ok, currency=it.currency, verified=verified,
                     itinerary=it, flags=flags, warnings=warn)


def _combo_opt(c: combos.Combo, day: Date) -> WayOption:
    hub = c.connection.hub_in if c.connection.hub_in == c.connection.hub_out else \
        f"{c.connection.hub_in}/{c.connection.hub_out}"
    return WayOption(kind="separate_tickets", label=f"Separate tickets via {hub}", date=day.isoformat(),
                     true_total=c.true_total, cost_complete=c.cost_complete, currency=c.currency,
                     verified=all(t.sellers_checked for t in c.tickets), combo=c, flags=c.flags, warnings=c.warnings)


def plan(req: CompareRequest, cap: int) -> list[dict]:
    groups = hub_groups(req) if req.include_combos else []
    steps = [{"step": "one_ticket", "what": f"{req.from_} to {req.to} on {req.date}, any stops", "max_searches": 1},
             {"step": "baseline", "what": "nonstop search, only if the first search shows no nonstop", "max_searches": 1}]
    steps += [{"step": "nearby_date", "what": f"{req.from_} to {req.to} on {d}", "max_searches": 1}
              for d in req.nearby_dates]
    for g in groups:
        steps.append({"step": "hub_group", "what": f"{req.from_} to {','.join(g)}, then {','.join(g)} to {req.to}",
                      "max_searches": 2})
    if groups:
        steps.append({"step": "hub_follow_up", "what": f"best {req.follow_up_hubs} hubs one by one",
                      "max_searches": 2 * req.follow_up_hubs})
    steps.append({"step": "sellers", "what": "seller lists for the best one-ticket option, the baseline and the "
                  "best combo's two tickets", "max_searches": 4 if groups else 2})
    total = sum(s["max_searches"] for s in steps)
    steps.append({"step": "total", "max_searches": min(total, cap), "cap": cap,
                  "note": "repeat searches within an hour are free (cache)"})
    return steps


# --------------------------------------------------------------------------- the comparison


class _Budget:
    def __init__(self, cap: int):
        self.cap, self.spent = cap, 0

    @property
    def left(self) -> int:
        return self.cap - self.spent


def run(svc, req: CompareRequest) -> CompareResult:
    """svc is a PriceService. Raises checks.NeedsClarification for a bad trip (nothing searched)."""
    from .service import iso  # local import: service imports this module

    main_trip = svc.validate(req.trip())
    for d in req.nearby_dates:
        svc.validate(req.trip(day=d))
    cap = min(req.max_searches or svc.s.compare_max_searches, svc.s.compare_max_searches)
    run_id = "cmp_" + secrets.token_urlsafe(9)
    res = CompareResult(status=Status.NO_OFFERS, run_id=run_id, request=req, retrieved_at=iso(svc.store.clock()),
                        sample_data=svc.sample)
    if req.plan_only:
        res.status, res.plan = Status.SUCCESS, plan(req, cap)
        res.notes.append("Plan only: nothing was searched.")
        return res
    budget = _Budget(cap)
    tokens_note = "repeat within an hour is free"

    def search(step: str, trip: TripRequest, keep=lambda it: True) -> list[Itinerary]:
        q = f"{trip.legs[0].from_} to {trip.legs[0].to} on {trip.legs[0].date}" + \
            (" nonstop" if trip.max_stops == 0 else "")
        if budget.left <= 0:
            res.search_log.append(StepLog(step=step, query=q, status=Status.RATE_LIMITED, searches=0,
                                          note=f"comparison budget of {cap} searches used"))
            return []
        r = svc._search(trip, None, max_calls=1)
        used = 0 if r.from_cache else sum(s.calls for s in r.sources)
        budget.spent += used
        its = [it for it in r.itineraries if keep(it)]
        note = "from cache (" + tokens_note + ")" if r.from_cache else "; ".join(s.note for s in r.sources if s.note)
        res.search_log.append(StepLog(step=step, query=q, status=r.status, searches=used, found=len(its), note=note))
        if r.status not in (Status.SUCCESS, Status.NO_OFFERS):
            res.notes.append(f"{step} ({q}) did not finish: {r.status.value}. Its options are missing, not absent.")
        return its

    # A + B (+ C): one ticket, any stops.
    one_ticket: list[tuple[Itinerary, Date]] = []
    main = search("one_ticket", main_trip, lambda it: _from_to(it, req.from_, req.to))
    first_status = res.search_log[-1].status
    one_ticket += [(it, req.date) for it in main]
    # Baseline: the nonstop. Search for it separately only if Google's list shows none.
    nonstops = [(it, d) for it, d in one_ticket if it.stops == 0]
    if not nonstops and first_status in (Status.SUCCESS, Status.NO_OFFERS):
        ns = search("baseline", req.trip(max_stops=0), lambda it: _from_to(it, req.from_, req.to))
        one_ticket += [(it, req.date) for it in ns if it.key not in {o.key for o, _ in one_ticket}]
    # D: nearby dates.
    for d in req.nearby_dates:
        one_ticket += [(it, d) for it in search("nearby_date", req.trip(day=d),
                                                lambda it: _from_to(it, req.from_, req.to))]

    # E: separate tickets through hubs.
    groups = hub_groups(req) if req.include_combos else []
    reserve = 4 if groups else 2
    legs1: dict[str, Itinerary] = {}
    legs2: dict[str, Itinerary] = {}
    hubs_tried: list[str] = []
    if req.include_combos and not groups:
        res.notes.append("No default hubs for this route; pass `hubs` to try separate tickets.")
    for g in groups:
        if budget.left < 2 + reserve:
            res.notes.append(f"Hub group {','.join(g)} skipped to stay within {cap} searches.")
            continue
        hubs = ",".join(g)
        a = search("hub_group_first", req.trip(to=hubs), lambda it: _from_to(it, req.from_, hubs))
        if not a:
            continue
        day2 = _arrival_date(a, req.date)
        b = search("hub_group_second", req.trip(frm=hubs, day=day2), lambda it: _from_to(it, hubs, req.to))
        hubs_tried += g
        legs1 |= {it.key: it for it in a}
        legs2 |= {it.key: it for it in b}

    def build_all() -> tuple[list[combos.Combo], dict, list[dict]]:
        return combos.build(svc.s, list(legs1.values()), list(legs2.values()), req.checked_bags, req.stopover_ok)

    valid, _, _ = build_all()
    # D26 follow-up: the best hubs searched on their own (a grouped search lists only Google's top flights).
    if groups and req.follow_up_hubs:
        rank: dict[str, Decimal] = {}
        for c in valid:
            rank.setdefault(c.connection.hub_in, Decimal(c.true_total))
        if not rank:  # no valid pair yet: rank hubs by cheapest leg into + cheapest leg out of each
            into: dict[str, Decimal] = {}
            out: dict[str, Decimal] = {}
            for it in legs1.values():
                h = it.segments[-1].destination
                into[h] = min(into.get(h, Decimal("1e9")), Decimal(it.total))
            for it in legs2.values():
                h = it.segments[0].origin
                out[h] = min(out.get(h, Decimal("1e9")), Decimal(it.total))
            rank = {h: into[h] + out[h] for h in into if h in out}
        for hub in sorted(rank, key=rank.get)[:req.follow_up_hubs]:
            if budget.left < 2 + reserve:
                res.notes.append(f"Follow-up for {hub} skipped to stay within {cap} searches.")
                break
            a = search("hub_follow_up_first", req.trip(to=hub), lambda it: _from_to(it, req.from_, hub))
            arrivals = [it for it in legs1.values() if it.segments[-1].destination == hub] + a
            b = search("hub_follow_up_second", req.trip(frm=hub, day=_arrival_date(arrivals, req.date)),
                       lambda it: _from_to(it, hub, req.to))
            legs1 |= {it.key: it for it in a}
            legs2 |= {it.key: it for it in b}
        valid, _, _ = build_all()

    # Seller lists for the finalists: best one-ticket, baseline, then combos that could win.
    def verify(it: Itinerary, trip: TripRequest) -> bool:
        if it.sellers_checked:
            return True
        if not it.booking_token or budget.left <= 0:
            return False
        _, rep = svc.sellers(trip, it.booking_token, it=it)
        budget.spent += rep.calls
        res.search_log.append(StepLog(step="sellers", query=it.key, status=rep.status, searches=rep.calls,
                                      found=len(it.sellers), note=rep.note))
        return it.sellers_checked

    def one_key(o: tuple[Itinerary, Date]) -> tuple:
        cost, ok = combos.ticket_cost(o[0], req.checked_bags)
        return (cost, not ok)

    one_ticket.sort(key=one_key)
    if one_ticket:
        it, d = one_ticket[0]
        verify(it, req.trip(day=d))
        nonstops = sorted([o for o in one_ticket if o[0].stops == 0], key=one_key)
        if nonstops:
            verify(nonstops[0][0], req.trip(day=nonstops[0][1]))
        one_ticket.sort(key=one_key)   # seller prices can change the order
        if req.checked_bags and not combos.ticket_cost(one_ticket[0][0], req.checked_bags)[1]:
            # R13: keep the cheapest option with a confirmed full cost in the shortlist too.
            for it, d in one_ticket[1:3]:
                if budget.left <= (2 if valid else 0):
                    break
                verify(it, req.trip(day=d))
            one_ticket.sort(key=one_key)
    best_one = one_ticket[0] if one_ticket else None
    best_one_cost = combos.ticket_cost(best_one[0], req.checked_bags)[0] if best_one else None

    winner: Optional[combos.Combo] = None
    checked_combo: Optional[combos.Combo] = None
    why_not = ""
    for c in valid[:3]:
        if not combos.wins(svc.s, Decimal(c.true_total), best_one_cost):
            why_not = why_not or (f"best combo {c.true_total} is not at least {svc.s.combo_min_usd:.0f} and "
                                  f"{svc.s.combo_min_pct:.0f}% below the best one ticket {best_one_cost}")
            break
        if budget.left < sum(not t.sellers_checked for t in c.tickets):
            why_not = "no searches left to verify the combo's sellers"
            break
        a, b = c.tickets
        ok = verify(a, req.trip(to=a.segments[-1].destination)) and \
            verify(b, req.trip(frm=b.segments[0].origin, day=Date.fromisoformat(b.segments[0].departs_local[:10])))
        if not ok:
            why_not = "seller list for a combo ticket not available"
            continue
        again, _, _ = combos.build(svc.s, [a], [b], req.checked_bags, req.stopover_ok)
        if not again:
            why_not = "combo failed the connection check after the seller update"
            continue
        checked_combo = again[0]
        if req.checked_bags and not checked_combo.cost_complete:
            why_not = "bag fee not confirmed on both tickets (R13)"
            continue
        if combos.wins(svc.s, Decimal(checked_combo.true_total), best_one_cost):
            winner = checked_combo
            break
        why_not = f"after seller check the combo costs {checked_combo.true_total}, not enough below {best_one_cost}"
    if valid and not winner and not why_not:
        why_not = "no combo could be verified"
    if not valid and not why_not:
        why_not = "no valid separate-ticket pairing was found" if groups else "separate tickets not tried"

    # Log every pairing tried (D30).
    valid, summary, log = build_all()
    svc.store.log_combos(run_id, log)

    # Results.
    options: list[WayOption] = []
    if best_one:
        options.append(_one(best_one[0], req, best_one[1], best_one[0].sellers_checked))
    ns_sorted = sorted([o for o in one_ticket if o[0].stops == 0], key=one_key)
    baseline = _one(ns_sorted[0][0], req, ns_sorted[0][1], ns_sorted[0][0].sellers_checked) if ns_sorted else \
        (options[0] if options else None)
    res.baseline_kind = ("nonstop" if ns_sorted else "cheapest_one_ticket") if baseline else None
    if ns_sorted and ns_sorted[0][0].key != (best_one[0].key if best_one else None):
        options.append(baseline)
    if req.checked_bags and options and not options[0].cost_complete:
        full = next((o for o in one_ticket if combos.ticket_cost(o[0], req.checked_bags)[1]), None)
        if full and full[0].key not in {o.itinerary.key for o in options if o.itinerary}:
            options.append(_one(full[0], req, full[1], full[0].sellers_checked))
    winner_day = None
    if winner:
        winner_day = Date.fromisoformat(winner.tickets[0].segments[0].departs_local[:10])
        options.append(_combo_opt(winner, winner_day))
    options.sort(key=lambda o: (Decimal(o.true_total), not o.cost_complete))
    res.options = options
    if winner:
        res.best = _combo_opt(winner, winner_day)
    elif options:
        res.best = next((o for o in options if o.kind != "separate_tickets"), None)
    res.baseline = baseline
    if res.best and res.baseline and res.best.cost_complete and res.baseline.cost_complete:
        res.saving_vs_baseline = f"{Decimal(res.baseline.true_total) - Decimal(res.best.true_total):.2f}"
    elif res.best and res.baseline:
        res.notes.append("No saving is stated because a bag fee is not confirmed on the best option or the baseline (R13).")
    if res.best and res.best.kind == "separate_tickets":
        res.notes.append("The best way is separate tickets; show its warnings and the one-ticket option beside it.")
    if res.baseline_kind == "cheapest_one_ticket":
        res.notes.append("This route has no nonstop on this date; the baseline is the cheapest one-ticket trip.")
    if any(not o.cost_complete for o in options):
        res.notes.append("Options with cost_complete=false miss a bag fee: show 'bag fee not confirmed' and no saving badge.")
    res.combo_summary = summary | {
        "hubs_tried": hubs_tried, "best_combo_total": valid[0].true_total if valid else None,
        "best_combo_hub": valid[0].connection.hub_in if valid else None,
        "checked_combo_total": checked_combo.true_total if checked_combo else None,
        "combo_won": winner is not None, "why_not": "" if winner else why_not,
        "note": "Losing combos are for the log only; do not show them to the traveller (D20)."}
    compared = len({it.key for it, _ in one_ticket}) + summary["valid"]
    res.work_summary = {"options_compared": compared, "one_ticket_options": len(one_ticket),
                        "pairs_tried": summary["pairs_tried"], "hubs_tried": len(hubs_tried),
                        "dates_tried": 1 + len(req.nearby_dates), "searches_used": budget.spent,
                        "search_cap": cap}
    finished = [s for s in res.search_log if s.step != "sellers"]
    if res.best:
        res.status = Status.SUCCESS
    elif finished and finished[0].status not in (Status.SUCCESS, Status.NO_OFFERS):
        res.status = finished[0].status
    else:
        res.status = Status.NO_OFFERS
    if svc.sample:
        res.notes.append("Sample mode: saved LAX to Madrid data whatever the route; hub searches return no "
                         "matching flights, so combos only appear with live prices.")
    res.promotion_leads = svc.leads_for(main_trip)
    return res

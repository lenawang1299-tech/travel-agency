"""Shared state of one trip search: the search budget, every price-service result, the candidate
options and the deterministic checks (baseline, win rule, grounding). Agents read from it through
tools; only code writes numbers into it."""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Callable

from . import config
from .combos import build_combos, combo_wins, ticket_cost
from .price_client import NeedsClarification, PriceClient

OK_STATUSES = {"success", "no_offers"}


class BudgetExceeded(Exception):
    pass


@dataclass
class Session:
    prices: PriceClient
    trip: dict = field(default_factory=dict)      # checked TripRequest body for the main route
    origins: list[str] = field(default_factory=list)
    destinations: list[str] = field(default_factory=list)
    stopover_ok: bool = False
    budget: int = config.SEARCH_BUDGET
    used: int = 0
    run_id: str = field(default_factory=lambda: "run_" + uuid.uuid4().hex[:10])
    searches: dict = field(default_factory=dict)  # "S1" -> {request, purpose, result}
    combos: dict = field(default_factory=dict)    # "C1" -> combo
    combo_summary: dict = field(default_factory=dict)
    checked: dict = field(default_factory=dict)   # ref -> risk checker verdict
    progress: list[str] = field(default_factory=list)
    on_progress: Callable[[str], None] | None = None
    sample_data: bool = False
    trip_ok: bool = False

    # ------------------------------------------------------------ progress (D29)
    def say(self, text: str) -> None:
        self.progress.append(text)
        if self.on_progress:
            self.on_progress(text)

    # ------------------------------------------------------------ check and search
    def check_trip(self, trip: dict) -> dict:
        try:
            self.prices.check_trip(trip)
        except NeedsClarification as e:
            self.trip_ok = False
            return {"status": "needs_clarification", "problems": e.problems}
        self.trip, self.trip_ok = trip, True
        leg = trip["legs"][0]
        self.origins = leg["from"].split(",")
        self.destinations = leg["to"].split(",")
        return {"status": "ok"}

    @staticmethod
    def estimate(req: dict) -> int:
        """Worst-case SerpApi searches for one request (docs/price-service-quickstart.md)."""
        base = {"one_way": 1, "return": 2, "multi_city": len(req["legs"])}[req.get("trip_type", "one_way")]
        sellers = req.get("sellers_for_top", 1) if req.get("with_sellers", True) else 0
        return base + sellers

    def search(self, req: dict, purpose: str) -> dict:
        if not self.trip_ok:
            raise NeedsClarification({"message": "check_trip must pass before any search", "problems": []})
        cost = self.estimate(req)
        if self.used + cost > self.budget:
            raise BudgetExceeded(f"search needs up to {cost}, only {self.budget - self.used} of {self.budget} left")
        res = self.prices.search(req)
        self.sample_data = self.sample_data or res.get("sample_data", False)
        # Live: count what the service says it spent (0 when cached). Sample: count the estimate.
        self.used += cost if res.get("sample_data") else res.get("searches_used", cost)
        sid = f"S{len(self.searches) + 1}"
        leg = req["legs"][0]
        want_from, want_to = set(leg["from"].split(",")), set(leg["to"].split(","))
        kept, dropped = [], 0
        for it in res.get("itineraries", []):
            segs = it.get("segments") or []
            if segs and segs[0]["origin"] in want_from and segs[-1]["destination"] in want_to and it.get("complete", True):
                kept.append(it)
            else:
                dropped += 1  # result does not match the request (e.g. sample data): never used
        res["itineraries"] = kept
        self.searches[sid] = {"request": req, "purpose": purpose, "result": res, "dropped": dropped}
        return {"search_id": sid, "status": res.get("status"), "searches_used_so_far": self.used,
                "budget_left": self.budget - self.used, "dropped_not_matching": dropped,
                "options": [self.brief(f"{sid}:{it['id']}", it) for it in kept[:8]],
                "price_level": (res.get("insights") or {}).get("price_level"),
                "data_warnings": res.get("data_warnings", [])}

    # ------------------------------------------------------------ lookups
    def itinerary(self, ref: str) -> dict | None:
        sid, _, iid = ref.partition(":")
        s = self.searches.get(sid)
        if not s:
            return None
        return next((it for it in s["result"]["itineraries"] if it["id"] == iid), None)

    def bags(self) -> int:
        return int(self.trip.get("checked_bags", 0))

    def brief(self, ref: str, it: dict) -> dict:
        cost, complete = ticket_cost(it, self.bags())
        s = it["segments"]
        return {"ref": ref, "route": " > ".join([s[0]["origin"]] + [x["destination"] for x in s]),
                "departs": s[0]["departs_local"], "arrives": s[-1]["arrives_local"], "stops": it["stops"],
                "carriers": it["carriers"], "duration_min": it.get("duration_min"),
                "ticket_price": it["total"], "true_total": str(cost), "bag_cost_known": complete}

    def all_refs(self, a: set[str], b: set[str]) -> list[tuple[str, dict]]:
        out = []
        for sid, s in self.searches.items():
            for it in s["result"]["itineraries"]:
                seg = it["segments"]
                if seg[0]["origin"] in a and seg[-1]["destination"] in b:
                    out.append((f"{sid}:{it['id']}", it))
        return out

    def one_ticket(self) -> list[tuple[str, dict]]:
        """Every one-ticket trip found on the traveller's own route, de-duplicated, cheapest first."""
        seen, out = set(), []
        for ref, it in self.all_refs(set(self.origins), set(self.destinations)):
            if it["key"] in seen:
                continue
            seen.add(it["key"])
            out.append((ref, it))
        out.sort(key=lambda x: ticket_cost(x[1], self.bags())[0])
        return out

    # ------------------------------------------------------------ combos
    def build_combos(self, hubs: list[str]) -> dict:
        hubs = [h.strip().upper() for h in hubs]
        first = self.all_refs(set(self.origins), set(hubs))
        second = self.all_refs(set(hubs), set(self.destinations))
        valid, summary = build_combos(first, second, self.bags(), self.stopover_ok,
                                      config.LOG_DIR / "combos.jsonl", self.run_id)
        start = len(self.combos)
        for i, c in enumerate(valid[:10]):
            self.combos[f"C{start + i + 1}"] = c
        self.combo_summary = {k: self.combo_summary.get(k, 0) + v if isinstance(v, int) else v
                              for k, v in summary.items()}
        return {"summary": summary, "best": [{"ref": f"C{start + i + 1}", **c} for i, c in enumerate(valid[:5])]}

    # ------------------------------------------------------------ baseline and candidates
    def baseline(self) -> dict | None:
        """D21: the cheapest nonstop on the route; else the cheapest one-ticket trip, labelled."""
        ones = self.one_ticket()
        nonstop = [x for x in ones if x[1]["stops"] == 0]
        pick, kind = (nonstop[0], "nonstop") if nonstop else ((ones[0], "no_nonstop_on_route") if ones else (None, None))
        if not pick:
            return None
        ref, it = pick
        cost, complete = ticket_cost(it, self.bags())
        return {"ref": ref, "kind": kind, "true_total": str(cost), "cost_complete": complete,
                "currency": it.get("currency", "USD")}

    def candidates(self) -> list[dict]:
        """What the Risk checker sees: top one-ticket trips, the baseline, and combos that win (R10)."""
        ones = self.one_ticket()
        best_one = ticket_cost(ones[0][1], self.bags())[0] if ones else None
        out, refs = [], set()
        base = self.baseline()
        # Also keep the cheapest trip whose full cost (with bags) is confirmed, and the baseline.
        complete = [x for x in ones if ticket_cost(x[1], self.bags())[1]][:1]
        for ref, it in ones[:6] + complete + ([(base["ref"], self.itinerary(base["ref"]))] if base else []):
            if ref in refs:
                continue
            refs.add(ref)
            b = self.brief(ref, it)
            out.append({"ref": ref, "kind": "one_ticket", "true_total": b["true_total"],
                        "cost_complete": b["bag_cost_known"], "summary": b,
                        "flags": [] if b["bag_cost_known"] else ["bag_fee_unknown"],
                        "is_baseline": bool(base and ref == base["ref"]), "eligible": True})
        for cref, c in self.combos.items():
            total = Decimal(c["true_total"])
            wins = combo_wins(total, best_one)
            # Plan 4.4: never claim a saving from an incomplete cost (unknown bag fee).
            eligible = wins and (c["cost_complete"] or self.bags() == 0)
            out.append({"ref": cref, "kind": "separate_tickets", "true_total": c["true_total"],
                        "cost_complete": c["cost_complete"], "connection": c["connection"],
                        "tickets": [self.brief(r, self.itinerary(r)) for r in c["tickets"]],
                        "flags": c["flags"], "is_baseline": False, "eligible": eligible,
                        "not_eligible_reason": "" if eligible else
                        ("does not beat the best one ticket by $50 and 10%" if not wins else "bag fee unknown")})
        return out

    def known_amounts(self) -> set[Decimal]:
        """Every amount an answer may quote: prices from the service and totals/savings code computed."""
        amts: set[Decimal] = set()
        for s in self.searches.values():
            for it in s["result"]["itineraries"]:
                for k in ("total", "total_with_bags"):
                    if it.get(k):
                        amts.add(Decimal(it[k]))
                for sel in it.get("sellers", []):
                    for k in ("price", "checked_bag_fee", "price_with_bags"):
                        if sel.get(k):
                            amts.add(Decimal(sel[k]))
            ins = s["result"].get("insights") or {}
            for k in ("lowest_price", "typical_low", "typical_high"):
                if ins.get(k):
                    amts.add(Decimal(ins[k]))
        for c in self.combos.values():
            amts.add(Decimal(c["true_total"]))
            amts.update(Decimal(x) for x in c["ticket_costs"])
        base = self.baseline()
        if base:
            b = Decimal(base["true_total"])
            for c in self.candidates():
                t = Decimal(c["true_total"])
                amts.add(t)
                amts.add(b - t)
        return amts


MONEY = re.compile(r"(?:\$|USD\s?)\s?(\d[\d,]*(?:\.\d{1,2})?)")


def ungrounded_amounts(text: str, known: set[Decimal]) -> list[str]:
    """Grounding check: every dollar amount in AI-written text must exist in the data (within $1)."""
    bad = []
    for m in MONEY.finditer(text):
        v = Decimal(m.group(1).replace(",", ""))
        if not any(abs(v - k) <= 1 for k in known):
            bad.append(m.group(0))
    return bad

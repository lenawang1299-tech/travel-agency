"""Quote contract shared by every adapter (product plan, Section 8)."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Outcome(str, Enum):
    SUCCESS = "success"
    NO_OFFERS = "no_offers"
    UNSUPPORTED = "unsupported"
    BLOCKED = "blocked"
    TIMEOUT = "timeout"
    RATE_LIMITED = "rate_limited"
    ERROR = "error"


class Challenge(str, Enum):
    NONE = "none"
    CAPTCHA = "captcha"
    JS_CHALLENGE = "js_challenge"
    ACCESS_DENIED = "access_denied"
    LOGIN_WALL = "login_wall"
    EMPTY_SUSPECTED = "empty_results_suspected"
    OTHER = "other"


@dataclass
class Slice:
    origin: str
    destination: str
    date: str  # YYYY-MM-DD


@dataclass
class QuoteRequest:
    query_id: str
    type: str  # one_way | return | multi_city | rail
    slices: list[Slice]
    adults: int = 1
    cabin: str = "economy"
    checked_bags: int = 0
    currency: str = "USD"
    timeout_s: float = 60.0

    @classmethod
    def from_dict(cls, d: dict) -> "QuoteRequest":
        return cls(
            query_id=d["id"],
            type=d["type"],
            slices=[Slice(s["from"], s["to"], str(s["date"])) for s in d["slices"]],
            checked_bags=int(d.get("checked_bags", 0)),
        )


@dataclass
class Segment:
    origin: str
    destination: str
    departs_local: str  # ISO local time as the source gave it
    arrives_local: str
    carrier: str
    flight_number: str
    origin_tz: Optional[str] = None
    destination_tz: Optional[str] = None


@dataclass
class Offer:
    source_id: str
    total: str  # decimal string, never a float
    currency: str
    segments: list[Segment]
    passengers: int
    # "included", "not_included", or "unknown". Unknown is valid; guessing is not.
    checked_bag_status: str = "unknown"
    taxes: Optional[str] = None
    booking_groups: int = 1
    conditions: dict = field(default_factory=dict)
    offer_ref: Optional[str] = None  # for re-checking the same offer later
    retrieved_at_utc: str = ""


@dataclass
class AttemptResult:
    outcome: Outcome
    offers: list[Offer] = field(default_factory=list)
    challenge: Challenge = Challenge.NONE
    http_status: Optional[int] = None
    latency_s: float = 0.0
    cost_usd: float = 0.0
    evidence_path: str = ""
    notes: str = ""

    @property
    def cheapest(self) -> Optional[Offer]:
        from decimal import Decimal

        return min(self.offers, key=lambda o: Decimal(o.total), default=None)

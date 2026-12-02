"""Data shapes shared by the agents. Prices always come from tool data, never from the model."""
from __future__ import annotations

from pydantic import BaseModel, Field


class FlightOption(BaseModel):
    option_id: str
    price_usd: float
    carriers: list[str]
    flight_numbers: list[str]
    stops: int
    duration_min: int
    departs: str
    arrives: str


class SellerOffer(BaseModel):
    seller: str
    price_usd: float
    airline_direct: bool
    baggage: list[str] = []


class Pick(BaseModel):
    option_id: str = Field(description="Must be an option_id returned by search_flights")
    seller: str = Field(description="Must be a seller returned by get_seller_prices for this option")
    price_usd: float = Field(description="Copy the seller's price exactly")
    why: str = Field(description="One short sentence for the traveller")


class DealReport(BaseModel):
    verdict: str = Field(description="One of: great_deal, fair, wait")
    picks: list[Pick] = Field(description="Best 1 to 3 choices, cheapest sensible first")
    whatsapp_text: str = Field(description="Under 600 characters, plain text, no links")


def grounding_errors(report: DealReport, options: dict[str, FlightOption],
                     sellers: dict[str, list[SellerOffer]]) -> list[str]:
    """Reject any pick whose option, seller or price is not in the tool data."""
    errs = []
    if report.verdict not in {"great_deal", "fair", "wait"}:
        errs.append(f"bad verdict {report.verdict!r}")
    for p in report.picks:
        if p.option_id not in options:
            errs.append(f"unknown option {p.option_id}")
            continue
        # One seller can list several fares for the same flights (e.g. Basic, Main, Premium),
        # so keep every price per seller and accept the pick if it matches any of them.
        offers: dict[str, list[float]] = {}
        for o in sellers.get(p.option_id, []):
            offers.setdefault(o.seller, []).append(o.price_usd)
        if not offers:  # no seller lookup: price must match the search price
            if abs(options[p.option_id].price_usd - p.price_usd) > 0.5:
                errs.append(f"{p.option_id}: price {p.price_usd} not {options[p.option_id].price_usd}")
        elif p.seller not in offers:
            errs.append(f"{p.option_id}: unknown seller {p.seller}")
        elif not any(abs(price - p.price_usd) <= 0.5 for price in offers[p.seller]):
            listed = ", ".join(f"{x:g}" for x in offers[p.seller])
            errs.append(f"{p.option_id}/{p.seller}: price {p.price_usd} not one of {listed}")
    if len(report.whatsapp_text) > 600:
        errs.append("whatsapp_text too long")
    return errs

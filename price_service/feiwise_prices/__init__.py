"""Flywise price service: trip in, normalized flight prices and where to buy out.

Quick use from Python:

    from feiwise_prices import search_prices
    result = search_prices({"trip_type": "one_way",
                            "legs": [{"from": "LAX", "to": "MAD", "date": "2027-02-10"}]})
    print(result.cheapest.total, result.cheapest.sellers[0].name)

See docs/price-service.md for the full contract and the HTTP API.
"""
from .checks import Clarification, NeedsClarification
from .config import Settings
from .models import (Itinerary, Leg, PriceResult, PromotionLead, Segment, Seller, SourceReport, Status,
                     TripRequest)
from .service import PriceService

_default: PriceService | None = None


def default_service() -> PriceService:
    global _default
    if _default is None:
        _default = PriceService.from_env()
    return _default


def search_prices(trip: dict | TripRequest, max_age_s: float | None = None) -> PriceResult:
    """Price a trip with settings from the environment. See TripRequest for the fields.

    Raises NeedsClarification (e.problems lists what to ask the traveller) for a bad trip."""
    return default_service().search(trip, max_age_s)


__all__ = ["PriceService", "Settings", "TripRequest", "Leg", "PriceResult", "Itinerary", "Segment", "Seller",
           "SourceReport", "Status", "PromotionLead", "search_prices", "default_service",
           "NeedsClarification", "Clarification"]

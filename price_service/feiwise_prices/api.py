"""HTTP API. Start with:  uvicorn feiwise_prices.api:app --port 8000   (from price_service/)

Interactive docs at http://localhost:8000/docs once running.
"""
from __future__ import annotations

import html
from typing import Optional
from urllib.parse import parse_qsl, urlparse

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from .checks import Clarification, NeedsClarification, from_validation_error
from .compare import CompareRequest, CompareResult
from .models import Itinerary, PriceResult, PromotionLead, PromotionReport, TripRequest
from .service import PriceService

app = FastAPI(title="Flywise price service", version="1.0.0",
              description="Trip in, flight prices and where to buy out. See docs/price-service.md.")
_svc: Optional[PriceService] = None


def svc() -> PriceService:
    global _svc
    if _svc is None:
        _svc = PriceService.from_env()
    return _svc


def set_service(s: PriceService) -> None:
    """For tests and embedding: use this service instead of one built from the environment."""
    global _svc
    _svc = s


@app.exception_handler(NeedsClarification)
def _needs_clarification(request: Request, exc: NeedsClarification):
    return JSONResponse(exc.body().model_dump(), status_code=422)


@app.exception_handler(RequestValidationError)
def _invalid_request(request: Request, exc: RequestValidationError):
    """Same shape as NeedsClarification, so callers handle one kind of 422."""
    body = Clarification(problems=from_validation_error(exc.errors()))
    return JSONResponse(body.model_dump(), status_code=422)


CLARIFY = {422: {"model": Clarification, "description": "The trip cannot be searched as given; ask the traveller"}}


def auth(x_api_key: Optional[str] = Header(None)) -> None:
    need = svc().s.api_key
    if need and x_api_key != need:
        raise HTTPException(401, "missing or wrong X-API-Key")


class TrackRequest(BaseModel):
    trip: TripRequest
    label: str = Field("", description="Free text shown back in events, e.g. the user's name for the trip")
    target_price: Optional[float] = Field(None, description="Alert when the whole-trip price is at or below this")
    check_interval_hours: Optional[float] = Field(None, description="Default CHECK_INTERVAL_HOURS (6)")
    expires_on: Optional[str] = Field(None, description="YYYY-MM-DD; default the first travel date")
    min_drop_usd: Optional[float] = None
    min_drop_pct: Optional[float] = None
    check_now: bool = Field(True, description="Run the first check immediately (sets the baseline price)")


class TrackPatch(BaseModel):
    status: Optional[str] = Field(None, description="active, paused, stopped or booked")
    label: Optional[str] = None
    target_price: Optional[float] = None
    check_interval_hours: Optional[float] = None
    expires_on: Optional[str] = None
    min_drop_usd: Optional[float] = None
    min_drop_pct: Optional[float] = None


@app.get("/health")
def health(account: bool = Query(False, description="Also fetch SerpApi's own usage count for the key")) -> dict:
    return {"ok": True} | svc().health(account)


@app.post("/v1/search", response_model=PriceResult, responses=CLARIFY, dependencies=[Depends(auth)])
def search(trip: TripRequest, max_age_s: Optional[float] = Query(None, description="0 forces a fresh search")):
    return svc().search(trip, max_age_s)


@app.post("/v1/check-trip", responses=CLARIFY, dependencies=[Depends(auth)])
def check_trip(trip: TripRequest) -> dict:
    """Validate a trip without searching (spends no quota). 200 = ready to search; 422 = ask the traveller."""
    t = svc().validate(trip)
    return {"status": "ok", "trip": t.model_dump(mode="json", by_alias=True)}


@app.post("/v1/compare", response_model=CompareResult, responses=CLARIFY, dependencies=[Depends(auth)])
def compare(body: CompareRequest):
    """Compare every way to fly a one-way trip (nonstop, one ticket with stops, nearby dates, separate tickets
    through hubs) and return the cheapest, with the nonstop baseline beside it. Up to COMPARE_MAX_SEARCHES (18)
    searches; `plan_only: true` shows the plan for free."""
    return svc().compare(body)


class CombosRequest(BaseModel):
    first: list[Itinerary] = Field(description="Itineraries to the hub (from /v1/search results)", max_length=60)
    second: list[Itinerary] = Field(description="Itineraries from the hub", max_length=60)
    checked_bags: int = Field(0, ge=0, le=2)
    stopover_ok: bool = False


@app.post("/v1/combos", dependencies=[Depends(auth)])
def build_combos(body: CombosRequest) -> dict:
    """Pair every first-leg itinerary with every second-leg one under the connection rules (R12). No quota.
    Returns valid combos cheapest first and logs every pair tried (GET /v1/combos/log/{run_id})."""
    return svc().build_combos(body.first, body.second, body.checked_bags, body.stopover_ok)


@app.get("/v1/combos/log/{run_id}", dependencies=[Depends(auth)])
def combo_log(run_id: str) -> list[dict]:
    """Every pairing tried in a /v1/compare or /v1/combos run, kept or rejected, with the reason."""
    return svc().store.combo_log(run_id)


class SellersRequest(BaseModel):
    trip: TripRequest = Field(description="The one-way trip the itinerary came from (same as its search)")
    booking_token: str = Field(min_length=10, max_length=4000)


@app.post("/v1/sellers", dependencies=[Depends(auth)])
def sellers(body: SellersRequest) -> dict:
    """Seller list (prices, bag fees, fare rules, buy links) for one itinerary's booking_token. 1 search."""
    it, rep = svc().sellers(body.trip, body.booking_token)
    return {"status": rep.status.value, "note": rep.note, "searches_used": rep.calls,
            "itinerary": it.model_dump(mode="json") if it else None}


@app.get("/v1/promotions", response_model=list[PromotionLead], dependencies=[Depends(auth)])
def promotions(places: Optional[str] = Query(None, description="Comma-separated airport codes or city names")):
    return svc().promotions([p.strip() for p in places.split(",") if p.strip()] if places else None)


class ScanRequest(BaseModel):
    text: str = Field(description="Page text (markdown or plain) the caller fetched itself", max_length=500_000)
    places: Optional[list[str]] = Field(None, description="Keep only leads naming these airport codes or cities")
    name: str = "submitted text"


@app.post("/v1/promotions/scan", dependencies=[Depends(auth)])
def scan(body: ScanRequest) -> dict:
    """Extract fare leads from text you already have; flags instruction-like text (prompt injection). No quota."""
    return svc().scan_page(body.text, body.places, body.name)


@app.get("/v1/sites", dependencies=[Depends(auth)])
def sites(country: Optional[str] = Query(None, description="Destination country code, e.g. ES")) -> list[dict]:
    """Approved sale and deal pages, optionally only those useful for a destination country (D27)."""
    return svc().approved_sites(country)


class ReadPageRequest(BaseModel):
    site_id: str = Field(description="An id from GET /v1/sites. Other URLs are refused")
    places: Optional[list[str]] = Field(None, description="Keep only leads naming these airport codes or cities")
    force: bool = Field(False, description="Read again even if read within PROMO_REFRESH_HOURS (site limits still apply)")


@app.post("/v1/pages/read", dependencies=[Depends(auth)])
def read_page(body: ReadPageRequest) -> dict:
    """Read one approved page with Crawl4AI or Firecrawl and return fare leads, with instruction-like text flagged."""
    try:
        return svc().read_page(body.site_id, body.places, body.force)
    except KeyError:
        raise HTTPException(404, "not an approved site; see GET /v1/sites")


@app.post("/v1/promotions/refresh", response_model=list[PromotionReport], dependencies=[Depends(auth)])
def refresh_promotions(force: bool = False):
    return svc().refresh_promotions(force=force)


@app.post("/v1/tracking", responses=CLARIFY, dependencies=[Depends(auth)])
def track(body: TrackRequest) -> dict:
    return svc().track(body.trip, body.label, body.target_price, body.check_interval_hours, body.expires_on,
                       body.min_drop_usd, body.min_drop_pct, body.check_now)


@app.get("/v1/tracking", dependencies=[Depends(auth)])
def list_tracking(status: Optional[str] = None) -> list[dict]:
    return svc().store.list_tracking(status)


@app.get("/v1/tracking/{tid}", dependencies=[Depends(auth)])
def get_tracking(tid: str) -> dict:
    t = svc().store.get_tracking(tid)
    if not t:
        raise HTTPException(404, "no such tracking id")
    return t


@app.patch("/v1/tracking/{tid}", dependencies=[Depends(auth)])
def patch_tracking(tid: str, body: TrackPatch) -> dict:
    try:
        t = svc().update_tracking(tid, **body.model_dump(exclude_none=True))
    except ValueError as e:
        raise HTTPException(422, str(e))
    if not t:
        raise HTTPException(404, "no such tracking id")
    return t


@app.get("/v1/tracking/{tid}/history", dependencies=[Depends(auth)])
def history(tid: str) -> list[dict]:
    return svc().history(tid)


@app.post("/v1/tracking/{tid}/check", dependencies=[Depends(auth)])
def check_now(tid: str) -> list[dict]:
    t = svc().store.get_tracking(tid)
    if not t:
        raise HTTPException(404, "no such tracking id")
    return svc().check(t)


@app.post("/v1/jobs/run-due", dependencies=[Depends(auth)])
def run_due(refresh_promotions: bool = True) -> dict:
    """Call from a scheduler every 15 to 60 minutes. Checks trips that are due and refreshes stale promo pages."""
    out = svc().run_due_checks()
    if refresh_promotions:
        out["promotions"] = [r.model_dump(mode="json") for r in svc().refresh_promotions()]
    return out


@app.get("/v1/events", dependencies=[Depends(auth)])
def events(pending: bool = True, tracking_id: Optional[str] = None) -> list[dict]:
    return svc().events(pending, tracking_id)


@app.post("/v1/events/{eid}/ack", dependencies=[Depends(auth)])
def ack(eid: str) -> dict:
    if not svc().ack_event(eid):
        raise HTTPException(404, "no such event")
    return {"ok": True}


@app.get("/go/{link_id}", response_class=HTMLResponse)
def go(link_id: str):
    """Public: opens a seller's page for the flight (Google's links are form posts, not plain links)."""
    link = svc().link(link_id)
    if not link:
        raise HTTPException(404, "link expired or unknown; search again")
    host = urlparse(link["url"]).hostname or ""
    if not (host == "google.com" or host.endswith(".google.com")):
        raise HTTPException(400, "refusing to forward outside google.com")
    fields = "".join(f'<input type="hidden" name="{html.escape(k)}" value="{html.escape(v)}">'
                     for k, v in parse_qsl(link["post_data"] or "", keep_blank_values=True))
    seller = html.escape(link.get("seller") or "the seller")
    return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Opening {seller}</title></head><body style="font-family:sans-serif;padding:2em">
<p>Opening {seller}… Flywise does not sell tickets; you will book on their site.</p>
<form id="f" method="POST" action="{html.escape(link['url'])}">{fields}<button type="submit">Continue</button></form>
<script>document.getElementById('f').submit()</script></body></html>"""

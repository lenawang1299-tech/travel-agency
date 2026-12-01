"""Sample mode: replays real SerpApi responses saved in samples/, so the website and agents
can be built and tested without API keys and without spending searches.

Prices in sample mode are real but old (captured 2026-12-01) and the route in the answer
does not change with the request. Results say `sample_data: true`.
"""
from __future__ import annotations

import json
from pathlib import Path

from .models import Status
from .sources.promos import Fetched, Page
from .sources.serpapi import Reply

DIR = Path(__file__).resolve().parent / "samples"


def _load(name: str) -> dict | None:
    p = DIR / name
    return json.loads(p.read_text()) if p.exists() else None


def serpapi_fetcher(params: dict) -> Reply:
    kind = {"1": "return", "2": "one_way", "3": "multi_city"}[params.get("type", "2")]
    if "booking_token" in params:
        name = f"{kind}_sellers.json"
    elif "departure_token" in params:
        name = f"{kind}_step2.json"
    else:
        name = f"{kind}_search.json"
    data = _load(name)
    if data is None:
        return Reply(Status.UNSUPPORTED, note=f"no sample saved for {kind} ({name})")
    return Reply(Status.SUCCESS, data)


def page_fetcher(page: Page) -> Fetched:
    p = DIR / f"promo_{page.id}.md"
    if not p.exists():
        return Fetched(Status.UNSUPPORTED, via="sample", note="no sample saved for this page")
    return Fetched(Status.SUCCESS, p.read_text(), "sample")

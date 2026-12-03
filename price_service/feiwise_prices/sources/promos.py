"""Airline sale pages and deal sites, read with Firecrawl (hosted) or Crawl4AI (local browser).

Each page is fetched at most once per PROMO_REFRESH_HOURS, within the site limits in
limits.SiteLimiter. Fares found on a page are LEADS: a lead says "this page advertised
this price", never "this seat is available". Before telling a user, re-search the route
with the flight search and use that price.

Page text is untrusted data. It is only searched for prices; it is never treated as instructions.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Optional

import httpx

from ..models import Status

FIRECRAWL_URL = "https://api.firecrawl.dev/v1/scrape"


@dataclass
class Page:
    id: str
    name: str
    url: str
    tools: tuple[str, ...]      # order to try; results from Stage 2 and Stage 3 round 1
    wait_s: float = 0.0
    enabled: bool = True
    note: str = ""
    countries: tuple[str, ...] = ("*",)   # destination countries the page is useful for; "*" = anywhere


PAGES = [
    Page("iberia", "Iberia offers from Los Angeles", "https://www.iberia.com/us/cheap-flights/from-Los-Angeles",
         ("crawl4ai", "firecrawl"), wait_s=8, countries=("ES", "PT", "FR", "IT", "GB", "DE", "NL")),
    Page("british_airways", "British Airways offers", "https://www.britishairways.com/en-us/offers",
         ("firecrawl", "crawl4ai"), note="Crawl4AI sometimes hits a waiting room here",
         countries=("GB", "IE", "ES", "FR", "IT", "PT", "DE", "NL")),
    Page("air_france", "Air France deals", "https://wwws.airfrance.us/en/deals", ("crawl4ai", "firecrawl"), wait_s=8,
         countries=("FR", "ES", "IT", "PT", "DE", "NL", "GB")),
    Page("secret_flying", "Secret Flying", "https://www.secretflying.com", ("crawl4ai", "firecrawl")),
    Page("vueling", "Vueling cheap flights", "https://www.vueling.com/en/cheap-flights", ("firecrawl", "crawl4ai"),
         wait_s=8, note="fares in EUR; worked with both tools in Stage 3 rounds 4 to 9",
         countries=("ES", "FR", "IT", "PT", "GB", "NL", "DE")),
    Page("norse", "Norse Atlantic deals", "https://flynorse.com/en-US/deals", ("firecrawl",), enabled=False,
         note="site says all flights cancelled from 27 Nov 2026", countries=()),
]


@dataclass
class Fetched:
    status: Status
    text: str = ""
    via: str = ""
    note: str = ""


PageFetcher = Callable[[Page, str], Fetched]

# ------------------------------------------------------------------ fetching

_BLOCK = re.compile(r"captcha|verify (that )?you are (a )?human|are you a robot|just a moment\.\.\.|"
                    r"checking your browser|access denied|request blocked|pardon our interruption|"
                    r"experiencing high demand|you are (now )?in (the )?(line|queue)", re.I)


def looks_blocked(text: str) -> bool:
    """A short page with block wording is a block; long real pages may mention 'captcha' in scripts."""
    return len(text) < 6000 and bool(_BLOCK.search(text))


def firecrawl_fetch(api_key: str, timeout_s: float = 120.0) -> Callable[[Page], Fetched]:
    def fetch(page: Page) -> Fetched:
        body = {"url": page.url, "formats": ["markdown"], "onlyMainContent": True}
        if page.wait_s:
            body["waitFor"] = int(page.wait_s * 1000)
        try:
            r = httpx.post(FIRECRAWL_URL, headers={"Authorization": f"Bearer {api_key}"}, json=body, timeout=timeout_s)
        except httpx.TimeoutException:
            return Fetched(Status.TIMEOUT, via="firecrawl")
        except httpx.HTTPError as e:
            return Fetched(Status.ERROR, via="firecrawl", note=type(e).__name__)
        if r.status_code == 429:
            return Fetched(Status.RATE_LIMITED, via="firecrawl", note="Firecrawl rate limit or credits used up")
        if r.status_code in (401, 402, 403):
            return Fetched(Status.BLOCKED, via="firecrawl", note=f"Firecrawl HTTP {r.status_code}")
        try:
            data = r.json().get("data") or {}
        except ValueError:
            return Fetched(Status.ERROR, via="firecrawl", note="not JSON")
        site_status = (data.get("metadata") or {}).get("statusCode", r.status_code)
        text = data.get("markdown") or ""
        if (site_status and site_status >= 400) or looks_blocked(text):
            return Fetched(Status.BLOCKED, text, "firecrawl", f"site answered {site_status}")
        return Fetched(Status.SUCCESS, text, "firecrawl")

    return fetch


def crawl4ai_fetch(page: Page) -> Fetched:
    try:
        import asyncio

        from crawl4ai import AsyncWebCrawler, CrawlerRunConfig
    except ImportError:
        return Fetched(Status.UNSUPPORTED, via="crawl4ai", note="crawl4ai not installed")
    cfg = CrawlerRunConfig(wait_until="load", page_timeout=90_000,
                           delay_before_return_html=float(page.wait_s or 2), scan_full_page=True)

    async def run():
        async with AsyncWebCrawler() as c:
            return await c.arun(url=page.url, config=cfg)

    try:
        res = asyncio.run(run())
    except Exception as e:  # browser start-up problems, navigation errors
        return Fetched(Status.ERROR, via="crawl4ai", note=f"{type(e).__name__}: {str(e)[:120]}")
    text = str(res.markdown or "")
    code = res.status_code or (200 if res.success else 0)
    if not res.success or code >= 400 or looks_blocked(text):
        return Fetched(Status.BLOCKED if code in (401, 403, 429) or looks_blocked(text) else Status.ERROR,
                       text, "crawl4ai", f"site answered {code}")
    return Fetched(Status.SUCCESS, text, "crawl4ai")


# ------------------------------------------------------------------ extracting leads

_PRICE = re.compile(r"(?:(US\$|\$|USD\s?|€|EUR\s?|£|GBP\s?)\s?([0-9]{2,5}(?:[.,][0-9]{2})?))|"
                    r"(?:([0-9]{2,5}(?:[.,][0-9]{2})?)\s?(€|EUR|USD|£|\$))")
_CUR = {"$": "USD", "US$": "USD", "USD": "USD", "€": "EUR", "EUR": "EUR", "£": "GBP", "GBP": "GBP"}
_MD_LINK = re.compile(r"!?\[([^\]]{0,400}?)\]\([^)\s]*(?:\s+\"[^\"]*\")?\)", re.S)


def flatten(text: str) -> str:
    """Markdown from Firecrawl/Crawl4AI wraps cards in links that span lines; keep only the visible text."""
    text = re.sub(r"\\\s*\n", " ", text)          # markdown hard breaks ("\\" at line end)
    for _ in range(3):  # images inside links: [![alt](img) text](url)
        new = _MD_LINK.sub(lambda m: " ".join(m.group(1).split()), text)
        if new == text:
            break
        text = new
    return text


def clean(line: str) -> str:
    line = re.sub(r"\\(.)", r"\1", line)
    return " ".join(re.sub(r"[#*_>|`]+", " ", line).split())


def extract_leads(text: str, max_leads: int = 60) -> list[dict]:
    """Lines that carry a price, with the line before for context (route names usually sit there)."""
    lines = [clean(l) for l in flatten(text).splitlines()]
    lines = [l for l in lines if l]
    out, seen = [], set()
    for i, l in enumerate(lines):
        m = _PRICE.search(l)
        if not m or len(l) > 300:
            continue
        cur = _CUR.get((m.group(1) or m.group(4) or "").strip(), None)
        after = re.match(r"\s*([A-Z]{3})\b", l[m.end():])
        if after and after.group(1) not in ("USD",) and cur == "USD" and "$" in m.group(0):
            cur = after.group(1)  # "$199 CAD"
        amount = (m.group(2) or m.group(3) or "").replace(",", "")
        ctx = (lines[i - 1] + " — " + l) if i and len(lines[i - 1]) < 200 and not _PRICE.search(lines[i - 1]) else l
        if l in seen:
            continue
        seen.add(l)
        out.append({"text": ctx, "price": amount or None, "currency": cur})
        if len(out) >= max_leads:
            break
    return out


# City names for matching leads to trips. Leads name cities, trips use airport codes.
CITY = {
    "LAX": ["los angeles"], "SFO": ["san francisco"], "JFK": ["new york"], "EWR": ["new york", "newark"],
    "NYC": ["new york"], "IAD": ["washington"], "BOS": ["boston"], "ORD": ["chicago"], "SEA": ["seattle"],
    "MAD": ["madrid"], "BCN": ["barcelona"], "LHR": ["london"], "LGW": ["london"], "LON": ["london"],
    "CDG": ["paris"], "ORY": ["paris"], "PAR": ["paris"], "DUB": ["dublin"], "LIS": ["lisbon"],
    "FCO": ["rome"], "AMS": ["amsterdam"], "FRA": ["frankfurt"], "MUC": ["munich"], "AGP": ["malaga"],
    "SVQ": ["seville", "sevilla"], "VLC": ["valencia"], "PMI": ["palma", "mallorca"], "BIO": ["bilbao"],
    "NCE": ["nice"], "MAN": ["manchester"], "EDI": ["edinburgh"],
}


def places_for(codes: list[str]) -> list[str]:
    out = []
    for c in codes:
        out += [c.upper()] + CITY.get(c.upper(), [])
    return sorted(set(out))


def match(lead_text: str, places: list[str]) -> list[str]:
    """Airport codes match case-sensitively as whole words ("MAD", not "mad"); city names ignore case."""
    low = lead_text.lower()
    return [p for p in places
            if (re.search(rf"\b{p}\b", lead_text) if p.isupper() else re.search(rf"\b{re.escape(p)}\b", low))]

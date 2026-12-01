"""Promotion pages (group G): fetch a sale page as clean text for later extraction.

Tries, in order, whichever is available: hosted Firecrawl (if FIRECRAWL_API_KEY is
set), Crawl4AI (if installed), then a plain web request. The saved text is the
evidence; pulling out routes, dates, deadlines, codes and conditions is a separate,
checked step. Page text is untrusted data and is never treated as instructions.
"""
from __future__ import annotations

import os
import time

import httpx

from .. import log
from ..contract import AttemptResult, Challenge, Outcome
from ..detect import classify
from ..http import client

FIRECRAWL_URL = "https://api.firecrawl.dev/v1/scrape"  # confirm version on first real call


def _finish(src, method, text, status, t, cost=0.0) -> AttemptResult:
    ch = classify(status, text)
    ok = ch is Challenge.NONE and status and status < 400
    return AttemptResult(
        outcome=Outcome.SUCCESS if ok else Outcome.BLOCKED if ch is not Challenge.NONE else Outcome.ERROR,
        challenge=ch, http_status=status, latency_s=time.time() - t, cost_usd=cost,
        evidence_path=log.save_evidence(src["id"], "promo", method, text, "md"),
        notes=f"{len(text)} chars; extraction not yet verified",
    )


def via_firecrawl(src: dict) -> AttemptResult:
    t = time.time()
    body = {"url": src["url"], "formats": ["markdown"]}
    if src.get("wait_s"):  # pages that fill in prices by script after loading
        body["waitFor"] = int(src["wait_s"] * 1000)
    r = httpx.post(FIRECRAWL_URL, headers={"Authorization": f"Bearer {os.environ['FIRECRAWL_API_KEY']}"},
                   json=body, timeout=120)
    data = r.json().get("data", {}) if r.status_code < 400 else {}
    status = (data.get("metadata") or {}).get("statusCode", r.status_code)
    return _finish(src, "firecrawl", data.get("markdown", r.text), status, t)


def via_crawl4ai(src: dict) -> AttemptResult:
    import asyncio

    from crawl4ai import AsyncWebCrawler, CrawlerRunConfig

    cfg = CrawlerRunConfig()
    if src.get("wait_s"):  # let script-loaded prices appear, and scroll to load lazy cards
        cfg = CrawlerRunConfig(wait_until="load", page_timeout=90_000, delay_before_return_html=float(src["wait_s"]),
                               scan_full_page=True)

    async def run():
        async with AsyncWebCrawler() as c:
            return await c.arun(url=src["url"], config=cfg)

    t = time.time()
    res = asyncio.run(run())
    return _finish(src, "crawl4ai", str(res.markdown or ""), res.status_code or (200 if res.success else 0), t)


def via_http(src: dict) -> AttemptResult:
    t = time.time()
    with client() as c:
        r = c.get(src["url"])
    return _finish(src, "M1", r.text, r.status_code, t)


def available() -> list[tuple[str, callable]]:
    out = []
    if os.environ.get("FIRECRAWL_API_KEY"):
        out.append(("firecrawl", via_firecrawl))
    try:
        import crawl4ai  # noqa: F401
        out.append(("crawl4ai", via_crawl4ai))
    except ImportError:
        pass
    out.append(("M1", via_http))
    return out

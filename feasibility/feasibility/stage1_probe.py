"""Stage 1: can we reach each site at all, from this network, with each method?

One attempt per method per site: a plain web request (M1), then a headless browser
(M3) if Playwright is installed. No login, no cookies kept, no retries, no CAPTCHA
solving. Anything that looks like a challenge is logged as `blocked`.

    ORIGIN_NETWORK=cloud python -m feasibility.stage1_probe [--ids D1,D10] [--methods M1,M3]
"""
from __future__ import annotations

import argparse
import os
import time

import httpx

from . import log
from .config import load_sources
from .contract import AttemptResult, Challenge, Outcome
from .detect import bot_vendor, classify
from .http import BROWSER_HEADERS, client
from .ratelimit import Limiter, Refused


def _result(status, body, headers, started, source_id, method, ext="html") -> AttemptResult:
    ch = classify(status, body, headers)
    blocked = ch not in (Challenge.NONE,)
    if blocked:
        outcome = Outcome.BLOCKED
    elif status == 429:
        outcome = Outcome.RATE_LIMITED
    elif status and status >= 400:
        outcome = Outcome.ERROR
    else:
        outcome = Outcome.SUCCESS  # reachable; says nothing yet about prices
    return AttemptResult(
        outcome=outcome,
        challenge=ch,
        http_status=status,
        latency_s=time.time() - started,
        evidence_path=log.save_evidence(source_id, "reach", method, body, ext),
        notes=f"reachability only; vendor={bot_vendor(headers, body)}",
    )


def probe_m1(src: dict) -> AttemptResult:
    t = time.time()
    try:
        with client() as c:
            r = c.get(src["url"])
        return _result(r.status_code, r.text, dict(r.headers), t, src["id"], "M1")
    except httpx.TimeoutException:
        return AttemptResult(Outcome.TIMEOUT, latency_s=time.time() - t)
    except httpx.HTTPError as e:
        return AttemptResult(Outcome.ERROR, latency_s=time.time() - t, notes=type(e).__name__)


def probe_m3(src: dict) -> AttemptResult:
    from playwright.sync_api import Error, TimeoutError as PWTimeout, sync_playwright

    t = time.time()
    try:
        with sync_playwright() as p:
            # CHROMIUM_PATH lets a machine with a preinstalled browser reuse it.
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get("CHROMIUM_PATH") or None)
            # Fresh, empty context every time: no saved logins, cookies or profile.
            ctx = browser.new_context(user_agent=BROWSER_HEADERS["User-Agent"], locale="en-US")
            page = ctx.new_page()
            resp = page.goto(src["url"], wait_until="domcontentloaded", timeout=45_000)
            page.wait_for_timeout(5_000)
            body = page.content()
            shot = page.screenshot(full_page=False)
            status = resp.status if resp else None
            headers = resp.headers if resp else {}
            browser.close()
        res = _result(status, body, headers, t, src["id"], "M3")
        log.save_evidence(src["id"], "reach", "M3", shot, "png")
        return res
    except PWTimeout:
        return AttemptResult(Outcome.TIMEOUT, latency_s=time.time() - t)
    except Error as e:
        return AttemptResult(Outcome.ERROR, latency_s=time.time() - t, notes=str(e)[:120])


METHODS = {"M1": probe_m1, "M3": probe_m3}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids")
    ap.add_argument("--groups")
    ap.add_argument("--methods", default="M1,M3")
    a = ap.parse_args()
    sources = [s for s in load_sources(
        groups=set(a.groups.split(",")) if a.groups else None,
        ids=set(a.ids.split(",")) if a.ids else None,
    ) if s["group"] != "api"]
    limiter = Limiter(log.REPO / "tracking" / "ratelimit-state.json")
    for src in sources:
        for m in a.methods.split(","):
            try:
                limiter.acquire(src["id"])
            except Refused as e:
                print(e)
                break
            r = METHODS[m](src)
            limiter.record(src["id"], challenged=r.outcome is Outcome.BLOCKED)
            log.append(src["id"], "reach", m, r)
            print(src["id"], m, r.outcome.value, r.challenge.value, r.http_status)


if __name__ == "__main__":
    main()

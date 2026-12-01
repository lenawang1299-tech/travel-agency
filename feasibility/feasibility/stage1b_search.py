"""Stage 1b: does one real search results page load, or is it blocked?

One headless-browser visit per site to a public search link for Q1 (LAX to MAD,
one way, 1 adult, economy). No login, fresh empty profile, no retries, no CAPTCHA
solving. Records whether the page was blocked and whether fare-like prices appeared
in the visible text. It does not parse fares: per-site extractors come in Stage 2.

Approved by Lena 2026-12-01 (decision log D11): low-volume tests may touch sites whose
terms ban automated access, within the harness rate limits.

    ORIGIN_NETWORK=cloud python -m feasibility.stage1b_search [--ids B1,B3]
"""
from __future__ import annotations

import argparse
import os
import re
import time

from . import log
from .contract import AttemptResult, Challenge, Outcome
from .detect import bot_vendor, classify
from .http import BROWSER_HEADERS
from .ratelimit import Limiter, Refused

# Q1: LAX -> MAD, one way, 2027-02-10. Public deep-link formats as of late 2026;
# a link that lands on a home page or form is recorded as "no results shown".
Q1_LINKS = {
    "B1": "https://www.google.com/travel/flights?q=Flights%20to%20MAD%20from%20LAX%20on%202027-02-10%20oneway&curr=USD&hl=en",
    "B2": "https://www.skyscanner.com/transport/flights/lax/mad/270210/?adultsv2=1&cabinclass=economy",
    "B3": "https://www.kayak.com/flights/LAX-MAD/2027-02-10?sort=bestflight_a",
    "B4": "https://www.momondo.com/flight-search/LAX-MAD/2027-02-10?sort=bestflight_a",
    "B5": "https://www.kiwi.com/en/search/results/los-angeles-california-united-states/madrid-spain/2027-02-10/no-return",
    "B6": "https://www.trip.com/flights/showfarefirst?dcity=lax&acity=mad&ddate=2027-02-10&triptype=ow&class=y&quantity=1&locale=en-US&curr=USD",
    "C1": "https://www.expedia.com/Flights-Search?trip=oneway&leg1=from:LAX,to:MAD,departure:2/10/2027TANYT&passengers=adults:1&options=cabinclass:economy&mode=search",
    "C2": "https://flights.booking.com/flights/LAX.AIRPORT-MAD.AIRPORT/?type=ONEWAY&adults=1&cabinClass=ECONOMY&depart=2027-02-10",
    "C3": "https://www.priceline.com/m/fly/search/LAX-MAD-20270210/?cabin-class=ECO&num-adults=1",
    "D2": "https://www.aa.com/booking/search?locale=en_US&pax=1&adult=1&type=OneWay&searchType=Revenue&cabin=&carriers=ALL"
          "&slices=%5B%7B%22orig%22:%22LAX%22,%22origNearby%22:false,%22dest%22:%22MAD%22,%22destNearby%22:false,%22date%22:%222027-02-10%22%7D%5D",
    "D3": "https://www.united.com/en/us/fsr/choose-flights?f=LAX&t=MAD&d=2027-02-10&tt=1&sc=7&px=1&taxng=1&newHP=True&clm=7",
}

PRICE = re.compile(r"(?:US\$|\$)\s?\d{1,3}(?:,\d{3})+|(?:US\$|\$)\s?\d{3,4}\b")


def count_prices(text: str) -> int:
    return len(PRICE.findall(text))


def probe(source_id: str, url: str) -> AttemptResult:
    from playwright.sync_api import Error, TimeoutError as PWTimeout, sync_playwright

    t = time.time()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get("CHROMIUM_PATH") or None)
            ctx = browser.new_context(user_agent=BROWSER_HEADERS["User-Agent"], locale="en-US",
                                      viewport={"width": 1366, "height": 900})
            page = ctx.new_page()
            resp = page.goto(url, wait_until="domcontentloaded", timeout=45_000)
            page.wait_for_timeout(20_000)  # results pages load fares after the first paint
            body, text = page.content(), page.inner_text("body")
            shot = page.screenshot(full_page=False)
            status = resp.status if resp else None
            headers = resp.headers if resp else {}
            final_url = page.url
            browser.close()
    except PWTimeout:
        return AttemptResult(Outcome.TIMEOUT, latency_s=time.time() - t)
    except Error as e:
        return AttemptResult(Outcome.ERROR, latency_s=time.time() - t, notes=str(e)[:120])

    ch = classify(status, body, headers)
    n = count_prices(text)
    if ch is not Challenge.NONE:
        outcome = Outcome.BLOCKED
    elif status == 429:
        outcome = Outcome.RATE_LIMITED
    elif status and status >= 400:
        outcome = Outcome.ERROR
    elif n == 0:
        outcome = Outcome.NO_OFFERS  # page loaded but showed no fare-like prices
    else:
        outcome = Outcome.SUCCESS
    ev = log.save_evidence(source_id, "Q1", "M3", body, "html")
    log.save_evidence(source_id, "Q1", "M3", shot, "png")
    return AttemptResult(
        outcome=outcome, challenge=ch, http_status=status, latency_s=time.time() - t, evidence_path=ev,
        notes=f"search page; prices_seen={n}; vendor={bot_vendor(headers, body)}; final_url={final_url[:100]}",
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids")
    a = ap.parse_args()
    ids = a.ids.split(",") if a.ids else list(Q1_LINKS)
    limiter = Limiter(log.REPO / "tracking" / "ratelimit-state.json")
    for sid in ids:
        try:
            limiter.acquire(sid)
        except Refused as e:
            print(e)
            continue
        r = probe(sid, Q1_LINKS[sid])
        limiter.record(sid, challenged=r.outcome is Outcome.BLOCKED)
        log.append(sid, "Q1", "M3", r)
        print(sid, r.outcome.value, r.challenge.value, r.http_status, r.notes)


if __name__ == "__main__":
    main()

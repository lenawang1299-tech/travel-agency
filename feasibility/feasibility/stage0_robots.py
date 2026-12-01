"""Stage 0 (automated part): read each site's robots.txt and note visible bot protection.

One request to /robots.txt per site, a file published for automated clients. No search
pages are touched. Terms of service still need to be read by hand; this only fills
the robots_txt and bot_vendor columns.

    python -m feasibility.stage0_robots [--ids D1,D10] [--groups airline,promo]
"""
from __future__ import annotations

import argparse
import csv
import io
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from .config import load_sources
from .detect import bot_vendor, classify
from .contract import Challenge
from .http import client
from .log import REPO, now_utc
from .ratelimit import Limiter, Refused

OUT = REPO / "tracking" / "stage0-robots.csv"
COLS = ["checked_utc", "source_id", "source", "robots_status", "root_allowed", "start_path_allowed",
        "crawl_delay", "sitemaps", "bot_vendor", "notes"]


def check(src: dict, c: httpx.Client) -> dict:
    parts = urlsplit(src["url"])
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    row = {k: "" for k in COLS} | {"checked_utc": now_utc(), "source_id": src["id"], "source": src["name"]}
    try:
        r = c.get(robots_url)
    except httpx.HTTPError as e:
        row |= {"robots_status": "error", "notes": type(e).__name__}
        return row
    row["robots_status"] = r.status_code
    row["bot_vendor"] = bot_vendor(dict(r.headers), r.text)
    if r.status_code != 200 or classify(r.status_code, r.text) not in (Challenge.NONE, Challenge.EMPTY_SUSPECTED):
        row["notes"] = f"robots.txt not readable ({classify(r.status_code, r.text).value})"
        return row
    rp = RobotFileParser()
    rp.parse(io.StringIO(r.text).read().splitlines())
    row["root_allowed"] = "y" if rp.can_fetch("*", "/") else "n"
    row["start_path_allowed"] = "y" if rp.can_fetch("*", parts.path or "/") else "n"
    row["crawl_delay"] = rp.crawl_delay("*") or ""
    row["sitemaps"] = len(rp.site_maps() or [])
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids")
    ap.add_argument("--groups")
    a = ap.parse_args()
    sources = load_sources(
        groups=set(a.groups.split(",")) if a.groups else None,
        ids=set(a.ids.split(",")) if a.ids else None,
    )
    limiter = Limiter(REPO / "tracking" / "ratelimit-state.json")
    new = not OUT.exists()
    with client() as c, OUT.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        if new:
            w.writeheader()
        for src in sources:
            if src["group"] == "api":
                continue
            try:
                limiter.acquire(src["id"])
            except Refused as e:
                print(e)
                continue
            row = check(src, c)
            w.writerow(row)
            f.flush()
            print(row["source_id"], row["robots_status"], row["start_path_allowed"], row["bot_vendor"], row["notes"])


if __name__ == "__main__":
    main()

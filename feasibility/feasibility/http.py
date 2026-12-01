from __future__ import annotations

import httpx

# A current desktop browser identity. No cookies, no login, no stored session.
BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def client(timeout: float = 30.0) -> httpx.Client:
    return httpx.Client(headers=BROWSER_HEADERS, timeout=timeout, follow_redirects=True)

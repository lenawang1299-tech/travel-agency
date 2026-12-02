"""Tell a block or challenge apart from a real page.

A blocked request must never be read as "no flights" (product plan, Sections 8 and 11).
These are heuristics; every `blocked` verdict keeps its evidence so it can be checked by hand.
"""
from __future__ import annotations

import re

from .contract import Challenge

_CAPTCHA = re.compile(
    r"g-recaptcha|hcaptcha|h-captcha|cf-turnstile|captcha-delivery\.com|px-captcha|"
    r"press\s*(and|&)\s*hold|verify (that )?you are (a )?human|are you a robot|"
    r"unusual traffic from your computer",
    re.I,
)
_JS_CHALLENGE = re.compile(
    r"just a moment\.\.\.|checking your browser|cf-browser-verification|challenge-platform|"
    r"_incapsula_resource|please enable javascript and cookies to continue|ak_bmsc.{0,40}challenge",
    re.I,
)
_DENIED = re.compile(
    r"access denied|request blocked|you don't have permission to access|"
    r"pardon our interruption|reference #[0-9a-f.]{8,}|error 1020|forbidden",
    re.I,
)
# Waiting-room / queue pages (e.g. "We are experiencing high demand"): a soft block.
_QUEUE = re.compile(r"experiencing high demand|you are (now )?in (the )?(line|queue)|queue-it\.net|waiting room", re.I)
_LOGIN = re.compile(r"(sign|log) ?in to (continue|see|view)|please (sign|log) ?in", re.I)

_VENDORS = [
    ("cloudflare", re.compile(r"cf-ray|cloudflare|__cf_bm", re.I)),
    ("akamai", re.compile(r"akamai|ak_bmsc|_abck|bm_sz", re.I)),
    ("datadome", re.compile(r"datadome", re.I)),
    ("perimeterx", re.compile(r"perimeterx|_px[0-9a-z]*=|px-captcha|human security", re.I)),
    ("imperva", re.compile(r"incapsula|imperva|visid_incap", re.I)),
    ("kasada", re.compile(r"kasada|x-kpsdk", re.I)),
]


def classify(status: int | None, body: str, headers: dict | None = None) -> Challenge:
    """Classify one response. `body` may be HTML or text; only the start is inspected."""
    text = (body or "")[:200_000]
    if _CAPTCHA.search(text):
        return Challenge.CAPTCHA
    if _JS_CHALLENGE.search(text):
        return Challenge.JS_CHALLENGE
    if status in (401, 403) or (status == 429 and _DENIED.search(text)):
        return Challenge.ACCESS_DENIED
    # A short page saying "access denied" is a block; a long real page that happens
    # to contain the word "forbidden" is not.
    if len(text) < 5_000 and _DENIED.search(text):
        return Challenge.ACCESS_DENIED
    if _QUEUE.search(text) and len(text) < 5_000:
        return Challenge.ACCESS_DENIED
    if _LOGIN.search(text) and len(text) < 20_000:
        return Challenge.LOGIN_WALL
    if status and status < 400 and len(text.strip()) < 500:
        return Challenge.EMPTY_SUSPECTED
    return Challenge.NONE


def bot_vendor(headers: dict | None, body: str = "") -> str:
    """Best guess at the bot-protection vendor from public headers, cookies and scripts."""
    blob = " ".join(f"{k}: {v}" for k, v in (headers or {}).items()) + " " + (body or "")[:50_000]
    found = [name for name, rx in _VENDORS if rx.search(blob)]
    return "+".join(found) if found else "none_seen"

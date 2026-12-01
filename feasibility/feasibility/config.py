from __future__ import annotations

from pathlib import Path

import yaml

from .contract import QuoteRequest
from .log import origin_network

HERE = Path(__file__).resolve().parents[1]


def load_sources(groups: set[str] | None = None, ids: set[str] | None = None) -> list[dict]:
    """In-scope sources only. Sources in residential_skip never run from a home connection."""
    cfg = yaml.safe_load((HERE / "sources.yaml").read_text())
    skip = set(cfg.get("residential_skip") or []) if origin_network() == "residential" else set()
    out = []
    for s in cfg["sources"]:
        if not s.get("in_scope") or s["id"] in skip:
            continue
        if groups and s["group"] not in groups:
            continue
        if ids and s["id"] not in ids:
            continue
        out.append(s)
    return out


def load_queries(ids: set[str] | None = None) -> list[QuoteRequest]:
    cfg = yaml.safe_load((HERE / "queries.yaml").read_text())
    return [QuoteRequest.from_dict(q) for q in cfg["queries"] if not ids or q["id"] in ids]

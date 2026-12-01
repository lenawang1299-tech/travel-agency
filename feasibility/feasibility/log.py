"""Append one row per attempt to tracking/scraping-test-results.csv."""
from __future__ import annotations

import csv
import os
from datetime import datetime, timezone
from pathlib import Path

from .contract import AttemptResult

REPO = Path(__file__).resolve().parents[2]
RESULTS = REPO / "tracking" / "scraping-test-results.csv"
EVIDENCE = REPO / "evidence"

COLUMNS = (
    "timestamp_utc,source_id,query_id,origin_network,method,outcome,http_status,challenge_type,"
    "latency_s,offers_count,cheapest_total,currency,baggage_status,critical_fields_checked,"
    "critical_field_errors,cost_usd,evidence_path,notes"
).split(",")


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def origin_network() -> str:
    return os.environ.get("ORIGIN_NETWORK", "cloud")


def save_evidence(source_id: str, query_id: str, method: str, content: str | bytes, ext: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = EVIDENCE / source_id / f"{stamp}_{query_id}_{method}.{ext}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8", "replace"))
    return str(path.relative_to(REPO))


def append(source_id: str, query_id: str, method: str, r: AttemptResult, path: Path = RESULTS) -> None:
    best = r.cheapest
    row = {
        "timestamp_utc": now_utc(),
        "source_id": source_id,
        "query_id": query_id,
        "origin_network": origin_network(),
        "method": method,
        "outcome": r.outcome.value,
        "http_status": r.http_status if r.http_status is not None else "",
        "challenge_type": r.challenge.value,
        "latency_s": f"{r.latency_s:.2f}",
        "offers_count": len(r.offers),
        "cheapest_total": best.total if best else "",
        "currency": best.currency if best else "",
        "baggage_status": best.checked_bag_status if best else "",
        "critical_fields_checked": "n",  # set to y by hand after the ground-truth check
        "critical_field_errors": "",
        "cost_usd": f"{r.cost_usd:.4f}",
        "evidence_path": r.evidence_path,
        "notes": r.notes,
    }
    new = not path.exists() or path.stat().st_size == 0
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        if new:
            w.writeheader()
        w.writerow(row)

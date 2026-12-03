"""Each agent has a folder: core.md (who it is, its rules) and record.jsonl (one line per action,
appended by code, never by the model)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from . import config

AGENTS = ["orchestrator", "trip_explorer", "risk_checker", "recommendation", "deal_scout", "watch_alert"]


def folder(agent: str) -> Path:
    return config.TEAM_DIR / agent


def core(agent: str) -> str:
    return (folder(agent) / "core.md").read_text()


def record(agent: str, action: str, run_id: str = "", **details) -> dict:
    line = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "agent": agent,
            "run_id": run_id, "action": action, **details}
    f = folder(agent) / "record.jsonl"
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("a") as fh:
        fh.write(json.dumps(line, default=str) + "\n")
    return line


def recent(agent: str, n: int = 8) -> list[dict]:
    f = folder(agent) / "record.jsonl"
    if not f.exists():
        return []
    lines = [l for l in f.read_text().splitlines() if l.strip()]
    return [json.loads(l) for l in lines[-n:]]

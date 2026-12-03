"""SQLite storage: cache, quota usage, site limits, seller links, tracked trips, observations, events.

One file (PRICE_SERVICE_DB). Safe for one process with several threads; for several
servers, move to Postgres (same tables).
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, created REAL, payload TEXT);
CREATE TABLE IF NOT EXISTS usage (source TEXT, ts REAL);
CREATE INDEX IF NOT EXISTS usage_src_ts ON usage(source, ts);
CREATE TABLE IF NOT EXISTS source_state (source TEXT PRIMARY KEY, strikes INTEGER DEFAULT 0,
    stopped_until REAL DEFAULT 0, last_ts REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS links (id TEXT PRIMARY KEY, url TEXT, post_data TEXT, seller TEXT, created REAL);
CREATE TABLE IF NOT EXISTS tracking (id TEXT PRIMARY KEY, data TEXT, status TEXT, next_check_at REAL, created REAL);
CREATE TABLE IF NOT EXISTS observations (id INTEGER PRIMARY KEY AUTOINCREMENT, tracking_id TEXT, ts REAL,
    status TEXT, total TEXT, currency TEXT, itinerary_key TEXT, seller TEXT, google_flights_url TEXT);
CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, tracking_id TEXT, ts REAL, type TEXT,
    payload TEXT, acked INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS combo_log (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, ts REAL, entry TEXT);
CREATE TABLE IF NOT EXISTS promos (page_id TEXT PRIMARY KEY, fetched REAL, status TEXT, via TEXT, payload TEXT);
"""


class Store:
    def __init__(self, path: Path | str, clock=time.time):
        self.path = str(path)
        self.clock = clock
        self._lock = threading.RLock()
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._mem = sqlite3.connect(":memory:", check_same_thread=False) if self.path == ":memory:" else None
        with self.db() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def db(self):
        with self._lock:
            c = self._mem or sqlite3.connect(self.path, timeout=30)
            c.row_factory = sqlite3.Row
            try:
                yield c
                c.commit()
            finally:
                if self._mem is None:
                    c.close()

    # ---- cache
    def cache_get(self, key: str, max_age_s: float):
        with self.db() as c:
            r = c.execute("SELECT created, payload FROM cache WHERE key=?", (key,)).fetchone()
        if r and self.clock() - r["created"] <= max_age_s:
            return json.loads(r["payload"])
        return None

    def cache_put(self, key: str, payload: dict) -> None:
        with self.db() as c:
            c.execute("REPLACE INTO cache VALUES (?,?,?)", (key, self.clock(), json.dumps(payload)))

    # ---- quota usage
    def record_use(self, source: str, n: int = 1) -> None:
        with self.db() as c:
            c.executemany("INSERT INTO usage VALUES (?,?)", [(source, self.clock())] * n)

    def uses_since(self, source: str, since_ts: float) -> int:
        with self.db() as c:
            return c.execute("SELECT COUNT(*) FROM usage WHERE source=? AND ts>=?", (source, since_ts)).fetchone()[0]

    # ---- per-site politeness state
    def source_state(self, source: str) -> dict:
        with self.db() as c:
            r = c.execute("SELECT * FROM source_state WHERE source=?", (source,)).fetchone()
        return dict(r) if r else {"source": source, "strikes": 0, "stopped_until": 0.0, "last_ts": 0.0}

    def save_source_state(self, s: dict) -> None:
        with self.db() as c:
            c.execute("REPLACE INTO source_state VALUES (?,?,?,?)",
                      (s["source"], s["strikes"], s["stopped_until"], s["last_ts"]))

    # ---- seller links
    def save_link(self, link_id: str, url: str, post_data: str, seller: str) -> None:
        with self.db() as c:
            c.execute("REPLACE INTO links VALUES (?,?,?,?,?)", (link_id, url, post_data, seller, self.clock()))

    def get_link(self, link_id: str):
        with self.db() as c:
            r = c.execute("SELECT * FROM links WHERE id=?", (link_id,)).fetchone()
        return dict(r) if r else None

    # ---- tracking
    def save_tracking(self, t: dict) -> None:
        with self.db() as c:
            c.execute("REPLACE INTO tracking VALUES (?,?,?,?,?)",
                      (t["id"], json.dumps(t), t["status"], t["next_check_at"], t["created_at"]))

    def get_tracking(self, tid: str):
        with self.db() as c:
            r = c.execute("SELECT data FROM tracking WHERE id=?", (tid,)).fetchone()
        return json.loads(r["data"]) if r else None

    def list_tracking(self, status: str | None = None) -> list[dict]:
        q, a = "SELECT data FROM tracking", ()
        if status:
            q, a = q + " WHERE status=?", (status,)
        with self.db() as c:
            return [json.loads(r["data"]) for r in c.execute(q + " ORDER BY created", a)]

    def due_tracking(self, now: float) -> list[dict]:
        with self.db() as c:
            rows = c.execute("SELECT data FROM tracking WHERE status='active' AND next_check_at<=? "
                             "ORDER BY next_check_at", (now,)).fetchall()
        return [json.loads(r["data"]) for r in rows]

    # ---- observations and events
    def add_observation(self, tid: str, status: str, total, currency, key, seller, url) -> None:
        with self.db() as c:
            c.execute("INSERT INTO observations (tracking_id, ts, status, total, currency, itinerary_key, seller,"
                      " google_flights_url) VALUES (?,?,?,?,?,?,?,?)",
                      (tid, self.clock(), status, total, currency, key, seller, url))

    def observations(self, tid: str) -> list[dict]:
        with self.db() as c:
            return [dict(r) for r in c.execute("SELECT * FROM observations WHERE tracking_id=? ORDER BY ts", (tid,))]

    def add_event(self, eid: str, tid: str, etype: str, payload: dict) -> None:
        with self.db() as c:
            c.execute("INSERT INTO events VALUES (?,?,?,?,?,0)", (eid, tid, self.clock(), etype, json.dumps(payload)))

    def events(self, pending_only: bool = True, tracking_id: str | None = None) -> list[dict]:
        q, a = "SELECT * FROM events WHERE 1=1", []
        if pending_only:
            q += " AND acked=0"
        if tracking_id:
            q += " AND tracking_id=?"
            a.append(tracking_id)
        with self.db() as c:
            rows = c.execute(q + " ORDER BY ts", a).fetchall()
        return [dict(r) | {"payload": json.loads(r["payload"])} for r in rows]

    def ack_event(self, eid: str) -> bool:
        with self.db() as c:
            return c.execute("UPDATE events SET acked=1 WHERE id=?", (eid,)).rowcount > 0

    # ---- promotions
    def save_promo(self, page_id: str, status: str, via: str, payload: dict) -> None:
        with self.db() as c:
            c.execute("REPLACE INTO promos VALUES (?,?,?,?,?)", (page_id, self.clock(), status, via, json.dumps(payload)))

    def promos(self) -> list[dict]:
        with self.db() as c:
            return [dict(r) | {"payload": json.loads(r["payload"])} for r in c.execute("SELECT * FROM promos")]

    # ---- combo log (D30: every pairing tried, kept or rejected, with the reason)
    def log_combos(self, run_id: str, entries: list[dict]) -> None:
        with self.db() as c:
            c.executemany("INSERT INTO combo_log (run_id, ts, entry) VALUES (?,?,?)",
                          [(run_id, self.clock(), json.dumps(e)) for e in entries])

    def combo_log(self, run_id: str) -> list[dict]:
        with self.db() as c:
            rows = c.execute("SELECT entry FROM combo_log WHERE run_id=? ORDER BY id", (run_id,)).fetchall()
        return [json.loads(r["entry"]) for r in rows]

"""The execution ledger: every tool call, model call, policy decision and approval,
per case, in SQLite. It is the audit trail, the source of the live trace shown in the
UI, and the data an evaluation pipeline would read.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from typing import Any

from .config import LEDGER_PATH

_lock = threading.Lock()
_conn = sqlite3.connect(LEDGER_PATH, check_same_thread=False)
_conn.execute(
    """CREATE TABLE IF NOT EXISTS events (
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        case_id TEXT NOT NULL,
        ts REAL NOT NULL,
        kind TEXT NOT NULL,
        actor TEXT NOT NULL,
        name TEXT,
        payload TEXT NOT NULL,
        cost REAL DEFAULT 0
    )"""
)
_conn.execute("CREATE INDEX IF NOT EXISTS events_case ON events(case_id, seq)")
_conn.commit()

_listeners: dict[str, list] = {}


def subscribe(case_id: str, queue) -> None:
    with _lock:
        _listeners.setdefault(case_id, []).append(queue)


def unsubscribe(case_id: str, queue) -> None:
    with _lock:
        if case_id in _listeners and queue in _listeners[case_id]:
            _listeners[case_id].remove(queue)


def record(case_id: str, kind: str, actor: str, name: str | None, payload: dict[str, Any],
           cost: float = 0.0) -> dict[str, Any]:
    event = {"case_id": case_id, "ts": time.time(), "kind": kind, "actor": actor,
             "name": name, "payload": payload, "cost": cost}
    with _lock:
        cur = _conn.execute(
            "INSERT INTO events(case_id, ts, kind, actor, name, payload, cost) VALUES (?,?,?,?,?,?,?)",
            (case_id, event["ts"], kind, actor, name, json.dumps(payload, default=str), cost))
        _conn.commit()
        event["seq"] = cur.lastrowid
        for q in _listeners.get(case_id, []):
            q.put(event)
    return event


def events(case_id: str) -> list[dict[str, Any]]:
    cur = _conn.execute(
        "SELECT seq, ts, kind, actor, name, payload, cost FROM events WHERE case_id=? ORDER BY seq",
        (case_id,))
    return [{"seq": s, "ts": ts, "kind": k, "actor": a, "name": n, "payload": json.loads(p), "cost": c}
            for s, ts, k, a, n, p, c in cur.fetchall()]


def cases() -> list[dict[str, Any]]:
    cur = _conn.execute(
        "SELECT case_id, MIN(ts), MAX(ts), COUNT(*), SUM(cost) FROM events GROUP BY case_id ORDER BY MIN(ts) DESC LIMIT 50")
    return [{"case_id": c, "opened": o, "last": l, "events": n, "cost": cost or 0.0}
            for c, o, l, n, cost in cur.fetchall()]

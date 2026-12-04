"""Runs cases in background threads and fans their ledger events out to SSE clients.

The graph is synchronous and checkpointed; a case that waits for an approval holds no
thread. Resuming it is a new short job.
"""
from __future__ import annotations

import queue
import threading
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from . import graph, ledger

_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="case")
_jobs: dict[str, Any] = {}
_lock = threading.Lock()


def _guard(case_id: str, fn, *args):
    try:
        fn(*args)
    except Exception as exc:  # the failure itself is part of the record
        ledger.record(case_id, "error", "graph", None,
                      {"error": str(exc), "trace": traceback.format_exc()[-2000:]})
    finally:
        ledger.record(case_id, "idle", "graph", None, {"snapshot": _safe_snapshot(case_id)})


def _safe_snapshot(case_id: str) -> dict[str, Any]:
    try:
        snap = graph.snapshot(case_id)
        values = snap["values"]
        return {"status": values.get("status"), "next": snap["next"],
                "pending_approval": snap["pending_approval"]}
    except Exception as exc:
        return {"status": "unknown", "error": str(exc)}


def open_case(question: str, run_prev: str = "RUN-2026Q3-VAL", run_curr: str = "RUN-2026Q4-VAL") -> str:
    case_id = "CASE-" + uuid.uuid4().hex[:8].upper()
    with _lock:
        _jobs[case_id] = _pool.submit(_guard, case_id, graph.start, case_id, question, run_prev, run_curr)
    return case_id


def decide(case_id: str, approved: bool, by: str, comment: str = "") -> None:
    decision = {"approved": approved, "by": by, "comment": comment}
    with _lock:
        _jobs[case_id] = _pool.submit(_guard, case_id, graph.resume, case_id, decision)


def subscribe(case_id: str) -> "queue.Queue[dict[str, Any]]":
    q: "queue.Queue[dict[str, Any]]" = queue.Queue()
    ledger.subscribe(case_id, q)
    return q


def unsubscribe(case_id: str, q) -> None:
    ledger.unsubscribe(case_id, q)

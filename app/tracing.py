"""Optional LangSmith tracing of the graph and its model calls.

LangChain and LangGraph trace themselves to LangSmith as soon as `LANGSMITH_TRACING=true`
and `LANGSMITH_API_KEY` are in the environment; nothing in the graph changes. This
module only adds what makes the traces findable from the demo: a stable project name, the
case identifier as run name, tag and metadata, and the trace link written next to each
model call in the execution ledger.

A case produces two traces, because the graph is invoked twice: once up to the approval
gate, once from the approval to the end. Both carry the case identifier as run name and
tag, which is how they are found in LangSmith.

The ledger stays the system of record. LangSmith is the observability window on the
same events, with the full prompts, token counts and latencies the ledger does not keep.
"""
from __future__ import annotations

import os
import threading
from typing import Any

PROJECT = os.environ.get("LANGSMITH_PROJECT") or "moodys-agentic-demo"
os.environ.setdefault("LANGSMITH_PROJECT", PROJECT)

_lock = threading.Lock()
_project_url: str | None = None


def enabled() -> bool:
    return os.environ.get("LANGSMITH_TRACING", "").strip().lower() in ("1", "true", "yes") \
        and bool(os.environ.get("LANGSMITH_API_KEY"))


def project_url() -> str | None:
    """The LangSmith page of the project. Resolved once it exists; a failure is not
    cached, because the project is created by the first traced run."""
    global _project_url
    if not enabled():
        return None
    if _project_url:
        return _project_url
    try:
        from langsmith import Client
        url = Client().read_project(project_name=PROJECT).url
        with _lock:
            _project_url = url
        return url
    except Exception:
        return None


def current_trace() -> dict[str, Any]:
    """Identifiers and link of the trace this code is running under, if any."""
    if not enabled():
        return {}
    try:
        from langsmith.run_helpers import get_current_run_tree
        rt = get_current_run_tree()
        if rt is None:
            return {}
        info: dict[str, Any] = {"trace_id": str(rt.trace_id), "run_id": str(rt.id)}
        url = None
        try:
            url = rt.get_url()
        except Exception:
            pass
        if not url and project_url():
            url = f"{project_url()}/trace/{rt.trace_id}"
        if url:
            info["trace_url"] = url
        return info
    except Exception:
        return {}


def status() -> dict[str, Any]:
    return {"enabled": enabled(), "project": PROJECT, "project_url": project_url(),
            "endpoint": os.environ.get("LANGSMITH_ENDPOINT", "https://api.smith.langchain.com")}

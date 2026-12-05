"""Optional LangSmith tracing of the graph and its model calls.

LangChain and LangGraph trace themselves to LangSmith as soon as `LANGSMITH_TRACING=true`
and `LANGSMITH_API_KEY` are in the environment; nothing in the graph changes. This
module only adds what makes the traces findable from the demo: a stable project name, the
case identifier as run name, tag and metadata, and the trace link written next to each
model call in the execution ledger.

The ledger stays the system of record. LangSmith is the observability window on the
same events, with the full prompts, token counts and latencies the ledger does not keep.
"""
from __future__ import annotations

import functools
import os
from typing import Any

PROJECT = os.environ.get("LANGSMITH_PROJECT") or "moodys-agentic-demo"
os.environ.setdefault("LANGSMITH_PROJECT", PROJECT)


def enabled() -> bool:
    return os.environ.get("LANGSMITH_TRACING", "").strip().lower() in ("1", "true", "yes") \
        and bool(os.environ.get("LANGSMITH_API_KEY"))


@functools.lru_cache(maxsize=1)
def project_url() -> str | None:
    """The LangSmith page of the project, or a generic entry point if it can't be read."""
    if not enabled():
        return None
    try:
        from langsmith import Client
        return Client().read_project(project_name=PROJECT).url
    except Exception:
        return "https://smith.langchain.com/"


def current_trace() -> dict[str, Any]:
    """Identifiers of the trace this code is running under, if any."""
    if not enabled():
        return {}
    try:
        from langsmith.run_helpers import get_current_run_tree
        rt = get_current_run_tree()
        if rt is None:
            return {}
        info: dict[str, Any] = {"trace_id": str(rt.trace_id), "run_id": str(rt.id)}
        try:
            info["trace_url"] = rt.get_url()
        except Exception:
            pass
        return info
    except Exception:
        return {}


def status() -> dict[str, Any]:
    return {"enabled": enabled(), "project": PROJECT, "project_url": project_url(),
            "endpoint": os.environ.get("LANGSMITH_ENDPOINT", "https://api.smith.langchain.com")}

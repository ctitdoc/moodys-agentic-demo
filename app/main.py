"""HTTP surface of the demo: presentation pages, case API, live trace, registry."""
from __future__ import annotations

import asyncio
import json
import queue
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from . import axis_sim, graph, ledger, registry, runner, tracing
from .config import BASE_URL, LLM_MODEL, LLM_PROVIDER

HERE = Path(__file__).parent
# FastAPI's native OpenTelemetry instrumentation is switched off: the demo has its own
# ledger, and the instrumentation breaks against some OpenTelemetry releases.
app = FastAPI(title="Governed agentic orchestration — demo", docs_url="/api/docs", redoc_url=None,
              telemetry={"tracing": False, "metrics": False, "logs": False})
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")


def _ctx(request: Request, **extra: Any) -> dict[str, Any]:
    return {"request": request, "base_url": BASE_URL, "llm": f"{LLM_PROVIDER}:{LLM_MODEL}",
            "tracing": tracing.status(), **extra}


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(request, "index.html", _ctx(request, registry=registry.manifest()))


@app.get("/architecture", response_class=HTMLResponse)
def architecture(request: Request):
    return templates.TemplateResponse(request, "architecture.html", _ctx(request, registry=registry.manifest(),
                                                                           graph_mermaid=graph.MERMAID))


@app.get("/demo", response_class=HTMLResponse)
def demo(request: Request):
    return templates.TemplateResponse(request, "demo.html", _ctx(request, cases=ledger.cases(),
                                                                   runs=[axis_sim.run_metadata(r) for r in ("RUN-2026Q3-VAL", "RUN-2026Q4-VAL")]))


# ------------------------------------------------------------------------ API
class OpenCase(BaseModel):
    question: str = "Why did the best-estimate reserve move between the Q3 and Q4 2026 valuations?"


class Decision(BaseModel):
    approved: bool
    by: str = "actuary"
    comment: str = ""


@app.get("/api/registry")
def api_registry():
    return registry.manifest()


@app.get("/api/cases")
def api_cases():
    return ledger.cases()


@app.post("/api/cases")
def api_open(body: OpenCase):
    case_id = runner.open_case(body.question)
    return {"case_id": case_id}


@app.get("/api/cases/{case_id}")
def api_case(case_id: str):
    evs = ledger.events(case_id)
    if not evs:
        raise HTTPException(404, "unknown case")
    return {"case_id": case_id, "snapshot": graph.snapshot(case_id), "events": evs}


@app.post("/api/cases/{case_id}/decision")
def api_decide(case_id: str, body: Decision):
    snap = graph.snapshot(case_id)
    if not snap["pending_approval"]:
        raise HTTPException(409, "this case is not waiting for an approval")
    runner.decide(case_id, body.approved, body.by, body.comment)
    return {"ok": True}


@app.get("/api/cases/{case_id}/events")
async def api_events(case_id: str, request: Request):
    """Server-sent events: the ledger so far, then live, until the graph goes idle."""
    q = runner.subscribe(case_id)

    async def gen():
        try:
            for ev in ledger.events(case_id):
                yield {"event": ev["kind"], "data": json.dumps(ev, default=str)}
            while True:
                if await request.is_disconnected():
                    break
                try:
                    ev = await asyncio.get_running_loop().run_in_executor(None, q.get, True, 15)
                except queue.Empty:
                    yield {"event": "ping", "data": "{}"}
                    continue
                yield {"event": ev["kind"], "data": json.dumps(ev, default=str)}
                if ev["kind"] == "idle":
                    break
        finally:
            runner.unsubscribe(case_id, q)

    return EventSourceResponse(gen())


@app.get("/api/health")
def health():
    return {"ok": True, "llm": f"{LLM_PROVIDER}:{LLM_MODEL}", "tracing": tracing.enabled()}


@app.get("/api/tracing")
def api_tracing():
    return tracing.status()


@app.exception_handler(KeyError)
async def key_error(_: Request, exc: KeyError):
    return JSONResponse(status_code=404, content={"error": str(exc)})

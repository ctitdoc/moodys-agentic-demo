"""The orchestration graph for one case: "explain the reserve movement".

Shape of the graph:

    gather -> plan -> gate (human approval, interrupt) -> execute -> attribute -> draft -> verify -> END

Deterministic nodes call tools through the governed registry. The language model is
used in exactly two places: to propose the investigation plan (structured output,
restricted to the canonical steps) and to write the note. Every figure in the note is
checked against the ledger by code before the case can close.

State is checkpointed after every node, so a case can wait days for an approval and
resume where it stopped, on another process if needed.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any, Literal, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, Field

from . import axis_sim, ledger, policy, registry, tracing
from .config import CHECKPOINT_PATH, LLM_MODEL, LLM_PROVIDER


# ------------------------------------------------------------------------ state
class CaseState(TypedDict, total=False):
    case_id: str
    question: str
    run_prev: str
    run_curr: str
    role: str
    metadata: dict[str, Any]
    reconciliation: dict[str, Any]
    assumption_diff: dict[str, Any]
    sources: list[dict[str, Any]]
    plan: dict[str, Any]
    plan_cost: dict[str, Any]
    approval: dict[str, Any]
    decomposition_runs: list[str]
    attribution: dict[str, Any]
    note: str
    verification: dict[str, Any]
    status: str
    error: str


# -------------------------------------------------------------------- the model
def _llm():
    """One chat model, chosen by configuration. The graph needs structured output and
    plain text generation, nothing provider-specific."""
    from langchain.chat_models import init_chat_model
    return init_chat_model(LLM_MODEL, model_provider=LLM_PROVIDER)


class PlanStep(BaseModel):
    key: Literal["data", "discount_curve", "mortality_table", "engine_version"]
    rationale: str = Field(description="One sentence: what this step isolates and why it is needed.")


class InvestigationPlan(BaseModel):
    hypotheses: list[str] = Field(description="The candidate causes of the movement, ordered by expected size.")
    steps: list[PlanStep] = Field(description="Ordered decomposition runs. Each key may appear once.")
    note_to_actuary: str = Field(description="Two sentences for the person who will approve the runs.")


# -------------------------------------------------------------------- the nodes
def gather(state: CaseState) -> CaseState:
    cid = state["case_id"]
    md_prev = registry.call(cid, "run.metadata", {"run_id": state["run_prev"]})
    md_curr = registry.call(cid, "run.metadata", {"run_id": state["run_curr"]})
    recon = registry.call(cid, "data.reconcile",
                          {"dataset_prev": md_prev["dataset"], "dataset_curr": md_curr["dataset"]})
    diff = registry.call(cid, "assumptions.diff",
                         {"assumptions_prev": md_prev["assumptions"], "assumptions_curr": md_curr["assumptions"]})
    sources: list[dict[str, Any]] = []
    for q in ("release notes engine version " + md_curr["engine_version"],
              "mortality table update assumption committee",
              "discount curve rates present value",
              "reconciliation procedure controls"):
        for s in registry.call(cid, "docs.search", {"query": q, "top_k": 2}):
            if s["id"] not in {x["id"] for x in sources}:
                sources.append(s)
    return {"metadata": {"prev": md_prev, "curr": md_curr}, "reconciliation": recon,
            "assumption_diff": diff, "sources": sources, "status": "gathered"}


def plan(state: CaseState) -> CaseState:
    cid = state["case_id"]
    if not state["reconciliation"]["all_ok"]:
        ledger.record(cid, "decision", "graph", "plan",
                      {"outcome": "stopped", "reason": "data controls failed; no run may be planned"})
        return {"status": "blocked_on_data", "error": "data reconciliation failed"}

    template = axis_sim.decomposition_template()
    md = state["metadata"]
    context = {
        "question": state["question"],
        "previous_run": {k: md["prev"][k] for k in ("id", "label", "reserve_m", "engine_version", "assumptions_detail")},
        "current_run": {k: md["curr"][k] for k in ("id", "label", "reserve_m", "engine_version", "assumptions_detail")},
        "data_controls": state["reconciliation"],
        "assumption_changes": state["assumption_diff"],
        "available_steps": [{"key": t["key"], "label": t["label"]} for t in template],
        "sources": [{"id": s["id"], "title": s["title"]} for s in state["sources"]],
    }
    system = SystemMessage(content=(
        "You plan an actuarial investigation. You never compute reserves yourself: the "
        "platform does. Propose the ordered chain of decomposition runs that isolates each "
        "cause of the movement between the two valuation runs, using only the available "
        "step keys, each at most once, in an order that makes every step attributable. "
        "Be concrete and short."))
    human = HumanMessage(content=json.dumps(context, indent=1, default=str))
    ledger.record(cid, "llm_call", "planner", LLM_MODEL, {"purpose": "investigation plan", **tracing.current_trace()})
    structured = _llm().with_structured_output(InvestigationPlan)
    result: InvestigationPlan = structured.invoke([system, human])
    # Guardrail by construction: only canonical steps, each once, in the template order of
    # dependency if the model reordered them.
    seen: list[str] = []
    for s in result.steps:
        if s.key not in seen:
            seen.append(s.key)
    order = [t["key"] for t in template]
    keys = sorted(seen, key=order.index)
    steps = [dict(next(t for t in template if t["key"] == k), rationale=next(s.rationale for s in result.steps if s.key == k))
             for k in keys]
    cost = registry.call(cid, "plan.cost", {"steps": steps})
    ledger.record(cid, "llm_result", "planner", LLM_MODEL,
                  {"hypotheses": result.hypotheses, "steps": [(s["key"], s["rationale"]) for s in steps],
                   "note_to_actuary": result.note_to_actuary})
    return {"plan": {"hypotheses": result.hypotheses, "steps": steps,
                     "note_to_actuary": result.note_to_actuary},
            "plan_cost": cost, "status": "planned"}


def gate(state: CaseState) -> CaseState:
    """Human approval checkpoint. The graph stops here, durably, until a decision comes."""
    cid = state["case_id"]
    budget = policy.check_budget(state["plan_cost"]["grid_units"])
    ledger.record(cid, "policy", "policy-engine", "budget", budget.as_dict())
    if not budget.allowed:
        return {"status": "blocked_on_budget", "error": budget.reason}
    ledger.record(cid, "approval_requested", "graph", "run.submit",
                  {"steps": [s["label"] for s in state["plan"]["steps"]], "cost": state["plan_cost"]})
    decision = interrupt({
        "type": "approval",
        "what": "Submit the decomposition runs below on the grid.",
        "steps": [s["label"] for s in state["plan"]["steps"]],
        "cost": state["plan_cost"],
        "hypotheses": state["plan"]["hypotheses"],
    })
    ledger.record(cid, "approval", decision.get("by", "actuary"), "run.submit", decision)
    if not decision.get("approved"):
        return {"approval": decision, "status": "rejected"}
    return {"approval": decision, "status": "approved"}


def execute(state: CaseState) -> CaseState:
    cid = state["case_id"]
    run_ids = [state["run_prev"]]
    for step in state["plan"]["steps"]:
        r = registry.call(cid, "run.submit", {
            "label": step["label"], "dataset": step["dataset"], "assumptions": step["assumptions"],
            "overrides": step["overrides"], "engine_version": step["engine_version"], "scenarios": 1000,
        }, approved=True)
        registry.call(cid, "run.results", {"run_id": r["id"]})
        run_ids.append(r["id"])
    return {"decomposition_runs": run_ids, "status": "executed"}


def attribute(state: CaseState) -> CaseState:
    cid = state["case_id"]
    chain = state["decomposition_runs"] + [state["run_curr"]]
    comparison = registry.call(cid, "results.compare", {"run_ids": chain})
    # The last delta is the move between the final decomposition run and the official
    # Q4 run: it should be zero if the chain is complete. Label the rows for the note.
    labels = ["baseline"] + [s["key"] for s in state["plan"]["steps"]] + ["official run"]
    for row, lab in zip(comparison["rows"], labels):
        row["effect"] = lab
    return {"attribution": comparison, "status": "attributed"}


def draft(state: CaseState) -> CaseState:
    cid = state["case_id"]
    md = state["metadata"]
    facts = {
        "previous_reserve_m": md["prev"]["reserve_m"],
        "current_reserve_m": md["curr"]["reserve_m"],
        "attribution": state["attribution"],
        "data_controls": state["reconciliation"],
        "assumption_changes": state["assumption_diff"],
        "sources": state["sources"],
    }
    system = SystemMessage(content=(
        "You write the analysis note an actuary will review and sign. Rules: every figure "
        "comes from the facts given, in millions with one decimal, written like 9.2 M; "
        "every claim about a cause cites a source as [SOURCE-ID] taken only from the "
        "sources given; state the unexplained residual explicitly; mention the data "
        "controls in one sentence; 180 words at most; plain prose, no headings."))
    ledger.record(cid, "llm_call", "writer", LLM_MODEL, {"purpose": "analysis note", **tracing.current_trace()})
    text = _llm().invoke([system, HumanMessage(content=json.dumps(facts, indent=1, default=str))]).content
    if isinstance(text, list):
        text = "".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in text)
    ledger.record(cid, "llm_result", "writer", LLM_MODEL, {"chars": len(text)})
    return {"note": text, "status": "drafted"}


def verify(state: CaseState) -> CaseState:
    cid = state["case_id"]
    att = state["attribution"]
    allowed_numbers = {f"{abs(v):.1f}" for v in
                       [att["total_move_m"], att["explained_m"], att["unexplained_m"],
                        state["metadata"]["prev"]["reserve_m"], state["metadata"]["curr"]["reserve_m"]]
                       + [r["delta_m"] for r in att["rows"] if r["delta_m"] is not None]
                       + [r["reserve_m"] for r in att["rows"]]}
    allowed_numbers |= {n.rstrip("0").rstrip(".") for n in list(allowed_numbers)}
    allowed_sources = {s["id"] for s in state["sources"]}
    check = policy.validate_note(state["note"], allowed_numbers, allowed_sources)
    ledger.record(cid, "guardrail", "policy-engine", "note.verify", check)
    return {"verification": check, "status": "verified" if check["ok"] else "verification_failed"}


# -------------------------------------------------------------------- routing
def after_plan(state: CaseState) -> str:
    return "gate" if state.get("status") == "planned" else END


def after_gate(state: CaseState) -> str:
    return "execute" if state.get("status") == "approved" else END


# -------------------------------------------------------------------- assembly
_builder = StateGraph(CaseState)
for name, fn in (("gather", gather), ("plan", plan), ("gate", gate), ("execute", execute),
                 ("attribute", attribute), ("draft", draft), ("verify", verify)):
    _builder.add_node(name, fn)
_builder.add_edge(START, "gather")
_builder.add_edge("gather", "plan")
_builder.add_conditional_edges("plan", after_plan, {"gate": "gate", END: END})
_builder.add_conditional_edges("gate", after_gate, {"execute": "execute", END: END})
_builder.add_edge("execute", "attribute")
_builder.add_edge("attribute", "draft")
_builder.add_edge("draft", "verify")
_builder.add_edge("verify", END)

_conn = sqlite3.connect(CHECKPOINT_PATH, check_same_thread=False)
checkpointer = SqliteSaver(_conn)
graph = _builder.compile(checkpointer=checkpointer)


def config_for(case_id: str) -> dict[str, Any]:
    """Thread identity for the checkpointer, plus what makes the LangSmith trace findable:
    the case identifier as run name, tag and metadata."""
    return {"configurable": {"thread_id": case_id},
            "run_name": case_id, "tags": ["reserve-movement", case_id],
            "metadata": {"case_id": case_id, "scenario": "reserve-movement"}}


def start(case_id: str, question: str, run_prev: str, run_curr: str) -> dict[str, Any]:
    """Run the graph until it ends or stops at the approval gate."""
    state: CaseState = {"case_id": case_id, "question": question, "run_prev": run_prev,
                        "run_curr": run_curr, "role": "agent", "status": "opened"}
    ledger.record(case_id, "case_opened", "actuary", None, {"question": question, "run_prev": run_prev, "run_curr": run_curr})
    return graph.invoke(state, config_for(case_id))


def resume(case_id: str, decision: dict[str, Any]) -> dict[str, Any]:
    """Resume a case waiting at the gate with the human decision."""
    return graph.invoke(Command(resume=decision), config_for(case_id))


def snapshot(case_id: str) -> dict[str, Any]:
    snap = graph.get_state(config_for(case_id))
    values = dict(snap.values) if snap and snap.values else {}
    pending = None
    if snap and snap.tasks:
        for t in snap.tasks:
            if t.interrupts:
                pending = t.interrupts[0].value
    return {"values": values, "next": list(snap.next) if snap else [], "pending_approval": pending,
            "mermaid": MERMAID}


MERMAID = """flowchart LR
  S([start]) --> gather
  gather --> plan
  plan -->|controls ok| gate
  plan -->|controls failed| E([end])
  gate -->|approved| execute
  gate -->|rejected| E
  execute --> attribute --> draft --> verify --> E
  classDef llm fill:#fde68a,stroke:#b45309,color:#111;
  classDef human fill:#bfdbfe,stroke:#1d4ed8,color:#111;
  class plan,draft llm;
  class gate human;"""

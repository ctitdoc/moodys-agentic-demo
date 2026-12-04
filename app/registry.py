"""The governed tool registry.

Every capability of the actuarial platform the agent may use is declared here with a
contract: what it does, which effect it has, which version it is, who owns it. The
registry is the only path from the agent to the platform. A call goes through the
policy engine and is written to the ledger before and after execution.

The same declarations feed the MCP server (app/mcp_server.py), so an external agent
runtime sees exactly the tools the in-process graph sees.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from . import axis_sim, ledger, policy


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    effect: str              # read | compute | write | publish
    version: str
    owner: str
    fn: Callable[..., Any]
    cost_hint: str = "free"
    tags: tuple[str, ...] = field(default_factory=tuple)

    def manifest(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "effect": self.effect,
                "version": self.version, "owner": self.owner, "cost_hint": self.cost_hint,
                "approval_required": self.effect in policy.APPROVAL_REQUIRED,
                "tags": list(self.tags)}


TOOLS: dict[str, ToolSpec] = {}


def _register(spec: ToolSpec) -> None:
    TOOLS[spec.name] = spec


_register(ToolSpec("run.metadata", "Metadata of a valuation run: dataset, assumptions, engine version, reserve.",
                   "read", "1.2.0", "Actuarial platform team", axis_sim.run_metadata, tags=("runs",)))
_register(ToolSpec("data.reconcile", "The four mandatory data controls between two policy datasets.",
                   "read", "2.0.1", "Data team", axis_sim.data_reconcile, tags=("data", "controls")))
_register(ToolSpec("assumptions.diff", "Changed and unchanged assumptions between two assumption sets.",
                   "read", "1.0.3", "Assumptions committee", axis_sim.assumptions_diff, tags=("assumptions",)))
_register(ToolSpec("docs.search", "Search release notes, knowledge base, governance minutes; returns citable sources.",
                   "read", "3.1.0", "Documentation (Navigator heritage)", axis_sim.docs_search, tags=("docs",)))
_register(ToolSpec("plan.cost", "Grid cost and duration of a decomposition plan.",
                   "read", "1.0.0", "Grid team", axis_sim.plan_cost, tags=("runs", "cost")))
_register(ToolSpec("run.submit", "Submit a decomposition run on the grid. Costs compute; needs approval.",
                   "compute", "1.4.0", "Grid team", axis_sim.run_submit, cost_hint="10 grid units per 1000 scenarios",
                   tags=("runs",)))
_register(ToolSpec("run.results", "Results of a finished run.",
                   "read", "1.2.0", "Actuarial platform team", axis_sim.run_results, tags=("runs",)))
_register(ToolSpec("results.compare", "Step-by-step attribution across a chain of runs.",
                   "read", "1.1.0", "Actuarial platform team", axis_sim.results_compare, tags=("analysis",)))


def manifest() -> list[dict[str, Any]]:
    return [t.manifest() for t in TOOLS.values()]


class PolicyRefusal(Exception):
    pass


def call(case_id: str, name: str, args: dict[str, Any], role: str = "agent",
         approved: bool = False) -> Any:
    """Invoke a tool under policy, and leave a trace whatever happens."""
    spec = TOOLS[name]
    decision = policy.evaluate(spec.effect, role, approved=approved)
    ledger.record(case_id, "policy", "policy-engine", name,
                  {"effect": spec.effect, "role": role, "approved": approved, **decision.as_dict()})
    if not decision.allowed:
        raise PolicyRefusal(decision.reason)
    ledger.record(case_id, "tool_call", role, name, {"args": args, "version": spec.version})
    result = spec.fn(**args)
    cost = 0.0
    if name == "run.submit":
        cost = float(result.get("grid_units", 0))
    ledger.record(case_id, "tool_result", role, name,
                  {"result": result, "fingerprint": axis_sim.fingerprint(result)}, cost=cost)
    return result

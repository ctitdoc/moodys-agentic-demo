"""The policy engine: who may call what, which effects need a human, and the budget.

Policies are data, reviewed like code. The orchestrator never decides on its own that
an action is safe: it asks this module, and the answer is recorded in the ledger.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .config import CASE_COMPUTE_BUDGET

# Effects a tool can declare. Ordered from harmless to engaging.
EFFECTS = ("read", "compute", "write", "publish")

# Which effects require an explicit human approval before execution.
APPROVAL_REQUIRED = {"compute", "write", "publish"}

# Which roles may invoke which effects at all.
ROLE_EFFECTS = {
    "actuary": {"read", "compute", "write", "publish"},
    "reviewer": {"read", "publish"},
    "agent": {"read", "compute", "write", "publish"},  # always under an actuary's case
    "automation": {"read"},
}


@dataclass(frozen=True)
class Decision:
    allowed: bool
    needs_approval: bool
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return {"allowed": self.allowed, "needs_approval": self.needs_approval, "reason": self.reason}


def evaluate(tool_effect: str, role: str, approved: bool = False) -> Decision:
    if tool_effect not in EFFECTS:
        return Decision(False, False, f"unknown effect {tool_effect}")
    if tool_effect not in ROLE_EFFECTS.get(role, set()):
        return Decision(False, False, f"role {role} may not perform {tool_effect} actions")
    if tool_effect in APPROVAL_REQUIRED and not approved:
        return Decision(False, True, f"{tool_effect} actions require human approval")
    return Decision(True, False, "allowed")


def check_budget(grid_units: int) -> Decision:
    if grid_units > CASE_COMPUTE_BUDGET:
        return Decision(False, False,
                        f"plan needs {grid_units} grid units, case budget is {CASE_COMPUTE_BUDGET}")
    return Decision(True, False, f"{grid_units} grid units within the budget of {CASE_COMPUTE_BUDGET}")


def validate_note(note: str, allowed_numbers: set[str], allowed_sources: set[str]) -> dict[str, Any]:
    """Output guardrail: every cited source must exist, every figure in millions must
    come from the ledger. The check is deterministic; the model never grades itself."""
    import re
    cited = set(re.findall(r"\[([A-Z]+-[0-9A-Za-z.\-]+)\]", note))
    unknown_sources = sorted(cited - allowed_sources)
    numbers = set(re.findall(r"(-?\d+(?:\.\d)?)\s*(?:M|million)", note))
    unknown_numbers = sorted(n for n in numbers if n.lstrip("-") not in allowed_numbers)
    return {"ok": not unknown_sources and not unknown_numbers,
            "cited_sources": sorted(cited), "unknown_sources": unknown_sources,
            "figures": sorted(numbers), "unknown_figures": unknown_numbers}

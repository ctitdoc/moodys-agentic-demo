"""A deterministic stand-in for the actuarial platform.

This module simulates the pieces of an actuarial modeling system that the agent needs
to touch for the "explain the reserve movement" scenario: policy datasets, assumption
tables, model runs, a documentation base with citable sources. Every function is pure
and deterministic. There is no model of language anywhere in this file: the arithmetic
is code, and the agent only decides which of these functions to call and in which
order, then explains the result.

The figures are synthetic. The portfolio is a block of 20-year term life contracts:
49,200 policies at the end of Q3 2026, 50,000 at the end of Q4 2026, a best-estimate
reserve moving from 420.0 to 437.0 million.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any
import hashlib
import json
import time

MILLION = 1_000_000.0


# --------------------------------------------------------------------------- data
@dataclass(frozen=True)
class Dataset:
    id: str
    as_of: str
    rows: int
    unique_policies: int
    duplicates: int
    new_business: int
    lapses: int
    deaths: int
    total_monthly_premium: float
    total_sum_assured: float = 0.0
    row_anomalies: list[dict[str, Any]] = field(default_factory=list)
    capital_changes: list[dict[str, Any]] = field(default_factory=list)


DATASETS: dict[str, Dataset] = {
    "DS-2026Q3": Dataset(
        id="DS-2026Q3", as_of="2026-09-30", rows=49_200, unique_policies=49_200,
        duplicates=0, new_business=0, lapses=0, deaths=0,
        total_monthly_premium=1_476_000.00, total_sum_assured=4_920_000_000.00,
    ),
    "DS-2026Q4": Dataset(
        id="DS-2026Q4", as_of="2026-12-31", rows=50_020, unique_policies=50_000,
        duplicates=20, new_business=1_300, lapses=400, deaths=100,
        total_monthly_premium=1_500_300.00, total_sum_assured=5_000_075_000.00,
        row_anomalies=[
            {"policy": "P-0048812", "rule": "birth_date_after_subscription", "blocking": False},
            {"policy": "P-0049377", "rule": "premium_below_floor", "blocking": False},
            {"policy": "P-0049902", "rule": "birth_date_after_subscription", "blocking": False},
        ],
        capital_changes=[
            {"policy": "P-0012345", "from": 100_000, "to": 150_000, "endorsement": "END-77120"},
            {"policy": "P-0031007", "from": 50_000, "to": 75_000, "endorsement": "END-77455"},
        ],
    ),
}

# Premiums actually collected in the quarter, from the accounting system.
ACCOUNTING_PREMIUM = {"DS-2026Q3": 1_475_700.00, "DS-2026Q4": 1_500_000.00}


# --------------------------------------------------------------------- assumptions
ASSUMPTIONS = {
    "AS-2026Q3": {
        "id": "AS-2026Q3", "mortality_table": "TGH05-2024", "lapse_table": "LAPSE-V7",
        "expense_loading": 0.085, "discount_curve": "EIOPA-2026-09-30",
        "curve_10y": 0.0312,
    },
    "AS-2026Q4": {
        "id": "AS-2026Q4", "mortality_table": "TGH05-2026", "lapse_table": "LAPSE-V7",
        "expense_loading": 0.085, "discount_curve": "EIOPA-2026-12-31",
        "curve_10y": 0.0274,
    },
}


# -------------------------------------------------------------------------- runs
@dataclass
class Run:
    id: str
    label: str
    dataset: str
    assumptions: str
    overrides: dict[str, Any]
    engine_version: str
    status: str
    reserve_m: float | None
    scenarios: int
    grid_units: int
    submitted_at: float
    finished_at: float | None = None


RUNS: dict[str, Run] = {
    "RUN-2026Q3-VAL": Run(
        id="RUN-2026Q3-VAL", label="Q3 2026 valuation", dataset="DS-2026Q3",
        assumptions="AS-2026Q3", overrides={}, engine_version="2026.2", status="done",
        reserve_m=420.0, scenarios=1000, grid_units=40, submitted_at=1_759_300_000.0,
        finished_at=1_759_310_800.0,
    ),
    "RUN-2026Q4-VAL": Run(
        id="RUN-2026Q4-VAL", label="Q4 2026 valuation", dataset="DS-2026Q4",
        assumptions="AS-2026Q4", overrides={}, engine_version="2026.3", status="done",
        reserve_m=437.0, scenarios=1000, grid_units=40, submitted_at=1_767_200_000.0,
        finished_at=1_767_211_200.0,
    ),
}

# The hidden truth the decomposition runs reveal. Each effect is additive, in millions.
_EFFECTS = {
    "data": 9.2,          # new business +11.0, lapses and deaths -1.8
    "discount_curve": 6.1,
    "mortality_table": 2.9,
    "engine_version": -1.2,
}

_DECOMPOSITION_ORDER = ["data", "discount_curve", "mortality_table", "engine_version"]


def _reserve_for(dataset: str, assumptions_id: str, overrides: dict[str, Any],
                 engine_version: str) -> float:
    """Reserve of any run as the Q3 base plus the effects that run switches on."""
    base = 420.0
    a = dict(ASSUMPTIONS[assumptions_id]) | overrides
    if dataset == "DS-2026Q4":
        base += _EFFECTS["data"]
    if a["discount_curve"] == "EIOPA-2026-12-31":
        base += _EFFECTS["discount_curve"]
    if a["mortality_table"] == "TGH05-2026":
        base += _EFFECTS["mortality_table"]
    if engine_version == "2026.3":
        base += _EFFECTS["engine_version"]
    return round(base, 1)


# -------------------------------------------------------------- documentation base
DOCUMENTS = {
    "RN-2026.3": {
        "id": "RN-2026.3", "title": "Release notes 2026.3", "kind": "release_note",
        "text": ("Release 2026.3 changes the rounding of monthly lapse probabilities in "
                 "the term-life projection module from four to six decimals. Expected "
                 "impact on best-estimate reserves: a small decrease, typically between "
                 "0.2 % and 0.4 % on term blocks with a LAPSE-V7 table."),
    },
    "KB-2540": {
        "id": "KB-2540", "title": "Why reserves move when upgrading to 2026.3",
        "kind": "knowledge_base",
        "text": ("The lapse rounding change is applied at the cell level. The effect is "
                 "isolated by re-running the same dataset and assumptions on both engine "
                 "versions; no basis reference table update is required."),
    },
    "COMM-2026-11": {
        "id": "COMM-2026-11", "title": "Assumption committee minutes, November 2026",
        "kind": "governance",
        "text": ("The committee approved the mortality table update from TGH05-2024 to "
                 "TGH05-2026 for the Q4 valuation, reflecting the latest experience "
                 "study. The lapse table LAPSE-V7 and the expense loading of 8.5 % are "
                 "unchanged."),
    },
    "MKT-2026-12": {
        "id": "MKT-2026-12", "title": "Discount curve note, 31 December 2026",
        "kind": "market",
        "text": ("The 10-year point of the risk-free curve fell from 3.12 % at end of "
                 "September to 2.74 % at end of December. Lower rates increase the "
                 "present value of future claims on long-duration term business."),
    },
    "PROC-RECON": {
        "id": "PROC-RECON", "title": "Data reconciliation procedure for valuation runs",
        "kind": "procedure",
        "text": ("Four controls are mandatory before a valuation run: policy count "
                 "roll-forward, premium reconciliation against accounting within 0.05 %, "
                 "row-level validation rules, and continuity of policy attributes "
                 "between quarters. Duplicated policy identifiers are excluded and "
                 "listed."),
    },
}


# ----------------------------------------------------------------------- tools
# Each public function below is a tool the registry exposes. They take and return
# plain JSON-serialisable values, so the same functions serve the graph, the MCP
# server and the tests.

def run_metadata(run_id: str) -> dict[str, Any]:
    run = RUNS.get(run_id)
    if run is None:
        raise KeyError(f"unknown run {run_id}")
    d = asdict(run)
    d["dataset_as_of"] = DATASETS[run.dataset].as_of
    d["assumptions_detail"] = ASSUMPTIONS[run.assumptions]
    return d


def data_reconcile(dataset_prev: str, dataset_curr: str) -> dict[str, Any]:
    """The four mandatory controls, as code. Returns verdicts, never prose."""
    p, c = DATASETS[dataset_prev], DATASETS[dataset_curr]
    expected = p.unique_policies + c.new_business - c.lapses - c.deaths
    count_ok = expected == c.unique_policies
    premium_gap = abs(c.total_monthly_premium - ACCOUNTING_PREMIUM[dataset_curr])
    premium_gap_pct = premium_gap / ACCOUNTING_PREMIUM[dataset_curr] * 100
    premium_ok = premium_gap_pct <= 0.05
    blocking = [a for a in c.row_anomalies if a["blocking"]]
    continuity_ok = all(ch.get("endorsement") for ch in c.capital_changes)
    endorsed_delta = sum(ch["to"] - ch["from"] for ch in c.capital_changes)
    endorsed_share_pct = endorsed_delta / c.total_sum_assured * 100 if c.total_sum_assured else 0.0
    return {
        "controls": [
            {"name": "policy_count_rollforward",
             "detail": f"{p.unique_policies} + {c.new_business} - {c.lapses} - {c.deaths} = {expected}; file has {c.rows} rows, {c.duplicates} duplicate identifiers excluded, {c.unique_policies} unique policies",
             "ok": count_ok},
            {"name": "premium_vs_accounting",
             "detail": f"file {c.total_monthly_premium:,.2f} vs accounting {ACCOUNTING_PREMIUM[dataset_curr]:,.2f}; gap {premium_gap_pct:.3f} % (tolerance 0.05 %)",
             "ok": premium_ok},
            {"name": "row_validation",
             "detail": f"{len(c.row_anomalies)} anomalies flagged, {len(blocking)} blocking",
             "ok": not blocking, "anomalies": c.row_anomalies},
            {"name": "attribute_continuity",
             "detail": (f"{len(c.capital_changes)} capital changes, all with an endorsement reference; "
                        f"together +{endorsed_delta:,.0f} of sum assured, {endorsed_share_pct:.4f} % of the block's {c.total_sum_assured:,.0f}")
                       if continuity_ok else "capital change without endorsement",
             "ok": continuity_ok, "changes": c.capital_changes},
        ],
        "all_ok": count_ok and premium_ok and not blocking and continuity_ok,
        "duplicates": c.duplicates,
    }


def assumptions_diff(assumptions_prev: str, assumptions_curr: str) -> dict[str, Any]:
    a, b = ASSUMPTIONS[assumptions_prev], ASSUMPTIONS[assumptions_curr]
    changed = {k: {"from": a[k], "to": b[k]} for k in a if k != "id" and a[k] != b[k]}
    return {"changed": changed, "unchanged": [k for k in a if k != "id" and a[k] == b[k]]}


def docs_search(query: str, top_k: int = 3) -> list[dict[str, Any]]:
    """Lexical search over the documentation base. Returns citable sources."""
    terms = {t.lower().strip(".,;:()") for t in query.split() if len(t) > 3}
    scored = []
    for doc in DOCUMENTS.values():
        hay = (doc["title"] + " " + doc["text"]).lower()
        score = sum(1 for t in terms if t in hay)
        if score:
            scored.append((score, doc))
    scored.sort(key=lambda s: (-s[0], s[1]["id"]))
    return [{"id": d["id"], "title": d["title"], "kind": d["kind"], "excerpt": d["text"]}
            for _, d in scored[:top_k]]


def grid_units(scenarios: int) -> int:
    """Grid cost of one run: ten units per thousand scenarios, two at least."""
    return max(2, scenarios // 100)


def plan_cost(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Deterministic cost of a decomposition plan, in grid units and minutes."""
    units = sum(grid_units(int(s.get("scenarios", 1000))) for s in steps)
    return {"grid_units": units, "estimated_minutes": units * 6, "steps": len(steps)}


_sequence = [0]


def run_submit(label: str, dataset: str, assumptions: str, overrides: dict[str, Any],
               engine_version: str, scenarios: int = 1000) -> dict[str, Any]:
    """Submit a decomposition run. The simulated grid finishes it immediately, but the
    run is recorded like a real one: identifier, parameters, cost, timestamps."""
    _sequence[0] += 1
    run_id = f"RUN-DEC-{_sequence[0]:03d}-{hashlib.sha1(label.encode()).hexdigest()[:4]}"
    now = time.time()
    run = Run(id=run_id, label=label, dataset=dataset, assumptions=assumptions,
              overrides=overrides, engine_version=engine_version, status="done",
              reserve_m=_reserve_for(dataset, assumptions, overrides, engine_version),
              scenarios=scenarios, grid_units=grid_units(scenarios),
              submitted_at=now, finished_at=now + 0.5)
    RUNS[run_id] = run
    return asdict(run)


def run_results(run_id: str) -> dict[str, Any]:
    run = RUNS[run_id]
    return {"id": run.id, "label": run.label, "status": run.status, "reserve_m": run.reserve_m}


def results_compare(run_ids: list[str]) -> dict[str, Any]:
    """Step-by-step attribution: each run explains the move from the previous one."""
    rows = []
    prev = None
    for rid in run_ids:
        r = RUNS[rid]
        delta = None if prev is None else round(r.reserve_m - prev.reserve_m, 1)
        rows.append({"run": rid, "label": r.label, "reserve_m": r.reserve_m, "delta_m": delta})
        prev = r
    first, last = RUNS[run_ids[0]], RUNS[run_ids[-1]]
    explained = round(sum(x["delta_m"] for x in rows if x["delta_m"] is not None), 1)
    total = round(last.reserve_m - first.reserve_m, 1)
    return {"rows": rows, "total_move_m": total, "explained_m": explained,
            "unexplained_m": round(total - explained, 1)}


CORE_STEPS = ("data", "discount_curve", "mortality_table", "engine_version")


def candidate_steps() -> list[dict[str, Any]]:
    """Every run the platform can offer to explain the movement.

    The first four form the canonical chain: each switches on one more difference
    between the Q3 and Q4 valuations, so that the last one equals the official Q4 run.
    The others are legitimate investigations an actuary might ask for, but the facts
    gathered on this case make them pointless here: an unchanged assumption cannot
    explain a movement, duplicates were already excluded, anomalies were non-blocking,
    and both official runs used the same number of scenarios. They cost grid time all
    the same. Choosing among them, under a budget, is the planner's job; the catalogue
    gives no hint about which are which.

    `depends_on` names the gathered fact that tells whether the step can matter; the
    planner receives that fact next to the step.
    """
    q3, q4 = RUNS["RUN-2026Q3-VAL"], RUNS["RUN-2026Q4-VAL"]
    return [
        {"key": "data", "label": "Q4 data, Q3 assumptions, engine 2026.2",
         "isolates": "the effect of the policy data changes between the two quarters",
         "dataset": q4.dataset, "assumptions": q3.assumptions, "overrides": {},
         "engine_version": q3.engine_version, "scenarios": 1000, "depends_on": "dataset"},
        {"key": "discount_curve", "label": "+ Q4 discount curve",
         "isolates": "the effect of the move in risk-free rates",
         "dataset": q4.dataset, "assumptions": q3.assumptions,
         "overrides": {"discount_curve": "EIOPA-2026-12-31", "curve_10y": 0.0274},
         "engine_version": q3.engine_version, "scenarios": 1000, "depends_on": "assumption:discount_curve"},
        {"key": "mortality_table", "label": "+ Q4 mortality table",
         "isolates": "the effect of the mortality table update",
         "dataset": q4.dataset, "assumptions": q4.assumptions, "overrides": {},
         "engine_version": q3.engine_version, "scenarios": 1000, "depends_on": "assumption:mortality_table"},
        {"key": "engine_version", "label": "+ engine 2026.3",
         "isolates": "the effect of the engine upgrade",
         "dataset": q4.dataset, "assumptions": q4.assumptions, "overrides": {},
         "engine_version": q4.engine_version, "scenarios": 1000, "depends_on": "engine_version"},
        {"key": "lapse_table", "label": "Isolate the lapse table",
         "isolates": "the effect of a lapse table change, if any",
         "dataset": q4.dataset, "assumptions": q4.assumptions, "overrides": {"lapse_table": "LAPSE-V7"},
         "engine_version": q3.engine_version, "scenarios": 1000, "depends_on": "assumption:lapse_table"},
        {"key": "expense_loading", "label": "Isolate the expense loading",
         "isolates": "the effect of an expense loading change, if any",
         "dataset": q4.dataset, "assumptions": q4.assumptions, "overrides": {"expense_loading": 0.085},
         "engine_version": q3.engine_version, "scenarios": 1000, "depends_on": "assumption:expense_loading"},
        {"key": "data_duplicates", "label": "Re-run Q4 data with the duplicate rows kept",
         "isolates": "whether excluding duplicate policy identifiers changed the reserve",
         "dataset": q4.dataset, "assumptions": q4.assumptions, "overrides": {"include_duplicates": True},
         "engine_version": q4.engine_version, "scenarios": 1000, "depends_on": "data:duplicates"},
        {"key": "row_anomalies", "label": "Re-run with the flagged rows corrected",
         "isolates": "the effect of the row-level anomalies",
         "dataset": q4.dataset, "assumptions": q4.assumptions, "overrides": {"correct_anomalies": True},
         "engine_version": q4.engine_version, "scenarios": 200, "depends_on": "data:row_anomalies"},
        {"key": "capital_changes", "label": "Isolate the endorsed capital changes",
         "isolates": "the share of the data effect due to the endorsed capital changes",
         "dataset": q4.dataset, "assumptions": q4.assumptions, "overrides": {"only_capital_changes": True},
         "engine_version": q4.engine_version, "scenarios": 200, "depends_on": "data:capital_changes"},
        {"key": "convergence_5000", "label": "Re-run the Q4 valuation with 5 000 scenarios",
         "isolates": "whether the stochastic average has converged at 1 000 scenarios",
         "dataset": q4.dataset, "assumptions": q4.assumptions, "overrides": {},
         "engine_version": q4.engine_version, "scenarios": 5000, "depends_on": "convergence"},
    ]


def decomposition_template() -> list[dict[str, Any]]:
    """The canonical four-step chain between the two valuation runs."""
    return [c for c in candidate_steps() if c["key"] in CORE_STEPS]


def fingerprint(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:12]

"""The deterministic core: controls, attribution, verification. No model, no network."""
from app import axis_sim, policy


def test_rollforward_and_controls_pass():
    r = axis_sim.data_reconcile("DS-2026Q3", "DS-2026Q4")
    names = [c["name"] for c in r["controls"]]
    assert names == ["policy_count_rollforward", "premium_vs_accounting", "row_validation", "attribute_continuity"]
    assert r["all_ok"] is True
    assert r["duplicates"] == 20


def test_full_decomposition_explains_everything():
    chain = ["RUN-2026Q3-VAL"]
    for step in axis_sim.decomposition_template():
        run = axis_sim.run_submit(step["label"], step["dataset"], step["assumptions"],
                                  step["overrides"], step["engine_version"])
        chain.append(run["id"])
    chain.append("RUN-2026Q4-VAL")
    cmp = axis_sim.results_compare(chain)
    deltas = [r["delta_m"] for r in cmp["rows"][1:]]
    assert deltas == [9.2, 6.1, 2.9, -1.2, 0.0]
    assert cmp["total_move_m"] == 17.0
    assert cmp["unexplained_m"] == 0.0


def test_partial_decomposition_leaves_a_residual_visible():
    first = axis_sim.decomposition_template()[0]
    run = axis_sim.run_submit(first["label"], first["dataset"], first["assumptions"],
                              first["overrides"], first["engine_version"])
    cmp = axis_sim.results_compare(["RUN-2026Q3-VAL", run["id"], "RUN-2026Q4-VAL"])
    assert cmp["rows"][1]["delta_m"] == 9.2
    assert cmp["rows"][2]["delta_m"] == 7.8   # what the missing steps would have explained


def test_docs_search_returns_citable_sources():
    hits = axis_sim.docs_search("release notes engine version 2026.3")
    assert hits and hits[0]["id"] in {"RN-2026.3", "KB-2540"}


def test_note_guardrail_rejects_unknown_figures_and_sources():
    ok = policy.validate_note("The move is 17.0 M, of which 9.2 M is data [PROC-RECON].", {"17.0", "9.2"}, {"PROC-RECON"})
    assert ok["ok"]
    bad = policy.validate_note("The move is 18.0 M [RN-9999].", {"17.0"}, {"PROC-RECON"})
    assert not bad["ok"] and bad["unknown_sources"] == ["RN-9999"] and bad["unknown_figures"] == ["18.0"]


def test_policy_requires_approval_for_compute_and_blocks_automation():
    d = policy.evaluate("compute", "agent")
    assert not d.allowed and d.needs_approval
    assert policy.evaluate("compute", "agent", approved=True).allowed
    assert not policy.evaluate("compute", "automation").allowed
    assert policy.evaluate("read", "automation").allowed


def test_catalogue_exceeds_budget_and_core_fits():
    from app.config import CASE_COMPUTE_BUDGET
    cat = axis_sim.candidate_steps()
    assert len(cat) == 10 and [c["key"] for c in cat][:4] == list(axis_sim.CORE_STEPS)
    assert axis_sim.plan_cost(cat)["grid_units"] == 124 > CASE_COMPUTE_BUDGET
    assert axis_sim.plan_cost(axis_sim.decomposition_template())["grid_units"] == 40 <= CASE_COMPUTE_BUDGET


def test_secondary_runs_cannot_change_the_answer():
    base = axis_sim.run_submit("q4 official twin", "DS-2026Q4", "AS-2026Q4", {}, "2026.3")["reserve_m"]
    for c in axis_sim.candidate_steps()[4:]:
        r = axis_sim.run_submit(c["label"], c["dataset"], c["assumptions"], c["overrides"], c["engine_version"], c["scenarios"])
        expected = base if c["engine_version"] == "2026.3" else round(base + 1.2, 1)
        assert r["reserve_m"] == expected, c["key"]


def test_rule_excludes_unchanged_assumptions_before_the_planner():
    from app.graph import prefilter_candidates
    diff = axis_sim.assumptions_diff("AS-2026Q3", "AS-2026Q4")
    offered, by_rule = prefilter_candidates(axis_sim.candidate_steps(), diff)
    assert sorted(e["key"] for e in by_rule) == ["expense_loading", "lapse_table"]
    assert all("unchanged" in e["reason"] for e in by_rule)
    assert len(offered) == 8 and {c["key"] for c in offered} >= set(axis_sim.CORE_STEPS)
    assert axis_sim.plan_cost(offered)["grid_units"] == 104

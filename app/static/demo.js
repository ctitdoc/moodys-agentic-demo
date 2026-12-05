(() => {
  const $ = (s) => document.querySelector(s);
  let current = null, source = null;

  const kinds = {
    case_opened: "Case opened", policy: "Policy", tool_call: "Tool call", tool_result: "Tool result",
    llm_call: "Model call", llm_result: "Model result", approval_requested: "Approval requested",
    approval: "Approval", guardrail: "Guardrail", decision: "Decision", rule: "Rule", error: "Error", idle: "Idle",
  };

  function short(obj) {
    const s = JSON.stringify(obj, null, 0);
    return s.length > 240 ? s.slice(0, 240) + "…" : s;
  }

  function render(ev) {
    const li = document.createElement("li");
    li.className = "ev " + ev.kind;
    const t = new Date(ev.ts * 1000).toLocaleTimeString();
    let detail = "";
    const p = ev.payload || {};
    if (ev.kind === "policy") detail = `${ev.name}: ${p.reason}${p.needs_approval ? " (approval needed)" : ""}`;
    else if (ev.kind === "tool_call") detail = `${ev.name} v${p.version} ${short(p.args)}`;
    else if (ev.kind === "tool_result") detail = `${ev.name} → ${short(p.result)} · fp ${p.fingerprint}`;
    else if (ev.kind === "llm_call") detail = `${ev.actor} asks ${ev.name} for the ${p.purpose}` + (p.trace_url ? ` — <a href="${p.trace_url}" target="_blank" rel="noopener">trace</a>` : "");
    else if (ev.kind === "llm_result") detail = p.hypotheses ? `plan: ${p.steps.length} runs kept (${p.grid_units} units), ${(p.excluded || []).length} left out (${p.grid_units_saved} units saved) · hypotheses: ${p.hypotheses.join(" · ")}` : `note drafted (${p.chars} chars)`;
    else if (ev.kind === "approval_requested") detail = `${p.steps.length} runs, ${p.cost.grid_units} of ${p.budget} grid units, ~${p.cost.estimated_minutes} min; ${(p.excluded || []).length} runs left out by the planner, ${(p.excluded_by_rule || []).length} by rule`;
    else if (ev.kind === "rule") detail = `${ev.name}: ${(p.excluded || []).length} runs excluded by rule (${p.grid_units_saved} units) — ${(p.excluded || []).map(x => x[0]).join(", ")}; ${(p.offered_to_planner || []).length} offered to the planner`;
    else if (ev.kind === "approval") detail = `${p.approved ? "approved" : "rejected"} by ${p.by}${p.comment ? " — " + p.comment : ""}`;
    else if (ev.kind === "guardrail") detail = p.ok ? `note verified: ${p.cited_sources.length} citations, ${p.figures.length} figures all in the record` : `note refused: unknown sources ${p.unknown_sources} unknown figures ${p.unknown_figures}`;
    else if (ev.kind === "error") detail = p.error;
    else if (ev.kind === "idle") detail = `status ${p.snapshot && p.snapshot.status}`;
    else detail = short(p);
    li.innerHTML = `<span class="t">${t}</span><span class="k">${kinds[ev.kind] || ev.kind}</span><span class="d"></span>`;
    if (ev.kind === "llm_call") li.querySelector(".d").innerHTML = detail; else li.querySelector(".d").textContent = detail;
    $("#trace").appendChild(li);
    li.scrollIntoView({ block: "nearest" });
  }

  async function refreshState() {
    const r = await fetch(`/api/cases/${current}`);
    if (!r.ok) return;
    const data = await r.json();
    const snap = data.snapshot;
    const pending = snap.pending_approval;
    const box = $("#approval");
    if (pending) {
      box.classList.remove("hidden");
      const step = (s) => typeof s === "string" ? `<li>${s}</li>` : `<li><strong>${s.label}</strong> <small>(${s.grid_units} units)</small><br><span class="why">${s.rationale}</span></li>`;
      const excl = (list) => (list || []).map(e => `<li><strong>${e.label}</strong> <small>(${e.grid_units} units saved)</small><br><span class="why">${e.reason}</span></li>`).join("");
      const excluded = excl(pending.excluded), byRule = excl(pending.excluded_by_rule);
      $("#approval-body").innerHTML = `<p>${pending.what}</p><h4>Kept by the planner</h4><ul class="plan">${pending.steps.map(step).join("")}</ul>
        <p>Cost: <strong>${pending.cost.grid_units}</strong> grid units of a budget of ${pending.budget ?? "?"}, about ${pending.cost.estimated_minutes} minutes.</p>
        ${excluded ? `<h4>Left out by the planner <small>(${pending.grid_units_saved} units saved, judgement on the facts)</small></h4><ul class="plan excluded">${excluded}</ul>` : ""}
        ${byRule ? `<h4>Left out by rule, before the planner <small>(${pending.grid_units_saved_by_rule} units saved, deterministic)</small></h4><ul class="plan excluded">${byRule}</ul>` : ""}
        <p>Planner's hypotheses: ${pending.hypotheses.join(" · ")}</p>
        ${pending.note_to_actuary ? `<p class="note-to">“${pending.note_to_actuary}”</p>` : ""}`;
    } else box.classList.add("hidden");
    const v = snap.values || {};
    if (v.note) {
      $("#result").classList.remove("hidden");
      $("#note").textContent = v.note;
      const rows = (v.attribution && v.attribution.rows) || [];
      $("#attribution").innerHTML = `<tr><th>Step</th><th>Run</th><th>Reserve (M)</th><th>Delta (M)</th></tr>` +
        rows.map(r => `<tr><td>${r.effect || ""}</td><td><code>${r.run}</code></td><td>${r.reserve_m}</td><td>${r.delta_m === null ? "" : r.delta_m}</td></tr>`).join("") +
        `<tr class="hl"><td colspan="3">Total move / explained / unexplained</td><td>${v.attribution.total_move_m} / ${v.attribution.explained_m} / ${v.attribution.unexplained_m}</td></tr>`;
      $("#verification").textContent = JSON.stringify(v.verification, null, 1);
    } else $("#result").classList.add("hidden");
  }

  function follow(caseId) {
    current = caseId;
    $("#caseid").textContent = caseId;
    $("#trace").innerHTML = "";
    $("#result").classList.add("hidden");
    if (source) source.close();
    source = new EventSource(`/api/cases/${caseId}/events`);
    source.onmessage = () => {};
    for (const k of Object.keys(kinds)) source.addEventListener(k, (e) => {
      render(JSON.parse(e.data));
      if (k === "idle" || k === "approval_requested") refreshState();
    });
    source.onerror = () => { source.close(); refreshState(); };
    refreshState();
  }

  $("#open").addEventListener("submit", async (e) => {
    e.preventDefault();
    const r = await fetch("/api/cases", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: $("#question").value }) });
    const { case_id } = await r.json();
    const li = document.createElement("li");
    li.innerHTML = `<a href="#" data-case="${case_id}">${case_id}</a> <small>new</small>`;
    $("#cases").prepend(li);
    follow(case_id);
  });

  $("#cases").addEventListener("click", (e) => {
    const a = e.target.closest("a[data-case]");
    if (!a) return;
    e.preventDefault();
    follow(a.dataset.case);
  });

  async function decide(approved) {
    const comment = approved ? "Plan is reasonable; go ahead." : "Not now.";
    const r = await fetch(`/api/cases/${current}/decision`, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approved, by: "actuary", comment }) });
    if (r.ok) { $("#approval").classList.add("hidden"); follow(current); }
  }
  $("#approve").addEventListener("click", () => decide(true));
  $("#reject").addEventListener("click", () => decide(false));
})();

# Governed agentic orchestration for an actuarial platform — a working demo

One quarter-end question, "why did the reserve move?", answered by an orchestration layer
where **code computes, the model chooses and explains, and an actuary approves anything
that costs or changes state**. Every step lands on an execution ledger.

Live: <https://moodys.sitems.org> · Scenario and architecture pages are part of the app.

## What it shows

- A **LangGraph** state graph per case, checkpointed in SQLite, interrupted at a human
  approval gate and resumed by command, so a case can wait for its actuary.
- A **governed tool registry** (`app/registry.py`): each capability declares its effect
  (read, compute, write, publish), version and owner; every call passes through the
  **policy engine** (`app/policy.py`) and is written to the **ledger** (`app/ledger.py`).
  The same registry is served over **MCP** (`app/mcp_server.py`).
- **Two model calls** per case, no more. First, the investigation plan: a rule in code first
  excludes the candidate runs that isolate an assumption the diff shows unchanged (what code
  can decide, code decides); then, from the eight remaining candidates of a catalogue worth
  124 grid units and a case budget of 60, the model selects the runs that can change the
  answer, in an attributable order, and explains why it leaves the others out; the structured
  output is restricted to the catalogue. Second, the analysis
  note. A deterministic **guardrail** refuses a note whose figures or citations are not in
  the record.
- A **deterministic simulator** of the actuarial platform (`app/axis_sim.py`): datasets,
  assumptions, runs, grid cost, a documentation base with citable sources. Synthetic data.

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env            # set OPENAI_API_KEY (or an Anthropic key and provider)
.venv/bin/pytest -q             # the deterministic core
.venv/bin/uvicorn app.main:app --port 8089 --reload
```

Then open <http://localhost:8089/demo>, open a case, approve the runs, read the note.

With Docker: `docker compose up --build`. Production: see `deploy/ovh/RUNBOOK.md`.

## Layout

```
app/axis_sim.py     deterministic stand-in for the modeling platform (tools)
app/registry.py     governed tool registry: contracts, policy, ledger on every call
app/policy.py       effects, roles, approvals, budget, output guardrail
app/ledger.py       append-only SQLite ledger, live fan-out to the UI
app/graph.py        the LangGraph case graph: gather → plan → gate → execute → attribute → draft → verify
app/runner.py       background execution and SSE subscriptions
app/main.py         FastAPI: pages, case API, live trace
app/mcp_server.py   the registry over MCP (stdio or streamable HTTP)
docs/               scenario, architecture, presentation notes
deploy/ovh/         vhost and runbook for the shared server
tests/              the deterministic core under test
```

## Honest limits

This is a demonstration built in a few days for a technical interview. The actuarial
system is simulated; the figures are synthetic; there is one scenario; policies are code,
not a store; there is no Kubernetes, no evaluation suite, no multi-tenant isolation. The
architecture page says which parts of the target layer are implemented and which are not.

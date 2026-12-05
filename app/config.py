"""Runtime configuration, read once from the environment.

Everything that differs between a laptop and the server is an environment variable
with a default that works locally. Secrets never live in the repository.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("MOODYS_DEMO_DATA_DIR", ROOT / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

# LLM provider. The graph only needs a chat model that supports structured output;
# the provider is a configuration choice, not an architectural one.
LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "openai")
LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-5.4")

# Public base URL, used in the presentation page and in the ledger export.
BASE_URL = os.environ.get("MOODYS_DEMO_BASE_URL", "http://localhost:8089")

# Per-case compute budget, in simulated "grid units". The policy engine refuses a plan
# that exceeds it before anything is submitted. The canonical four-step chain costs 40;
# the whole catalogue of candidate runs costs 124, so the planner has to choose.
CASE_COMPUTE_BUDGET = int(os.environ.get("MOODYS_DEMO_COMPUTE_BUDGET", "60"))

LEDGER_PATH = DATA_DIR / "ledger.sqlite"
CHECKPOINT_PATH = DATA_DIR / "checkpoints.sqlite"

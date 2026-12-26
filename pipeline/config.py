"""Settings shared by the pipeline steps."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED_COMPANIES = ROOT / "pipeline" / "seed" / "companies.csv"

# The agency this pipeline runs for. Every row it writes carries this agency's id.
AGENCY_NAME = "Northbeam Talent"


def load_env() -> None:
    """Read KEY=value lines from .env into the environment. Existing values win."""
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def require(name: str) -> str:
    """Return a setting from the environment, or stop with a clear message."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"{name} is missing. Add it to the .env file in the project folder.")
    return value

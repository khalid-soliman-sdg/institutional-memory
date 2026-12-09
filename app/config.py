"""Shared settings for the team-memory app.

The repo's .env wins over the shell (override=True), so a Console key and its
ANTHROPIC_BASE_URL in .env are used even if the shell points elsewhere.
"""

import json
import os
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env", override=True)

CLIENT_ID = os.getenv("IM_CLIENT_ID", "northwind")
CLIENT_NAME = os.getenv("IM_CLIENT_NAME", "Northwind Retail")
SEED_DIR = ROOT / "synthetic-data" / CLIENT_ID
RUNTIME_DIR = ROOT / "runtime"            # local, git-ignored: transcripts of new conversations
IDS_FILE = ROOT / ".app_ids.json"         # git-ignored: agent / environment / memory store ids

# Prefix of this client's files inside the memory store.
MEMORY_PREFIX = f"/clients/{CLIENT_ID}/"

EXTRACT_MODEL = os.getenv("IM_EXTRACT_MODEL", "claude-sonnet-5-5")
EXTRACT_EFFORT = os.getenv("IM_EXTRACT_EFFORT", "low")   # ignored on models without effort
AGENT_MODEL = os.getenv("IM_AGENT_MODEL", "claude-sonnet-5-5")


def client() -> Anthropic:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("Put ANTHROPIC_API_KEY in .env (see .env.example).")
    return Anthropic()


def team() -> dict:
    return json.loads((SEED_DIR / "team.json").read_text(encoding="utf-8"))


def today() -> str:
    """The app's 'today'. Defaults to the demo date in team.json so the seed data lines up."""
    return os.getenv("IM_TODAY") or team().get("demo_date")


def load_ids() -> dict:
    return json.loads(IDS_FILE.read_text()) if IDS_FILE.exists() else {}


def save_ids(ids: dict) -> None:
    IDS_FILE.write_text(json.dumps(ids, indent=2))

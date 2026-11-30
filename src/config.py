
"""Shared configuration for the Expense Claims application."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]

# Load project environment without overwriting existing OS variables.
load_dotenv(ROOT / ".env")

# API and model
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
VOYAGE_API_KEY = os.environ.get("VOYAGE_API_KEY")
MODEL = os.environ.get("COURSE_MODEL") or None

# Optional LangSmith tracing
LANGSMITH_TRACING = os.environ.get("LANGSMITH_TRACING", "false").lower() == "true"
LANGSMITH_API_KEY = os.environ.get("LANGSMITH_API_KEY")
LANGSMITH_PROJECT = os.environ.get("LANGSMITH_PROJECT") or "expenses-claimsAI"
LANGSMITH_AGENT_ENVIRONMENT = os.environ.get(
    "LANGSMITH_AGENT_ENVIRONMENT", "local"
)
LANGSMITH_ENDPOINT = os.environ.get("LANGSMITH_ENDPOINT")

# Project directories
DATA = ROOT / "data"
INBOX = ROOT / "inbox"
OUTBOX = ROOT / "outbox"
RESULTS = ROOT / "results"
EVIDENCE = ROOT / "evidence"
SESSIONS = ROOT / "sessions"


def ensure_dirs():
    """Create runtime directories if they do not exist."""
    for directory in (INBOX, OUTBOX, RESULTS, EVIDENCE, SESSIONS):
        directory.mkdir(parents=True, exist_ok=True)

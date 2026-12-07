"""Pytest fixtures isolating synthetic SQLite DB, sessions, and memory per test."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from autodeal_agent.config import get_settings
from autodeal_agent.db.seeder import seed_synthetic_inventory
from autodeal_agent.observability.metrics import get_metrics_registry


@pytest.fixture(autouse=True)
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point settings to a temporary seeded SQLite database for every test."""
    db_file = tmp_path / "test_inventory.db"
    session_db = tmp_path / "test_sessions.db"
    memory_file = tmp_path / "test_memory.json"

    monkeypatch.setenv("AUTODEAL_DB_PATH", str(db_file))
    monkeypatch.setenv("SESSION_DB_URL", f"sqlite+aiosqlite:///{session_db}")
    monkeypatch.setenv("MEMORY_FILE_PATH", str(memory_file))
    get_settings.cache_clear()
    get_metrics_registry().reset()

    seed_synthetic_inventory(db_path=db_file, num_vehicles=40, reset=True)
    return db_file


class DummyToolContext:
    """Lightweight ToolContext stub supporting state, escalation, and HITL confirmation."""

    def __init__(self) -> None:
        self.state: dict[str, object] = {}
        self.actions = SimpleNamespace(escalate=False)
        self.invocation_id = "test-inv-1"
        self.function_call_id = "test-fc-1"
        self.tool_confirmation = None
        self.confirmation_requests: list[dict[str, object]] = []

    def request_confirmation(self, *, hint: str | None = None, payload: object = None) -> None:
        self.confirmation_requests.append({"hint": hint, "payload": payload})


@pytest.fixture
def dummy_tool_context() -> DummyToolContext:
    """Provide a fresh DummyToolContext for each test."""
    return DummyToolContext()

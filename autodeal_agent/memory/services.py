"""Persistent session and cross-session memory services for ADK Runner."""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import override

from google.adk.events.event import Event
from google.adk.memory import BaseMemoryService
from google.adk.memory.in_memory_memory_service import InMemoryMemoryService
from google.adk.sessions import (
    BaseSessionService,
    DatabaseSessionService,
    InMemorySessionService,
    Session,
)

from autodeal_agent.config import Settings, get_settings

logger = logging.getLogger("autodeal.memory")


class PersistentJsonMemoryService(InMemoryMemoryService):
    """Disk-backed extension of ADK InMemoryMemoryService for cross-session recall.

    Persists session events to a local JSON store so buyer preferences and past
    negotiation decisions survive process restarts without external cloud dependencies.
    In production Vertex AI deployments, swap this factory for VertexAiMemoryBankService.
    """

    def __init__(self, storage_path: str | Path) -> None:
        super().__init__()
        self.storage_path = Path(storage_path)
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self._load_from_disk()

    def _load_from_disk(self) -> None:
        if not self.storage_path.exists():
            return
        try:
            raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("Failed to load memory store %s: %s", self.storage_path, exc)
            return

        with self._lock:
            for composite_key, sessions_map in raw.get("sessions", {}).items():
                if "::" not in composite_key:
                    continue
                app_name, user_id = composite_key.split("::", 1)
                user_key = (app_name, user_id)
                loaded_sessions: dict[str | None, list[Event]] = {}
                for sess_key, raw_events in sessions_map.items():
                    real_sess_key = None if sess_key == "__none__" else sess_key
                    events: list[Event] = []
                    for ev_data in raw_events:
                        try:
                            events.append(Event.model_validate(ev_data))
                        except Exception:
                            continue
                    loaded_sessions[real_sess_key] = events
                self._session_events[user_key] = loaded_sessions

    def _flush_to_disk(self) -> None:
        serializable: dict[str, dict[str, list[dict[str, object]]]] = {}
        with self._lock:
            for (app_name, user_id), sessions_map in self._session_events.items():
                composite_key = f"{app_name}::{user_id}"
                serializable[composite_key] = {}
                for sess_key, events in sessions_map.items():
                    key_str = "__none__" if sess_key is None else str(sess_key)
                    serializable[composite_key][key_str] = [
                        ev.model_dump(mode="json", exclude_none=True) for ev in events
                    ]

        payload = {"version": 1, "sessions": serializable}
        tmp_path = self.storage_path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp_path.replace(self.storage_path)

    @override
    async def add_session_to_memory(self, session: Session) -> None:
        await super().add_session_to_memory(session)
        self._flush_to_disk()

    @override
    async def add_events_to_memory(
        self,
        *,
        app_name: str,
        user_id: str,
        events: Sequence[Event],
        session_id: str | None = None,
        custom_metadata: Mapping[str, object] | None = None,
    ) -> None:
        await super().add_events_to_memory(
            app_name=app_name,
            user_id=user_id,
            events=events,
            session_id=session_id,
            custom_metadata=custom_metadata,
        )
        self._flush_to_disk()

    @override
    async def delete_memory(
        self,
        *,
        app_name: str,
        user_id: str,
        memory_id: str | None = None,
    ) -> None:
        await super().delete_memory(app_name=app_name, user_id=user_id, memory_id=memory_id)
        self._flush_to_disk()


def create_session_service(
    settings: Settings | None = None,
    *,
    in_memory: bool = False,
) -> BaseSessionService:
    """Create a persistent SQLite-backed ADK session service (or in-memory for unit tests)."""
    if in_memory:
        return InMemorySessionService()

    cfg = settings or get_settings()
    db_url = cfg.session_db_url
    if db_url.startswith("sqlite:///"):
        # Ensure parent directory exists and async driver is used
        raw_path = db_url.removeprefix("sqlite:///")
        Path(raw_path).parent.mkdir(parents=True, exist_ok=True)
        db_url = f"sqlite+aiosqlite:///{raw_path}"
    elif db_url.startswith("sqlite+aiosqlite:///") and ":memory:" not in db_url:
        raw_path = db_url.removeprefix("sqlite+aiosqlite:///")
        Path(raw_path).parent.mkdir(parents=True, exist_ok=True)

    return DatabaseSessionService(db_url=db_url)


def create_memory_service(settings: Settings | None = None) -> BaseMemoryService:
    """Create the disk-backed cross-session memory service."""
    cfg = settings or get_settings()
    return PersistentJsonMemoryService(cfg.memory_file_path)

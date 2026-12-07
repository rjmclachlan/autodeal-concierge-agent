"""Unit tests for persistent JSON memory service and SQLite session factory."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from google.adk.events.event import Event
from google.adk.sessions import DatabaseSessionService, Session
from google.genai import types

from autodeal_agent.config import get_settings
from autodeal_agent.memory.services import (
    PersistentJsonMemoryService,
    create_memory_service,
    create_session_service,
)


@pytest.mark.asyncio
async def test_persistent_json_memory_survives_reload(tmp_path: Path):
    mem_path = tmp_path / "mem.json"
    svc1 = PersistentJsonMemoryService(mem_path)

    session = Session(
        id="sess-1",
        app_name="autodeal_agent",
        user_id="buyer_1",
        events=[
            Event(
                author="user",
                content=types.Content(
                    role="user",
                    parts=[
                        types.Part(
                            text="My max OTD budget is $72,000 for a Daytona Gray Sportback."
                        )
                    ],
                ),
            )
        ],
    )
    await svc1.add_session_to_memory(session)
    assert mem_path.exists()

    # Instantiate fresh service from disk and verify keyword recall
    svc2 = PersistentJsonMemoryService(mem_path)
    resp = await svc2.search_memory(
        app_name="autodeal_agent",
        user_id="buyer_1",
        query="Daytona Gray budget",
    )
    assert len(resp.memories) == 1
    assert "72,000" in resp.memories[0].content.parts[0].text


@pytest.mark.asyncio
async def test_session_and_memory_factories():
    settings = get_settings()
    sess_svc = create_session_service(settings)
    assert isinstance(sess_svc, DatabaseSessionService)
    created = await sess_svc.create_session(app_name="autodeal_agent", user_id="buyer_test")
    assert created.id

    mem_svc = create_memory_service(settings)
    assert isinstance(mem_svc, PersistentJsonMemoryService)


@pytest.mark.asyncio
async def test_concurrent_non_blocking_memory_writes(tmp_path: Path):
    mem_path = tmp_path / "concurrent_mem.json"
    svc = PersistentJsonMemoryService(mem_path)

    async def _ingest(idx: int) -> None:
        session = Session(
            id=f"sess-{idx}",
            app_name="autodeal_agent",
            user_id="concurrent_buyer",
            events=[
                Event(
                    author="user",
                    content=types.Content(
                        role="user",
                        parts=[types.Part(text=f"Tracking S5 option #{idx} under $73,000.")],
                    ),
                )
            ],
        )
        await svc.add_session_to_memory(session)

    await asyncio.gather(*[_ingest(i) for i in range(5)])

    reloaded = PersistentJsonMemoryService(mem_path)
    resp = await reloaded.search_memory(
        app_name="autodeal_agent",
        user_id="concurrent_buyer",
        query="Tracking S5 option",
    )
    assert len(resp.memories) == 5

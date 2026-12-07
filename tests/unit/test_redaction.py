"""Unit tests for active PII redaction across text, payloads, and memory persistence."""

from __future__ import annotations

from pathlib import Path

import pytest
from google.adk.events.event import Event
from google.adk.sessions import Session
from google.genai import types

from autodeal_agent.memory.services import PersistentJsonMemoryService
from autodeal_agent.observability.redaction import PIIRedactor


def test_pii_redactor_scrubs_sensitive_data_but_preserves_vins_and_prices():
    sample = (
        "Buyer Alex Rivera (alex.rivera@example.com, 415-555-0199, SSN 123-45-6789, "
        "lives at 742 Evergreen Terrace Ave, card 4111-2222-3333-4444, key AIzaSyDummySecretToken1234567890) "
        "wants VIN WAUSYNT0000001031 at $64,890.00 OTD."
    )
    cleaned, count = PIIRedactor.redact_text(sample)
    assert count >= 5
    assert "alex.rivera@example.com" not in cleaned
    assert "415-555-0199" not in cleaned
    assert "123-45-6789" not in cleaned
    assert "4111-2222-3333-4444" not in cleaned
    assert "742 Evergreen Terrace Ave" not in cleaned
    assert "AIzaSyDummySecretToken1234567890" not in cleaned
    assert "[REDACTED_EMAIL]" in cleaned
    assert "[REDACTED_PHONE]" in cleaned
    assert "[REDACTED_SSN]" in cleaned
    assert "[REDACTED_CREDIT_CARD]" in cleaned
    assert "[REDACTED_ADDRESS]" in cleaned
    assert "[REDACTED_SECRET]" in cleaned
    # Regression guard: synthetic VIN and vehicle price must NOT be corrupted
    assert "WAUSYNT0000001031" in cleaned
    assert "$64,890.00" in cleaned


@pytest.mark.asyncio
async def test_memory_service_redacts_pii_before_disk_persistence(tmp_path: Path):
    mem_path = tmp_path / "redacted_mem.json"
    svc = PersistentJsonMemoryService(mem_path)

    session = Session(
        id="sess-pii",
        app_name="autodeal_agent",
        user_id="buyer_pii",
        events=[
            Event(
                author="user",
                content=types.Content(
                    role="user",
                    parts=[
                        types.Part(
                            text=(
                                "Email me quotes at buyer@testmail.org or call (510) 555-0144 "
                                "for VIN WAUSYNT0000001031."
                            )
                        )
                    ],
                ),
            )
        ],
    )
    await svc.add_session_to_memory(session)
    disk_raw = mem_path.read_text(encoding="utf-8")
    assert "buyer@testmail.org" not in disk_raw
    assert "555-0144" not in disk_raw
    assert "[REDACTED_EMAIL]" in disk_raw
    assert "[REDACTED_PHONE]" in disk_raw
    assert "WAUSYNT0000001031" in disk_raw

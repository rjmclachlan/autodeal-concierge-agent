"""Unit tests for Human-in-the-Loop (HITL) counter-offer confirmation gates."""

from __future__ import annotations

from google.adk.tools.tool_confirmation import ToolConfirmation

from autodeal_agent.db import repository
from autodeal_agent.schemas import SendCounterOfferResponse
from autodeal_agent.tools.inventory_tools import search_inventory
from autodeal_agent.tools.negotiation_tools import send_counter_offer_email


def test_send_counter_offer_email_hitl_lifecycle(dummy_tool_context):
    vin = search_inventory(limit=1).vehicles[0].vin

    # 1. Without human confirmation, tool must pause and call request_confirmation
    pending = send_counter_offer_email(
        vin=vin,
        subject=f"OTD Offer on VIN {vin}",
        email_body="We can close today at $69,500 OTD with zero add-ons.",
        offer_otd_usd=69500.0,
        tool_context=dummy_tool_context,
    )
    assert isinstance(pending, SendCounterOfferResponse)
    assert pending.status == "pending_confirmation"
    assert pending.confirmation_required is True
    assert pending.dispatched is False
    assert len(dummy_tool_context.confirmation_requests) == 1
    assert vin in str(dummy_tool_context.confirmation_requests[0]["hint"])

    # 2. If human rejects confirmation, dispatch is aborted cleanly
    dummy_tool_context.tool_confirmation = ToolConfirmation(
        hint="Confirm?",
        confirmed=False,
    )
    rejected = send_counter_offer_email(
        vin=vin,
        subject=f"OTD Offer on VIN {vin}",
        email_body="We can close today at $69,500 OTD with zero add-ons.",
        offer_otd_usd=69500.0,
        tool_context=dummy_tool_context,
    )
    assert rejected.status == "error"
    assert rejected.error_code == "HUMAN_REJECTED"
    assert rejected.dispatched is False

    # 3. If human approves confirmation, outbound offer is logged and state updated
    dummy_tool_context.tool_confirmation = ToolConfirmation(
        hint="Confirm?",
        confirmed=True,
    )
    approved = send_counter_offer_email(
        vin=vin,
        subject=f"OTD Offer on VIN {vin}",
        email_body="We can close today at $69,500 OTD with zero add-ons.",
        offer_otd_usd=69500.0,
        tool_context=dummy_tool_context,
    )
    assert approved.status == "ok"
    assert approved.dispatched is True
    assert approved.log_id is not None and approved.log_id > 0
    assert dummy_tool_context.state["negotiation_stage"] == "OFFER_SENT"
    assert dummy_tool_context.state["memory_dirty"] is True

    history = repository.get_negotiation_history(vin)
    assert any(log["direction"] == "OUTBOUND" for log in history["logs"])

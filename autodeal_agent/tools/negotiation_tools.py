"""Buyer preferences, quote logging, HITL offer dispatch, and loop-termination tools."""

from __future__ import annotations

from typing import Any

from google.adk.tools import ToolContext

from autodeal_agent.config import DEFAULT_BUYER_PROFILE
from autodeal_agent.db import repository
from autodeal_agent.domain.otd import compute_otd_breakdown, compute_otd_matrix
from autodeal_agent.schemas import (
    BuyerPreferences,
    BuyerPreferencesResponse,
    LogQuoteResponse,
    NegotiationHistoryData,
    NegotiationHistoryResponse,
    NegotiationLogEntry,
    QuoteComparisonResult,
    QuoteRecord,
    SendCounterOfferResponse,
    StrategyApprovalResponse,
)


def save_buyer_preferences(
    max_otd_budget: float | None = None,
    preferred_trim: str | None = None,
    require_adaptive_damping: bool | None = None,
    require_sport_seats: bool | None = None,
    sales_tax_rate_pct: float | None = None,
    finance_apr_pct: float | None = None,
    target_region: str | None = None,
    tool_context: ToolContext | None = None,
) -> BuyerPreferencesResponse:
    """Save or update buyer budget, spec requirements, and tax/APR assumptions.

    Persists preferences under user:preferences in session state and marks session
    memory dirty so preferences carry over across future sessions.

    Args:
        max_otd_budget: Target maximum Out-The-Door budget in USD.
        preferred_trim: Preferred trim level (e.g., 'Premium Plus', 'Prestige').
        require_adaptive_damping: Whether Sport Adaptive Damping suspension is required.
        require_sport_seats: Whether Sport Seats Plus (massage/ventilation) are required.
        sales_tax_rate_pct: Local sales tax rate percentage (0-20).
        finance_apr_pct: Expected financing APR percentage (0-25).
        target_region: Preferred geographic search region.
        tool_context: ADK tool context for state persistence.

    Returns:
        Typed BuyerPreferencesResponse confirming the validated buyer preferences.
    """
    current = dict(DEFAULT_BUYER_PROFILE)
    if tool_context is not None and isinstance(tool_context.state.get("user:preferences"), dict):
        current.update(tool_context.state["user:preferences"])

    updates: dict[str, Any] = {
        "max_otd_budget": max_otd_budget,
        "preferred_trim": preferred_trim,
        "require_adaptive_damping": require_adaptive_damping,
        "require_sport_seats": require_sport_seats,
        "sales_tax_rate_pct": sales_tax_rate_pct,
        "finance_apr_pct": finance_apr_pct,
        "target_region": target_region,
    }
    for key, val in updates.items():
        if val is not None:
            current[key] = val

    try:
        validated = BuyerPreferences(**current)
    except Exception as exc:
        return BuyerPreferencesResponse(
            status="error",
            error_code="INVALID_PREFERENCES",
            message=f"Invalid buyer preference value: {exc}",
        )

    if tool_context is not None:
        tool_context.state["user:preferences"] = validated.model_dump()
        tool_context.state["memory_dirty"] = True

    return BuyerPreferencesResponse(status="ok", preferences=validated)


def get_buyer_preferences(tool_context: ToolContext | None = None) -> BuyerPreferencesResponse:
    """Retrieve the active buyer budget, spec requirements, and tax/finance profile.

    Args:
        tool_context: ADK tool context containing user:preferences.

    Returns:
        Typed BuyerPreferencesResponse with current buyer preferences.
    """
    current = dict(DEFAULT_BUYER_PROFILE)
    if tool_context is not None and isinstance(tool_context.state.get("user:preferences"), dict):
        current.update(tool_context.state["user:preferences"])
    return BuyerPreferencesResponse(status="ok", preferences=BuyerPreferences(**current))


def log_dealer_quote(
    vin: str,
    quoted_selling_price: float,
    mandatory_addons: float = 0.0,
    doc_fee: float = 85.0,
    notes: str | None = None,
    tool_context: ToolContext | None = None,
) -> LogQuoteResponse:
    """Log an inbound dealer quote and benchmark it against deterministic OTD tiers.

    Args:
        vin: The 17-character synthetic vehicle VIN.
        quoted_selling_price: Vehicle selling price quoted by the dealer (USD).
        mandatory_addons: Total mandatory dealer add-ons included in the quote (USD).
        doc_fee: Dealer documentation fee in USD (default 85.0).
        notes: Optional salesperson or worksheet notes.
        tool_context: ADK tool context for updating active_vin and negotiation_stage.

    Returns:
        Typed LogQuoteResponse with quote_id, calculated OTD, target tiers,
        and deterministic verdict ('ACCEPT', 'COUNTER_HARD', or 'WALK_AWAY').
    """
    vehicle = repository.get_vehicle_by_vin(vin)
    if vehicle is None:
        return LogQuoteResponse(
            status="error",
            error_code="VEHICLE_NOT_FOUND",
            message=f"Cannot log quote; VIN '{vin}' does not exist.",
        )
    if quoted_selling_price <= 0:
        return LogQuoteResponse(
            status="error",
            error_code="INVALID_PRICE",
            message="quoted_selling_price must be greater than zero.",
        )

    prefs = dict(DEFAULT_BUYER_PROFILE)
    if tool_context is not None and isinstance(tool_context.state.get("user:preferences"), dict):
        prefs.update(tool_context.state["user:preferences"])

    tax_pct = float(prefs.get("sales_tax_rate_pct", 9.75))
    apr_pct = float(prefs.get("finance_apr_pct", 3.99))
    credit = float(prefs.get("captive_credit_usd", 2500.0))

    quote_fees = compute_otd_breakdown(
        selling_price=float(quoted_selling_price),
        sales_tax_rate_pct=tax_pct,
        dealer_adds=float(mandatory_addons),
        doc_fee=float(doc_fee),
    )
    quoted_otd = quote_fees["total_otd"]

    matrix = compute_otd_matrix(
        vehicle,
        sales_tax_rate_pct=tax_pct,
        finance_apr_pct=apr_pct,
        captive_credit_usd=credit,
    )
    tier1_otd = matrix.tiers[0].total_otd
    tier2_otd = matrix.tiers[1].total_otd
    tier3_otd = matrix.tiers[2].total_otd

    if quoted_otd <= tier2_otd and mandatory_addons <= 0.0:
        verdict = "ACCEPT"
        rec_counter = quoted_otd
    elif quoted_otd <= tier3_otd:
        verdict = "COUNTER_HARD"
        rec_counter = tier2_otd
    else:
        verdict = "WALK_AWAY"
        rec_counter = tier1_otd

    quote_id = repository.insert_dealer_quote(
        vin=vehicle["vin"],
        dealer_name=vehicle["dealer_name"],
        quoted_selling_price=float(quoted_selling_price),
        doc_fee=float(doc_fee),
        mandatory_addons_cost=float(mandatory_addons),
        sales_tax=quote_fees["sales_tax"],
        dmv_fees=quote_fees["dmv_fees"],
        total_otd=quoted_otd,
        verdict=verdict,
        notes=notes,
    )

    if tool_context is not None:
        tool_context.state["active_vin"] = vehicle["vin"]
        tool_context.state["negotiation_stage"] = verdict
        tool_context.state["memory_dirty"] = True

    comparison = QuoteComparisonResult(
        quote_id=quote_id,
        vin=vehicle["vin"],
        dealer_name=vehicle["dealer_name"],
        quoted_selling_price=round(float(quoted_selling_price), 2),
        mandatory_addons=round(float(mandatory_addons), 2),
        doc_fee=round(float(doc_fee), 2),
        quoted_otd=quoted_otd,
        tier1_aggressive_otd=tier1_otd,
        tier2_target_otd=tier2_otd,
        tier3_walkaway_otd=tier3_otd,
        verdict=verdict,
        recommended_counter_otd=rec_counter,
        notes=notes,
    )
    return LogQuoteResponse(status="ok", quote_comparison=comparison)


def get_negotiation_history(vin: str) -> NegotiationHistoryResponse:
    """Retrieve all logged dealer quotes and negotiation messages for a VIN.

    Args:
        vin: The 17-character synthetic vehicle VIN.

    Returns:
        Typed NegotiationHistoryResponse with quotes list and chronological logs.
    """
    vehicle = repository.get_vehicle_by_vin(vin)
    if vehicle is None:
        return NegotiationHistoryResponse(
            status="error",
            error_code="VEHICLE_NOT_FOUND",
            message=f"No vehicle found for VIN '{vin}'.",
        )
    raw_history = repository.get_negotiation_history(vin)
    history = NegotiationHistoryData(
        vin=raw_history["vin"],
        quotes=[QuoteRecord(**q) for q in raw_history["quotes"]],
        logs=[NegotiationLogEntry(**entry) for entry in raw_history["logs"]],
    )
    return NegotiationHistoryResponse(status="ok", history=history)


def approve_negotiation_strategy(
    approval_summary: str,
    tool_context: ToolContext | None = None,
) -> StrategyApprovalResponse:
    """Approve the drafted negotiation strategy and exit the critique refinement loop.

    Called exclusively by the StrategyCriticAgent once all OTD math, add-on removals,
    and comparable VIN citations in the draft strategy pass verification.

    Args:
        approval_summary: Concise summary of why the strategy passed verification.
        tool_context: ADK tool context used to set actions.escalate = True.

    Returns:
        Typed StrategyApprovalResponse confirming approval.
    """
    if tool_context is not None:
        tool_context.state["strategy_approved"] = True
        tool_context.state["approval_summary"] = approval_summary
        tool_context.actions.escalate = True

    return StrategyApprovalResponse(
        status="approved",
        approval_summary=approval_summary,
    )


def send_counter_offer_email(
    vin: str,
    subject: str,
    email_body: str,
    offer_otd_usd: float,
    tool_context: ToolContext | None = None,
) -> SendCounterOfferResponse:
    """Dispatch an outbound counter-offer email to a dealership with Human-in-the-Loop approval.

    This high-stakes action pauses for explicit human confirmation via ADK's native
    ToolConfirmation mechanism (`require_confirmation=True` + `request_confirmation`)
    before logging and dispatching the outbound offer.

    Args:
        vin: The 17-character synthetic vehicle VIN being negotiated.
        subject: Concise email subject line referencing the stock number or VIN.
        email_body: Full counter-offer email text to send to the dealer internet manager.
        offer_otd_usd: Exact Out-The-Door USD offer amount proposed in the email.
        tool_context: ADK tool context providing tool_confirmation and request_confirmation.

    Returns:
        Typed SendCounterOfferResponse indicating pending confirmation, rejection, or dispatch.
    """
    vehicle = repository.get_vehicle_by_vin(vin)
    if vehicle is None:
        return SendCounterOfferResponse(
            status="error",
            error_code="VEHICLE_NOT_FOUND",
            message=f"Cannot dispatch counter-offer; VIN '{vin}' does not exist.",
            vin=vin,
        )

    if offer_otd_usd <= 0:
        return SendCounterOfferResponse(
            status="error",
            error_code="INVALID_OFFER_AMOUNT",
            message="offer_otd_usd must be a positive USD amount.",
            vin=vehicle["vin"],
            dealer_name=vehicle["dealer_name"],
        )

    confirmation = getattr(tool_context, "tool_confirmation", None) if tool_context else None
    if confirmation is None:
        if tool_context is not None and hasattr(tool_context, "request_confirmation"):
            tool_context.request_confirmation(
                hint=(
                    f"Confirm sending counter-offer email to {vehicle['dealer_name']} "
                    f"for VIN {vehicle['vin']} at ${offer_otd_usd:,.2f} OTD?"
                ),
                payload={
                    "vin": vehicle["vin"],
                    "dealer_name": vehicle["dealer_name"],
                    "subject": subject,
                    "offer_otd_usd": round(float(offer_otd_usd), 2),
                    "email_preview": email_body[:280],
                },
            )
        return SendCounterOfferResponse(
            status="pending_confirmation",
            message=(
                f"Human approval required before sending ${offer_otd_usd:,.2f} OTD offer "
                f"to {vehicle['dealer_name']} for VIN {vehicle['vin']}."
            ),
            vin=vehicle["vin"],
            dealer_name=vehicle["dealer_name"],
            offer_otd_usd=round(float(offer_otd_usd), 2),
            confirmation_required=True,
            dispatched=False,
        )

    if not confirmation.confirmed:
        return SendCounterOfferResponse(
            status="error",
            error_code="HUMAN_REJECTED",
            message="Counter-offer dispatch was declined by the user.",
            vin=vehicle["vin"],
            dealer_name=vehicle["dealer_name"],
            offer_otd_usd=round(float(offer_otd_usd), 2),
            confirmation_required=False,
            dispatched=False,
        )

    log_id = repository.log_outbound_offer(
        vin=vehicle["vin"],
        dealer_name=vehicle["dealer_name"],
        subject=subject,
        offer_otd_usd=float(offer_otd_usd),
        summary=email_body[:240],
    )
    if tool_context is not None:
        tool_context.state["active_vin"] = vehicle["vin"]
        tool_context.state["negotiation_stage"] = "OFFER_SENT"
        tool_context.state["memory_dirty"] = True

    return SendCounterOfferResponse(
        status="ok",
        message=f"Approved counter-offer logged & dispatched to {vehicle['dealer_name']}.",
        vin=vehicle["vin"],
        dealer_name=vehicle["dealer_name"],
        offer_otd_usd=round(float(offer_otd_usd), 2),
        confirmation_required=False,
        dispatched=True,
        log_id=log_id,
    )

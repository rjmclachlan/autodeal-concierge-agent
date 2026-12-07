"""Deterministic valuation, OTD matrix, and market intelligence tools."""

from __future__ import annotations

from google.adk.tools import ToolContext

from autodeal_agent.config import DEFAULT_BUYER_PROFILE
from autodeal_agent.db import repository
from autodeal_agent.domain.market import build_market_intelligence
from autodeal_agent.domain.otd import compute_otd_matrix
from autodeal_agent.domain.scoring import compute_deal_score
from autodeal_agent.schemas import (
    DealScoreResponse,
    MarketIntelResponse,
    OtdMatrixResponse,
)


def score_vehicle_deal(
    vin: str,
    tool_context: ToolContext | None = None,
) -> DealScoreResponse:
    """Compute a deterministic 0-100 Deal Rating Score for a specific VIN.

    Scores MSRP discount depth, direct dealer website cuts, lot aging pressure,
    regional distance, and buyer configuration spec match.

    Args:
        vin: The 17-character synthetic vehicle VIN.
        tool_context: ADK tool context containing saved user:preferences if set.

    Returns:
        Typed DealScoreResponse with total_score, rating_tier, and point breakdown.
    """
    vehicle = repository.get_vehicle_by_vin(vin)
    if vehicle is None:
        return DealScoreResponse(
            status="error",
            error_code="VEHICLE_NOT_FOUND",
            message=f"No vehicle found for VIN '{vin}'. Search inventory first to get a valid VIN.",
        )

    prefs = dict(DEFAULT_BUYER_PROFILE)
    if tool_context is not None:
        saved_prefs = tool_context.state.get("user:preferences")
        if isinstance(saved_prefs, dict):
            prefs.update(saved_prefs)
        tool_context.state["active_vin"] = vehicle["vin"]

    result = compute_deal_score(vehicle, prefs)
    return DealScoreResponse(status="ok", deal_score=result)


def calculate_otd_matrix(
    vin: str,
    sales_tax_rate_pct: float | None = None,
    finance_apr_pct: float | None = None,
    captive_credit_usd: float | None = None,
    tool_context: ToolContext | None = None,
) -> OtdMatrixResponse:
    """Calculate itemized Out-The-Door (OTD) baseline and 3 negotiation target tiers.

    Deduplicates embedded captive financing credits, strips mandatory dealer add-ons
    from target offers, applies statutory California-style doc/DMV/tax formulas, and
    models the 6-month finance-to-capture-rebate arbitrage profit.

    Args:
        vin: The 17-character synthetic vehicle VIN.
        sales_tax_rate_pct: Optional override sales tax percentage (default from user prefs or 9.75%).
        finance_apr_pct: Optional override APR percentage (default from user prefs or 3.99%).
        captive_credit_usd: Optional captive financing credit in USD (default 2500.0).
        tool_context: ADK tool context containing user:preferences if saved.

    Returns:
        Typed OtdMatrixResponse with baseline dealer OTD and Tier 1/2/3 negotiation targets.
    """
    vehicle = repository.get_vehicle_by_vin(vin)
    if vehicle is None:
        return OtdMatrixResponse(
            status="error",
            error_code="VEHICLE_NOT_FOUND",
            message=f"No vehicle found for VIN '{vin}'. Search inventory first to get a valid VIN.",
        )

    prefs = dict(DEFAULT_BUYER_PROFILE)
    if tool_context is not None:
        saved_prefs = tool_context.state.get("user:preferences")
        if isinstance(saved_prefs, dict):
            prefs.update(saved_prefs)
        tool_context.state["active_vin"] = vehicle["vin"]

    tax_pct = float(
        sales_tax_rate_pct
        if sales_tax_rate_pct is not None
        else prefs.get("sales_tax_rate_pct", 9.75)
    )
    apr_pct = float(
        finance_apr_pct if finance_apr_pct is not None else prefs.get("finance_apr_pct", 3.99)
    )
    credit = float(
        captive_credit_usd
        if captive_credit_usd is not None
        else prefs.get("captive_credit_usd", 2500.0)
    )

    matrix = compute_otd_matrix(
        vehicle,
        sales_tax_rate_pct=tax_pct,
        finance_apr_pct=apr_pct,
        captive_credit_usd=credit,
    )
    return OtdMatrixResponse(status="ok", otd_matrix=matrix)


def analyze_market_intelligence(vin: str) -> MarketIntelResponse:
    """Analyze dealer pricing archetype, regional lot velocity, and cross-shop comps.

    Args:
        vin: The 17-character synthetic vehicle VIN to benchmark against the market.

    Returns:
        Typed MarketIntelResponse with dealer archetype, floorplan velocity,
        top 3 same-trim comparables, and concrete negotiation leverage bullets.
    """
    vehicle = repository.get_vehicle_by_vin(vin)
    if vehicle is None:
        return MarketIntelResponse(
            status="error",
            error_code="VEHICLE_NOT_FOUND",
            message=f"No vehicle found for VIN '{vin}'. Search inventory first to get a valid VIN.",
        )

    active = repository.get_active_vehicles()
    intel = build_market_intelligence(vehicle, active)
    return MarketIntelResponse(status="ok", market_intel=intel)

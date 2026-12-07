"""Unit tests for typed ADK tools, Pydantic outputs, state updates, and errors."""

from __future__ import annotations

from autodeal_agent.schemas import (
    BuyerPreferencesResponse,
    DealScoreResponse,
    LogQuoteResponse,
    MarketIntelResponse,
    NegotiationHistoryResponse,
    OtdMatrixResponse,
    PriceDropsResponse,
    SearchInventoryResponse,
    StrategyApprovalResponse,
    VehicleDetailsResponse,
)
from autodeal_agent.tools.inventory_tools import (
    get_recent_price_drops,
    get_vehicle_details,
    search_inventory,
)
from autodeal_agent.tools.negotiation_tools import (
    approve_negotiation_strategy,
    get_buyer_preferences,
    get_negotiation_history,
    log_dealer_quote,
    save_buyer_preferences,
)
from autodeal_agent.tools.valuation_tools import (
    analyze_market_intelligence,
    calculate_otd_matrix,
    score_vehicle_deal,
)


def test_search_and_details_tools(dummy_tool_context):
    res = search_inventory(
        trim="Premium Plus",
        require_adaptive_damping=True,
        limit=5,
        tool_context=dummy_tool_context,
    )
    assert isinstance(res, SearchInventoryResponse)
    assert res.status == "ok"
    assert 1 <= res.total_matches <= 5
    first_vin = res.vehicles[0].vin
    assert dummy_tool_context.state["active_vin"] == first_vin
    assert first_vin in dummy_tool_context.state["last_search_vins"]

    details = get_vehicle_details(first_vin, tool_context=dummy_tool_context)
    assert isinstance(details, VehicleDetailsResponse)
    assert details.status == "ok"
    assert details.vehicle is not None
    assert details.vehicle.vin == first_vin
    assert len(details.vehicle.price_history) >= 1

    missing = get_vehicle_details("WAUSYN00000000000")
    assert missing.status == "error"
    assert missing.error_code == "VEHICLE_NOT_FOUND"


def test_price_drops_and_valuation_tools(dummy_tool_context):
    drops = get_recent_price_drops(days=30, limit=5)
    assert isinstance(drops, PriceDropsResponse)
    assert drops.status == "ok"
    assert drops.total_drops >= 1

    search = search_inventory(limit=1, tool_context=dummy_tool_context)
    vin = search.vehicles[0].vin

    score_res = score_vehicle_deal(vin, tool_context=dummy_tool_context)
    assert isinstance(score_res, DealScoreResponse)
    assert score_res.status == "ok"
    assert score_res.deal_score is not None
    assert 0 <= score_res.deal_score.total_score <= 100

    otd_res = calculate_otd_matrix(vin, tool_context=dummy_tool_context)
    assert isinstance(otd_res, OtdMatrixResponse)
    assert otd_res.status == "ok"
    assert otd_res.otd_matrix is not None
    assert len(otd_res.otd_matrix.tiers) == 3

    market_res = analyze_market_intelligence(vin)
    assert isinstance(market_res, MarketIntelResponse)
    assert market_res.status == "ok"
    assert market_res.market_intel is not None
    assert market_res.market_intel.target_vin == vin


def test_preferences_quote_logging_and_escalation(dummy_tool_context):
    pref_res = save_buyer_preferences(
        max_otd_budget=72000.0,
        sales_tax_rate_pct=9.25,
        tool_context=dummy_tool_context,
    )
    assert isinstance(pref_res, BuyerPreferencesResponse)
    assert pref_res.status == "ok"
    assert dummy_tool_context.state["memory_dirty"] is True
    assert get_buyer_preferences(dummy_tool_context).preferences.max_otd_budget == 72000.0

    bad_pref = save_buyer_preferences(sales_tax_rate_pct=55.0)
    assert bad_pref.status == "error"
    assert bad_pref.error_code == "INVALID_PREFERENCES"

    vin = search_inventory(limit=1).vehicles[0].vin
    quote_res = log_dealer_quote(
        vin=vin,
        quoted_selling_price=68000.0,
        mandatory_addons=995.0,
        notes="Initial worksheet",
        tool_context=dummy_tool_context,
    )
    assert isinstance(quote_res, LogQuoteResponse)
    assert quote_res.status == "ok"
    assert quote_res.quote_comparison is not None
    assert quote_res.quote_comparison.verdict in {"ACCEPT", "COUNTER_HARD", "WALK_AWAY"}

    hist = get_negotiation_history(vin)
    assert isinstance(hist, NegotiationHistoryResponse)
    assert hist.status == "ok"
    assert hist.history is not None
    assert len(hist.history.quotes) >= 1

    approval = approve_negotiation_strategy(
        "Math and comps verified", tool_context=dummy_tool_context
    )
    assert isinstance(approval, StrategyApprovalResponse)
    assert approval.status == "approved"
    assert dummy_tool_context.actions.escalate is True
    assert dummy_tool_context.state["strategy_approved"] is True

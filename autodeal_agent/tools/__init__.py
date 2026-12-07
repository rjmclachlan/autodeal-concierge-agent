"""Typed ADK tool suite for inventory search, valuation, and negotiation."""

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
    send_counter_offer_email,
)
from autodeal_agent.tools.valuation_tools import (
    analyze_market_intelligence,
    calculate_otd_matrix,
    score_vehicle_deal,
)

__all__ = [
    "analyze_market_intelligence",
    "approve_negotiation_strategy",
    "calculate_otd_matrix",
    "get_buyer_preferences",
    "get_negotiation_history",
    "get_recent_price_drops",
    "get_vehicle_details",
    "log_dealer_quote",
    "save_buyer_preferences",
    "score_vehicle_deal",
    "search_inventory",
    "send_counter_offer_email",
]

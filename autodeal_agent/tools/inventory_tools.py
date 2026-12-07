"""Inventory discovery and price-drop tracking tools for ADK agents."""

from __future__ import annotations

from google.adk.tools import ToolContext

from autodeal_agent.db import repository
from autodeal_agent.schemas import (
    PriceDropEvent,
    PriceDropsResponse,
    PricePoint,
    SearchInventoryResponse,
    VehicleDetail,
    VehicleDetailsResponse,
    VehicleSummary,
)


def search_inventory(
    model: str | None = None,
    trim: str | None = None,
    max_price: float | None = None,
    min_days_on_lot: int | None = None,
    require_adaptive_damping: bool | None = None,
    require_sport_seats: bool | None = None,
    exterior_color: str | None = None,
    limit: int = 8,
    tool_context: ToolContext | None = None,
) -> SearchInventoryResponse:
    """Search active synthetic Bay Area vehicle inventory matching buyer filters.

    Args:
        model: Optional model substring filter (e.g., 'S5 Sportback', 'S5 Sedan').
        trim: Optional trim filter (e.g., 'Premium Plus', 'Prestige', 'Premium').
        max_price: Optional maximum listed price in USD (e.g., 70000).
        min_days_on_lot: Optional minimum days on lot to target aged inventory.
        require_adaptive_damping: If True, require Sport Adaptive Damping suspension.
        require_sport_seats: If True, require Sport Seats Plus with massage/ventilation.
        exterior_color: Optional exterior color substring (e.g., 'Daytona Gray', 'Blue').
        limit: Maximum number of results to return (1-25, default 8).
        tool_context: ADK tool context for storing shortlisted VINs in session state.

    Returns:
        Typed SearchInventoryResponse with status, total_matches, and compact vehicle summaries.
    """
    clamped_limit = max(1, min(int(limit), 25))
    rows = repository.search_vehicles(
        model=model,
        trim=trim,
        max_price=max_price,
        min_days_on_lot=min_days_on_lot,
        require_adaptive_damping=require_adaptive_damping,
        require_sport_seats=require_sport_seats,
        exterior_color=exterior_color,
        limit=clamped_limit,
    )

    vehicles = [
        VehicleSummary(
            vin=r["vin"],
            year=r["year"],
            model=r["model"],
            trim=r["trim"],
            exterior_color=r["exterior_color"],
            dealer_name=r["dealer_name"],
            dealer_city=r["dealer_city"],
            dealer_region=r["dealer_region"],
            msrp=r["msrp"],
            current_price=r["current_price"],
            dealer_website_price=r["dealer_website_price"],
            dealer_adds=r["dealer_adds"],
            days_on_lot=r["estimated_days_on_lot"],
            has_sport_package=bool(r["has_sport_package"]),
            has_massage_seats=bool(r["has_massage_seats"]),
            wheel_size=r["wheel_size"],
            availability_status=r["availability_status"],
        )
        for r in rows
    ]

    if tool_context is not None:
        tool_context.state["last_search_vins"] = [v.vin for v in vehicles]
        if vehicles and not tool_context.state.get("active_vin"):
            tool_context.state["active_vin"] = vehicles[0].vin

    return SearchInventoryResponse(
        status="ok",
        total_matches=len(vehicles),
        vehicles=vehicles,
    )


def get_vehicle_details(
    vin: str,
    tool_context: ToolContext | None = None,
) -> VehicleDetailsResponse:
    """Retrieve complete vehicle specifications, dealer add-ons, and price history by VIN.

    Args:
        vin: The 17-character synthetic vehicle identification number.
        tool_context: ADK tool context for tracking the active VIN in session state.

    Returns:
        Typed VehicleDetailsResponse containing full specs, add-ons, and price history.
    """
    row = repository.get_vehicle_by_vin(vin)
    if row is None:
        return VehicleDetailsResponse(
            status="error",
            error_code="VEHICLE_NOT_FOUND",
            message=(
                f"No synthetic vehicle found matching VIN '{vin}'. "
                "Call search_inventory to list valid VINs."
            ),
        )

    history = [PricePoint(**pt) for pt in repository.get_price_history(vin)]
    if tool_context is not None:
        tool_context.state["active_vin"] = row["vin"]

    detail = VehicleDetail(
        vin=row["vin"],
        year=row["year"],
        model=row["model"],
        trim=row["trim"],
        body_style=row["body_style"],
        exterior_color=row["exterior_color"],
        interior_color=row["interior_color"],
        dealer_name=row["dealer_name"],
        dealer_city=row["dealer_city"],
        dealer_region=row["dealer_region"],
        stock_number=row["stock_number"],
        mileage=row["mileage"],
        msrp=row["msrp"],
        current_price=row["current_price"],
        dealer_website_price=row["dealer_website_price"],
        price_discrepancy=row["price_discrepancy"],
        dealer_adds=row["dealer_adds"],
        dealer_adds_description=row["dealer_adds_description"],
        days_on_lot=row["estimated_days_on_lot"],
        availability_status=row["availability_status"],
        has_sport_package=bool(row["has_sport_package"]),
        has_massage_seats=bool(row["has_massage_seats"]),
        wheel_size=row["wheel_size"],
        price_history=history,
    )
    return VehicleDetailsResponse(status="ok", vehicle=detail)


def get_recent_price_drops(
    days: int = 30,
    limit: int = 10,
) -> PriceDropsResponse:
    """List recent vehicle price markdowns across syndicated and direct dealer channels.

    Args:
        days: Lookback window in days (default 30).
        limit: Maximum number of markdown events to return (1-25, default 10).

    Returns:
        Typed PriceDropsResponse containing chronological price drop events and savings.
    """
    clamped_limit = max(1, min(int(limit), 25))
    raw_drops = repository.get_recent_drops(days=max(1, int(days)), limit=clamped_limit)
    drops = [PriceDropEvent(**item) for item in raw_drops]
    return PriceDropsResponse(
        status="ok",
        total_drops=len(drops),
        price_drops=drops,
    )

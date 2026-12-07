"""Unit tests for dealer archetype classification, velocity, and cross-shop comps."""

from __future__ import annotations

from autodeal_agent.db import repository
from autodeal_agent.domain.market import (
    build_market_intelligence,
    classify_dealer_archetypes,
    compute_market_velocity,
)


def test_all_three_dealer_archetypes_present_in_synthetic_seed():
    active = repository.get_active_vehicles()
    archetypes = classify_dealer_archetypes(active)
    labels = {a.archetype for a in archetypes}
    assert "Aggressive Volume Cutter" in labels
    assert "Floorplan Urgency Cutter" in labels
    assert "Sticky MSRP Holdout" in labels


def test_market_velocity_and_cross_shop_comps():
    active = repository.get_active_vehicles()
    velocity = compute_market_velocity(active)
    assert velocity.total_active == len(active)
    assert velocity.on_site > 0
    assert velocity.daily_carrying_cost_per_car == 18.5
    assert velocity.total_monthly_interest_burden > 0

    target = active[0]
    intel = build_market_intelligence(target, active)
    assert intel.target_vin == target["vin"]
    assert len(intel.top_comps) <= 3
    assert all(c["vin"] != target["vin"] for c in intel.top_comps)
    assert len(intel.leverage_bullets) >= 1

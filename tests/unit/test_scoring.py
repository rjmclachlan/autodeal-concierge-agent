"""Unit tests for deterministic spec matching and deal scoring."""

from __future__ import annotations

from autodeal_agent.domain.scoring import compute_deal_score, compute_spec_match_score


def test_spec_match_score_perfect_match():
    vehicle = {
        "trim": "Premium Plus",
        "has_sport_package": 1,
        "has_massage_seats": 1,
        "wheel_size": 20,
        "exterior_color": "Daytona Gray Pearl",
    }
    assert compute_spec_match_score(vehicle) == 100.0


def test_deal_score_bounds_and_tiers():
    exceptional_car = {
        "vin": "WAUSYNT0000009001",
        "dealer_name": "Bayfront Luxury Motors",
        "msrp": 74000.0,
        "current_price": 66500.0,
        "dealer_website_price": 63000.0,
        "price_discrepancy": -3500.0,
        "estimated_days_on_lot": 92,
        "has_sport_package": 1,
        "has_massage_seats": 1,
        "wheel_size": 20,
        "exterior_color": "Daytona Gray Pearl",
        "trim": "Premium Plus",
        "dealer_adds": 0.0,
    }
    res = compute_deal_score(exceptional_car)
    assert 80.0 <= res.total_score <= 100.0
    assert res.rating_tier == "Exceptional"

    holdout_car = {
        "vin": "WAUSYNT0000009002",
        "dealer_name": "Monterey Bay Motors",
        "msrp": 74000.0,
        "current_price": 74000.0,
        "dealer_website_price": 74000.0,
        "price_discrepancy": 0.0,
        "estimated_days_on_lot": 3,
        "has_sport_package": 0,
        "has_massage_seats": 0,
        "wheel_size": 19,
        "exterior_color": "District Green Metallic",
        "trim": "Premium",
        "dealer_adds": 1895.0,
    }
    res_low = compute_deal_score(holdout_car)
    assert 0.0 <= res_low.total_score < 45.0
    assert res_low.rating_tier == "Holdout"
    assert res_low.breakdown["addon_penalty"] < 0

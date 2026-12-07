"""Unit tests for OTD calculations, captive credit deduplication, and add-on stripping."""

from __future__ import annotations

from autodeal_agent.domain.otd import compute_otd_matrix


def test_otd_matrix_deduplicates_channel_credit_and_strips_addons():
    vehicle = {
        "vin": "WAUSYNT0000009010",
        "dealer_name": "Peninsula Prestige Auto",
        "msrp": 73000.0,
        "current_price": 69000.0,
        "dealer_website_price": 66500.0,  # -$2,500 captive credit embedded
        "price_discrepancy": -2500.0,
        "dealer_adds": 1495.0,
        "dealer_adds_description": "Paint Protection + GPS",
    }
    matrix = compute_otd_matrix(
        vehicle,
        sales_tax_rate_pct=9.75,
        finance_apr_pct=3.99,
        captive_credit_usd=2500.0,
    )
    assert matrix.captive_credit_embedded_in_listing is True
    assert matrix.pre_credit_asking_price == 69000.0
    assert matrix.post_credit_asking_price == 66500.0
    assert matrix.dealer_adds_stripped == 1495.0
    assert len(matrix.tiers) == 3
    # Tier 1 < Tier 2 < Tier 3 < Baseline Dealer OTD
    assert matrix.tiers[0].total_otd < matrix.tiers[1].total_otd < matrix.tiers[2].total_otd
    assert matrix.tiers[2].total_otd < matrix.baseline_dealer_otd
    # Post-tax rebate reduces OTD by full captive credit
    assert round(matrix.tiers[1].total_otd - matrix.tiers[1].otd_with_captive_credit, 2) == 2500.0
    assert matrix.tiers[1].net_captive_rebate_profit > 1000.0


def test_otd_matrix_non_embedded_credit():
    vehicle = {
        "vin": "WAUSYNT0000009011",
        "dealer_name": "Pacific Coast Motors",
        "msrp": 72000.0,
        "current_price": 71500.0,
        "dealer_website_price": 71500.0,
        "price_discrepancy": 0.0,
        "dealer_adds": 0.0,
    }
    matrix = compute_otd_matrix(vehicle)
    assert matrix.captive_credit_embedded_in_listing is False
    assert matrix.pre_credit_asking_price == 71500.0
    assert matrix.post_credit_asking_price == 69000.0

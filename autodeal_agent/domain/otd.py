"""Deterministic Out-The-Door (OTD) pricing and negotiation tier engine."""

from __future__ import annotations

from typing import Any

from autodeal_agent.schemas import OtdMatrixResult, OtdTier

DOC_FEE_CAP = 85.0
ELECTRONIC_FILING_FEE = 33.0
DMV_BASE_FEE = 355.0
DMV_VLF_RATE = 0.0065


def compute_otd_breakdown(
    *,
    selling_price: float,
    sales_tax_rate_pct: float,
    dealer_adds: float = 0.0,
    doc_fee: float = DOC_FEE_CAP,
) -> dict[str, float]:
    """Compute California-style statutory taxes, DMV fees, and total OTD."""
    tax_rate = sales_tax_rate_pct / 100.0
    taxable_base = selling_price + dealer_adds + doc_fee
    sales_tax = round(taxable_base * tax_rate, 2)
    dmv_fees = round(selling_price * DMV_VLF_RATE + DMV_BASE_FEE, 2)
    total_otd = round(
        selling_price + dealer_adds + sales_tax + doc_fee + ELECTRONIC_FILING_FEE + dmv_fees,
        2,
    )
    return {
        "sales_tax": sales_tax,
        "doc_fee": round(doc_fee, 2),
        "electronic_filing": ELECTRONIC_FILING_FEE,
        "dmv_fees": dmv_fees,
        "total_otd": total_otd,
    }


def compute_otd_matrix(
    vehicle: dict[str, Any],
    *,
    sales_tax_rate_pct: float = 9.75,
    finance_apr_pct: float = 3.99,
    captive_credit_usd: float = 2500.0,
) -> OtdMatrixResult:
    """
    Compute baseline dealer OTD (including mandatory add-ons) and 3 clean negotiation tiers
    with mandatory add-ons stripped and captive credit deduplicated.
    """
    msrp = float(vehicle.get("msrp") or 0.0)
    c_price = float(vehicle.get("current_price") or msrp or 0.0)
    d_price = float(vehicle.get("dealer_website_price") or c_price or 0.0)
    disc_diff = float(vehicle.get("price_discrepancy") or (d_price - c_price))

    min_listed = (
        min(c_price, d_price) if (c_price > 0 and d_price > 0) else (d_price or c_price or msrp)
    )
    max_listed = max(c_price, d_price) if (c_price > 0 and d_price > 0) else min_listed

    channel_diff_has_credit = (-3000.0 <= disc_diff <= -2000.0) or (
        c_price > 0 and d_price > 0 and 2000.0 <= abs(c_price - d_price) <= 3000.0
    )
    both_channels_have_credit = (
        msrp > 0
        and min_listed > 0
        and (msrp - min_listed) >= 5200.0
        and not channel_diff_has_credit
    )
    captive_embedded = channel_diff_has_credit or both_channels_have_credit

    if channel_diff_has_credit:
        pre_credit = max_listed
        post_credit = min_listed
    elif both_channels_have_credit:
        post_credit = min_listed
        pre_credit = min(msrp, min_listed + captive_credit_usd)
    else:
        pre_credit = min_listed
        post_credit = max(0.0, pre_credit - captive_credit_usd)

    benchmark_price = pre_credit if pre_credit > 0 else (msrp or 70000.0)
    dealer_adds = float(vehicle.get("dealer_adds") or 0.0)
    dealer_adds_desc = vehicle.get("dealer_adds_description")

    baseline = compute_otd_breakdown(
        selling_price=benchmark_price,
        sales_tax_rate_pct=sales_tax_rate_pct,
        dealer_adds=dealer_adds,
    )
    baseline_otd = baseline["total_otd"]
    baseline_otd_with_credit = round(baseline_otd - captive_credit_usd, 2)

    monthly_rate = (finance_apr_pct / 100.0) / 12.0

    def _build_tier(cut_pct: float, label: str, strategy: str) -> OtdTier:
        # Target selling price strips dealer add-ons and applies percentage cut off pre-credit ask
        sp = round(benchmark_price * (1.0 - cut_pct), -1)
        fees = compute_otd_breakdown(
            selling_price=sp,
            sales_tax_rate_pct=sales_tax_rate_pct,
            dealer_adds=0.0,
        )
        total_otd = fees["total_otd"]
        # Post-tax manufacturer rebate rules: credit applies after tax against OTD balance
        otd_with_credit = round(total_otd - captive_credit_usd, 2)
        msrp_disc = round(msrp - sp, 2) if msrp > 0 else 0.0
        pct_disc = round((msrp_disc / msrp) * 100.0, 1) if msrp > 0 else 0.0
        savings_otd = round(baseline_otd - total_otd, 2)

        # 6-month payoff arbitrage model (~92% avg balance over first 6 months => ~5.75x monthly interest)
        six_month_interest = round(otd_with_credit * monthly_rate * 5.75, 2)
        net_profit = round(captive_credit_usd - six_month_interest, 2)

        return OtdTier(
            tier_label=label,
            strategy=strategy,
            selling_price=sp,
            sales_tax=fees["sales_tax"],
            doc_fee=fees["doc_fee"],
            electronic_filing=fees["electronic_filing"],
            dmv_fees=fees["dmv_fees"],
            total_otd=total_otd,
            otd_with_captive_credit=otd_with_credit,
            msrp_discount=msrp_disc,
            pct_discount=pct_disc,
            savings_off_dealer_otd=savings_otd,
            six_month_interest_cost=six_month_interest,
            net_captive_rebate_profit=net_profit,
        )

    tiers = [
        _build_tier(
            0.055,
            "Tier 1: Aggressive Opening Offer",
            "Anchor low (-5.5% off dealer ask, $0 add-ons) to test floorplan urgency.",
        ),
        _build_tier(
            0.035,
            "Tier 2: Realistic Target Deal",
            "Expected closing zone (-3.5% off dealer ask, $0 add-ons) backed by regional comps.",
        ),
        _build_tier(
            0.015,
            "Tier 3: Walk-Away Ceiling",
            "Hard OTD ceiling (-1.5% off dealer ask, $0 add-ons); walk if exceeded.",
        ),
    ]

    return OtdMatrixResult(
        vin=str(vehicle["vin"]),
        dealer_name=str(vehicle.get("dealer_name") or ""),
        msrp=round(msrp, 2),
        pre_credit_asking_price=round(benchmark_price, 2),
        post_credit_asking_price=round(post_credit, 2),
        captive_credit_embedded_in_listing=captive_embedded,
        dealer_adds_stripped=round(dealer_adds, 2),
        dealer_adds_description=dealer_adds_desc,
        baseline_dealer_otd=baseline_otd,
        baseline_dealer_otd_with_credit=baseline_otd_with_credit,
        sales_tax_rate_pct=sales_tax_rate_pct,
        finance_apr_pct=finance_apr_pct,
        captive_credit_usd=captive_credit_usd,
        tiers=tiers,
    )

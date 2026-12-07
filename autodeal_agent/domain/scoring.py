"""Deterministic 0-100 spec-match and deal-rating scoring algorithms."""

from __future__ import annotations

from typing import Any

from autodeal_agent.config import DEALER_DISTANCE_MAP, DEFAULT_BUYER_PROFILE
from autodeal_agent.schemas import DealScoreResult


def compute_spec_match_score(
    vehicle: dict[str, Any],
    preferences: dict[str, Any] | None = None,
) -> float:
    """Compute a 0-100 spec match score against buyer configuration preferences."""
    prefs = {**DEFAULT_BUYER_PROFILE, **(preferences or {})}
    score = 0.0

    preferred_trim = str(prefs.get("preferred_trim") or "Premium Plus").strip().lower()
    trim = str(vehicle.get("trim") or "").strip().lower()
    if trim == preferred_trim:
        score += 25.0
    elif "prestige" in trim:
        score += 12.0
    elif "premium" in trim:
        score += 8.0

    has_sport = bool(vehicle.get("has_sport_package"))
    if prefs.get("require_adaptive_damping", True):
        score += 25.0 if has_sport else 0.0
    else:
        score += 25.0 if has_sport else 15.0

    has_seats = bool(vehicle.get("has_massage_seats"))
    if prefs.get("require_sport_seats", True):
        score += 25.0 if has_seats else 0.0
    else:
        score += 25.0 if has_seats else 15.0

    wheel_size = int(vehicle.get("wheel_size") or 19)
    preferred_wheel = int(prefs.get("preferred_wheel_size") or 20)
    score += 15.0 if wheel_size == preferred_wheel else 5.0

    ext_color = str(vehicle.get("exterior_color") or "").strip().lower()
    preferred_colors = [str(c).strip().lower() for c in prefs.get("preferred_colors", [])]
    if any(ext_color == c or ext_color in c for c in preferred_colors):
        score += 10.0

    return round(min(100.0, score), 1)


def compute_deal_score(
    vehicle: dict[str, Any],
    preferences: dict[str, Any] | None = None,
    dealer_distance_miles: int | None = None,
) -> DealScoreResult:
    """
    Compute a composite 0-100 Deal Rating Score:
      - True dealer discount off MSRP (up to 40 pts)
      - Direct dealer website extra discount beyond captive credit (up to 10 pts)
      - Days on lot aging pressure (up to 20 pts)
      - Driving distance from buyer region center (up to 15 pts)
      - Spec match score contribution (up to 15 pts)
    """
    prefs = {**DEFAULT_BUYER_PROFILE, **(preferences or {})}
    msrp = float(vehicle.get("msrp") or 0.0)
    c_price = float(vehicle.get("current_price") or msrp or 0.0)
    d_price = float(vehicle.get("dealer_website_price") or c_price or 0.0)
    disc_diff = float(vehicle.get("price_discrepancy") or (d_price - c_price))
    days = int(vehicle.get("estimated_days_on_lot") or vehicle.get("days_on_lot") or 0)
    dealer_name = str(vehicle.get("dealer_name") or "")

    # Identify true pre-captive-credit asking price to avoid double-counting OEM rebate
    website_has_captive = -3000.0 <= disc_diff <= -2000.0
    if website_has_captive:
        true_asking = max(c_price, d_price)
    elif d_price > 0:
        true_asking = min(c_price, d_price)
    else:
        true_asking = c_price

    # 1. True Dealer Discount off MSRP (up to 40 pts; 10% off = 40 pts)
    discount_pct = 0.0
    discount_pts = 0.0
    if msrp > 0 and true_asking > 0:
        discount_pct = max(0.0, ((msrp - true_asking) / msrp) * 100.0)
        discount_pts = min(40.0, discount_pct * 4.0)

    # 2. Direct Dealer Website Extra Cut (up to 10 pts)
    extra_web_pts = 0.0
    if disc_diff < -3000.0:
        extra_cut = abs(disc_diff) - 2500.0
        extra_web_pts = min(10.0, (extra_cut / 1000.0) * 3.0)
    elif -2000.0 < disc_diff <= -250.0:
        extra_web_pts = min(10.0, (abs(disc_diff) / 1000.0) * 2.5)

    # Penalize mandatory dealer add-ons against discount points
    dealer_adds = float(vehicle.get("dealer_adds") or 0.0)
    addon_penalty = min(8.0, dealer_adds / 250.0) if dealer_adds > 0 else 0.0

    # 3. Days on Lot Aging Pressure (up to 20 pts)
    if days >= 90:
        aging_pts = 20.0
    elif days >= 60:
        aging_pts = 15.0 + ((days - 60) / 30.0) * 5.0
    elif days >= 30:
        aging_pts = 8.0 + ((days - 30) / 30.0) * 7.0
    elif days >= 15:
        aging_pts = 4.0
    else:
        aging_pts = 1.0

    # 4. Driving Distance Score (up to 15 pts)
    dist = (
        dealer_distance_miles
        if dealer_distance_miles is not None
        else DEALER_DISTANCE_MAP.get(dealer_name)
    )
    if dist is None:
        distance_pts = 5.0
    elif dist <= 20:
        distance_pts = 15.0
    elif dist <= 45:
        distance_pts = 10.0
    elif dist <= 75:
        distance_pts = 6.0
    else:
        distance_pts = 3.0

    # 5. Spec Match Score contribution (up to 15 pts)
    spec_score = compute_spec_match_score(vehicle, prefs)
    spec_pts = (spec_score / 100.0) * 15.0

    raw_total = discount_pts + extra_web_pts + aging_pts + distance_pts + spec_pts - addon_penalty
    total_score = round(max(0.0, min(100.0, raw_total)), 1)

    if total_score >= 80.0:
        tier = "Exceptional"
    elif total_score >= 65.0:
        tier = "Strong"
    elif total_score >= 45.0:
        tier = "Fair"
    else:
        tier = "Holdout"

    return DealScoreResult(
        vin=str(vehicle["vin"]),
        dealer_name=dealer_name,
        total_score=total_score,
        rating_tier=tier,
        true_asking_price=round(true_asking, 2),
        msrp=round(msrp, 2),
        discount_pct_off_msrp=round(discount_pct, 2),
        spec_match_score=spec_score,
        days_on_lot=days,
        distance_miles=dist,
        breakdown={
            "discount_pts": round(discount_pts, 1),
            "extra_web_pts": round(extra_web_pts, 1),
            "aging_pts": round(aging_pts, 1),
            "distance_pts": round(distance_pts, 1),
            "spec_pts": round(spec_pts, 1),
            "addon_penalty": round(-addon_penalty, 1),
        },
    )

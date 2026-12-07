"""Deterministic dealer archetype, market velocity, and cross-shop comp engine."""

from __future__ import annotations

from typing import Any

from autodeal_agent.config import SYNTHETIC_DEALERSHIPS
from autodeal_agent.schemas import DealerArchetype, MarketIntelResult, MarketVelocity

DAILY_CARRYING_COST_USD = 18.50


def classify_dealer_archetypes(
    active_vehicles: list[dict[str, Any]],
    dealerships: list[dict[str, Any]] | None = None,
) -> list[DealerArchetype]:
    """Classify each active dealership into Aggressive, Urgency Cutter, or Sticky Holdout."""
    dealer_catalog = dealerships or SYNTHETIC_DEALERSHIPS
    by_dealer: dict[str, list[dict[str, Any]]] = {}
    for veh in active_vehicles:
        by_dealer.setdefault(str(veh.get("dealer_name") or ""), []).append(veh)

    results: list[DealerArchetype] = []
    for dealer in dealer_catalog:
        name = dealer["name"]
        vehs = by_dealer.get(name, [])
        if not vehs:
            continue

        discounts: list[float] = []
        pct_discounts: list[float] = []
        aged_discounts: list[float] = []
        max_disc = 0.0

        for v in vehs:
            msrp = float(v.get("msrp") or 0.0)
            c_p = float(v.get("current_price") or msrp)
            d_p = float(v.get("dealer_website_price") or c_p)
            best_p = min(c_p, d_p) if (c_p > 0 and d_p > 0) else (d_p or c_p or msrp)
            disc = max(0.0, msrp - best_p) if msrp > 0 else 0.0
            discounts.append(disc)
            max_disc = max(max_disc, disc)
            if msrp > 0:
                pct_discounts.append((disc / msrp) * 100.0)
            if int(v.get("estimated_days_on_lot") or 0) >= 45:
                aged_discounts.append(disc)

        avg_disc = sum(discounts) / len(discounts)
        avg_pct = sum(pct_discounts) / len(pct_discounts) if pct_discounts else 0.0
        avg_aged = sum(aged_discounts) / len(aged_discounts) if aged_discounts else 0.0

        if avg_pct >= 6.5 or max_disc >= 7500.0:
            archetype = "Aggressive Volume Cutter"
            tactical_play = (
                "Prime target for direct email OTD offers; frequently negotiates below "
                "invoice without add-on resistance."
            )
        elif avg_pct >= 3.5 or max_disc >= 4000.0 or avg_aged >= 4500.0:
            archetype = "Floorplan Urgency Cutter"
            tactical_play = (
                "Target aged units (>45 days on lot); resists on fresh arrivals but discounts "
                "sharply under monthly floorplan interest pressure."
            )
        else:
            archetype = "Sticky MSRP Holdout"
            tactical_play = (
                "Rarely discounts online; requires written cross-shop OTD comps from "
                "aggressive volume dealers to move off MSRP."
            )

        results.append(
            DealerArchetype(
                dealer_name=name,
                city=str(dealer["city"]),
                region=str(dealer["region"]),
                active_count=len(vehs),
                avg_discount_usd=round(avg_disc, 0),
                avg_discount_pct=round(avg_pct, 1),
                max_discount_usd=round(max_disc, 0),
                archetype=archetype,
                tactical_play=tactical_play,
            )
        )

    results.sort(key=lambda item: item.avg_discount_pct, reverse=True)
    return results


def compute_market_velocity(active_vehicles: list[dict[str, Any]]) -> MarketVelocity:
    """Compute regional lot-aging velocity and floorplan carrying-cost economics."""
    total_active = len(active_vehicles)
    on_site = [v for v in active_vehicles if v.get("availability_status", "ON_SITE") == "ON_SITE"]
    in_transit = total_active - len(on_site)
    avg_age = (
        sum(int(v.get("estimated_days_on_lot") or 0) for v in on_site) / len(on_site)
        if on_site
        else 0.0
    )
    over_60d = sum(1 for v in on_site if int(v.get("estimated_days_on_lot") or 0) >= 60)
    monthly_carry = round(DAILY_CARRYING_COST_USD * 30.0, 2)
    total_burden = round(len(on_site) * monthly_carry, 2)

    return MarketVelocity(
        total_active=total_active,
        on_site=len(on_site),
        in_transit=in_transit,
        avg_lot_age_days=round(avg_age, 1),
        over_60d_count=over_60d,
        over_60d_pct=round((over_60d / len(on_site) * 100.0), 1) if on_site else 0.0,
        daily_carrying_cost_per_car=DAILY_CARRYING_COST_USD,
        monthly_carrying_cost_per_car=monthly_carry,
        total_monthly_interest_burden=total_burden,
    )


def build_market_intelligence(
    target_vehicle: dict[str, Any],
    active_vehicles: list[dict[str, Any]],
) -> MarketIntelResult:
    """Assemble target dealer archetype, market velocity, and top 3 cross-shop comps."""
    target_vin = str(target_vehicle["vin"])
    target_dealer = str(target_vehicle["dealer_name"])
    target_trim = str(target_vehicle.get("trim") or "")
    target_price = float(
        target_vehicle.get("dealer_website_price")
        or target_vehicle.get("current_price")
        or target_vehicle.get("msrp")
        or 0.0
    )

    archetypes = classify_dealer_archetypes(active_vehicles)
    archetype_map = {a.dealer_name: a for a in archetypes}
    target_archetype = archetype_map.get(
        target_dealer,
        DealerArchetype(
            dealer_name=target_dealer,
            city=str(target_vehicle.get("dealer_city") or "Unknown"),
            region=str(target_vehicle.get("dealer_region") or "Bay Area"),
            active_count=1,
            avg_discount_usd=0.0,
            avg_discount_pct=0.0,
            max_discount_usd=0.0,
            archetype="Floorplan Urgency Cutter",
            tactical_play="Use regional comparable quotes to anchor an OTD counter-offer.",
        ),
    )

    velocity = compute_market_velocity(active_vehicles)

    # Select top 3 same-trim comps (preferring lower effective price or deeper discount)
    comp_candidates: list[tuple[float, dict[str, Any]]] = []
    for v in active_vehicles:
        if str(v["vin"]) == target_vin:
            continue
        if target_trim and str(v.get("trim") or "").lower() != target_trim.lower():
            continue
        eff_price = float(
            v.get("dealer_website_price") or v.get("current_price") or v.get("msrp") or 0.0
        )
        msrp = float(v.get("msrp") or eff_price)
        disc_usd = round(max(0.0, msrp - eff_price), 2)
        disc_pct = round((disc_usd / msrp) * 100.0, 1) if msrp > 0 else 0.0
        price_advantage = target_price - eff_price
        comp_entry = {
            "vin": v["vin"],
            "dealer_name": v["dealer_name"],
            "dealer_city": v["dealer_city"],
            "year": v["year"],
            "model": v["model"],
            "trim": v["trim"],
            "exterior_color": v["exterior_color"],
            "msrp": msrp,
            "effective_price": eff_price,
            "discount_usd": disc_usd,
            "discount_pct": disc_pct,
            "days_on_lot": int(v.get("estimated_days_on_lot") or 0),
            "dealer_adds": float(v.get("dealer_adds") or 0.0),
        }
        # Rank cheaper comps and deeper discounts first
        score_key = price_advantage + (disc_usd * 0.25)
        comp_candidates.append((score_key, comp_entry))

    comp_candidates.sort(key=lambda item: item[0], reverse=True)
    top_comps = [item[1] for item in comp_candidates[:3]]

    target_days = int(target_vehicle.get("estimated_days_on_lot") or 0)
    leverage_bullets: list[str] = []
    if target_days >= 45:
        carry = round(target_days * DAILY_CARRYING_COST_USD, 0)
        leverage_bullets.append(
            f"Target unit has aged {target_days} days on lot (~${carry:,.0f} accrued floorplan carrying cost)."
        )
    if float(target_vehicle.get("dealer_adds") or 0.0) > 0:
        leverage_bullets.append(
            f"Demand removal of ${float(target_vehicle['dealer_adds']):,.0f} in mandatory add-ons "
            f"({target_vehicle.get('dealer_adds_description') or 'dealer accessories'})."
        )
    if top_comps and float(top_comps[0]["effective_price"]) < target_price:
        best = top_comps[0]
        diff = round(target_price - float(best["effective_price"]), 0)
        leverage_bullets.append(
            f"{best['dealer_name']} ({best['dealer_city']}) lists comparable VIN {best['vin']} "
            f"at ${float(best['effective_price']):,.0f} (${diff:,.0f} lower, {best['discount_pct']}% off MSRP)."
        )
    elif top_comps:
        leverage_bullets.append(
            f"Target unit is competitively priced vs regional {target_trim} comps; "
            "focus negotiation on $0 add-ons and captive financing arbitrage."
        )

    return MarketIntelResult(
        target_vin=target_vin,
        target_dealer=target_dealer,
        target_archetype=target_archetype,
        market_velocity=velocity,
        top_comps=top_comps,
        leverage_bullets=leverage_bullets,
    )

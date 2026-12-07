"""Deterministic synthetic inventory seeder for AutoDeal Concierge."""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from autodeal_agent.config import SYNTHETIC_DEALERSHIPS
from autodeal_agent.db.connection import get_db_connection, init_db

SYNTHETIC_COLORS: list[tuple[str, str]] = [
    ("Daytona Gray Pearl", "Black Fine Nappa with Rock Gray Stitching"),
    ("Mythos Black Metallic", "Magma Red Fine Nappa Leather"),
    ("Navarra Blue Metallic", "Rotor Gray Fine Nappa Leather"),
    ("Glacier White Metallic", "Black Fine Nappa with Rock Gray Stitching"),
    ("Chronos Gray Metallic", "Black Fine Nappa with Crescendo Red Stitching"),
    ("District Green Metallic", "Arras Red Fine Nappa Leather"),
    ("Tango Red Metallic", "Black Fine Nappa with Rock Gray Stitching"),
]

SYNTHETIC_CONFIGS: list[tuple[str, str, str, float, float]] = [
    ("S5 Sportback", "Premium Plus", "Sportback", 66800.0, 4800.0),
    ("S5 Sportback", "Premium Plus", "Sportback", 66800.0, 5600.0),
    ("S5 Sportback", "Prestige", "Sportback", 72500.0, 4400.0),
    ("S5 Sportback", "Premium", "Sportback", 61500.0, 2100.0),
    ("S5 Sedan", "Premium Plus", "Sedan", 68500.0, 4600.0),
    ("S5 Sedan", "Prestige", "Sedan", 74500.0, 4200.0),
    ("S5 Coupe", "Premium Plus", "Coupe", 65500.0, 3900.0),
    ("S5 Cabriolet", "Prestige", "Cabriolet", 78900.0, 4500.0),
]

DEALER_ADDON_PACKAGES: list[tuple[float, str | None]] = [
    (0.0, None),
    (0.0, None),
    (995.0, "Paint & Fabric Sealant Protection"),
    (1495.0, "GPS LoJack + Nitrogen Tires + Door Edge Guards"),
    (1895.0, "Ceramic Coat + Theft Etch + Wheel Locks"),
]


def _synthetic_vin(index: int, year: int) -> str:
    """Generate a deterministic 17-character synthetic VIN (non-real serial block)."""
    year_code = {2024: "R", 2025: "S", 2026: "T"}.get(year, "T")
    return f"WAUSYN{year_code}00{index:08d}"[:17]


def seed_synthetic_inventory(
    db_path: str | Path | None = None,
    num_vehicles: int = 40,
    reset: bool = True,
) -> dict[str, Any]:
    """Populate SQLite with deterministic synthetic inventory, price drops, and sample logs."""
    path = init_db(db_path)
    rng = random.Random(42)
    now = datetime(2026, 12, 7, 12, 0, 0, tzinfo=UTC)

    with get_db_connection(path) as conn:
        if reset:
            conn.execute("DELETE FROM negotiation_logs")
            conn.execute("DELETE FROM dealer_quotes")
            conn.execute("DELETE FROM price_history")
            conn.execute("DELETE FROM watchlist")
            conn.execute("DELETE FROM vehicles")

        seeded_vins: list[tuple[str, str, float, float]] = []

        for idx in range(1, num_vehicles + 1):
            dealer = SYNTHETIC_DEALERSHIPS[(idx - 1) % len(SYNTHETIC_DEALERSHIPS)]
            hint = dealer["archetype_hint"]

            # Bias early entries toward Premium Plus Sportbacks for rich demo queries
            if idx <= 12:
                model, trim, body_style, base_msrp, options_val = SYNTHETIC_CONFIGS[idx % 2]
            else:
                model, trim, body_style, base_msrp, options_val = rng.choice(SYNTHETIC_CONFIGS)

            ext_color, int_color = SYNTHETIC_COLORS[(idx - 1) % len(SYNTHETIC_COLORS)]
            year = 2026 if idx % 3 != 0 else 2025
            vin = _synthetic_vin(1000 + idx, year)

            msrp = round(base_msrp + options_val + rng.choice([0.0, 595.0, 950.0, 1250.0]), 2)
            mileage = rng.choice([7, 11, 14, 18, 23])

            # Ensure all 3 dealer archetypes emerge naturally from pricing behavior
            if hint == "aggressive":
                days_on_lot = rng.randint(25, 88)
                discount_pct = rng.uniform(0.065, 0.105)
                has_channel_credit = idx % 2 == 0
            elif hint == "urgency":
                days_on_lot = rng.randint(35, 95)
                if days_on_lot >= 45:
                    discount_pct = rng.uniform(0.045, 0.082)
                else:
                    discount_pct = rng.uniform(0.015, 0.032)
                has_channel_credit = idx % 3 == 0
            else:  # holdout
                days_on_lot = rng.randint(6, 52)
                discount_pct = rng.uniform(0.0, 0.022)
                has_channel_credit = False

            first_seen_dt = now - timedelta(days=days_on_lot)
            last_seen_dt = now - timedelta(minutes=rng.randint(10, 180))
            first_seen_iso = first_seen_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            last_seen_iso = last_seen_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

            syndicated_price = round(msrp * (1.0 - discount_pct), -1)
            if has_channel_credit:
                dealer_website_price = round(syndicated_price - 2500.0, 2)
            elif hint == "aggressive" and idx % 3 == 1:
                dealer_website_price = round(syndicated_price - rng.choice([750.0, 1200.0]), 2)
            else:
                dealer_website_price = syndicated_price

            price_discrepancy = round(dealer_website_price - syndicated_price, 2)

            # Build multi-point price history
            price_events: list[tuple[datetime, float, str]] = [
                (first_seen_dt, msrp, "SYNDICATED_LISTING")
            ]
            if syndicated_price < msrp:
                mid_drop = round((msrp + syndicated_price) / 2.0, -1)
                mid_dt = first_seen_dt + timedelta(days=max(2, days_on_lot // 2))
                price_events.append((mid_dt, mid_drop, "SYNDICATED_LISTING"))
                late_dt = now - timedelta(days=rng.randint(1, 6))
                price_events.append((late_dt, syndicated_price, "SYNDICATED_LISTING"))

            if dealer_website_price < syndicated_price:
                web_dt = now - timedelta(days=rng.randint(1, 4))
                price_events.append((web_dt, dealer_website_price, "DEALER_WEBSITE"))

            has_sport_pkg = (
                1 if (trim == "Premium Plus" and idx % 4 != 0) or trim == "Prestige" else 0
            )
            has_massage = 1 if trim in ("Premium Plus", "Prestige") and idx % 5 != 0 else 0
            wheel_size = 20 if (has_sport_pkg or idx % 2 == 0) else 19
            dealer_adds, dealer_adds_desc = (
                (0.0, None) if hint == "aggressive" else rng.choice(DEALER_ADDON_PACKAGES)
            )
            availability = "IN_TRANSIT" if idx in (37, 38) else "ON_SITE"
            status = "SOLD" if idx in (39, 40) else "ACTIVE"

            conn.execute(
                """
                INSERT INTO vehicles (
                    vin, dealer_name, dealer_city, dealer_region, year, make, model, trim,
                    body_style, exterior_color, interior_color, engine, transmission,
                    drivetrain, mileage, condition, stock_number, msrp, current_price,
                    original_price, dealer_website_price, price_discrepancy, listing_url,
                    first_seen, last_seen, estimated_days_on_lot, availability_status,
                    status, has_sport_package, has_massage_seats, wheel_size,
                    dealer_adds, dealer_adds_description, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'Audi', ?, ?, ?, ?, ?, ?, ?, ?, ?, 'NEW', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    vin,
                    dealer["name"],
                    dealer["city"],
                    dealer["region"],
                    year,
                    model,
                    trim,
                    body_style,
                    ext_color,
                    int_color,
                    "3.0L TFSI Turbocharged V6 (362 HP)",
                    "7-Speed S tronic Dual-Clutch",
                    "quattro All-Wheel Drive",
                    mileage,
                    f"STK{year}{idx:04d}",
                    msrp,
                    syndicated_price,
                    msrp,
                    dealer_website_price,
                    price_discrepancy,
                    f"{dealer['base_url']}/inventory/{vin}",
                    first_seen_iso,
                    last_seen_iso,
                    days_on_lot,
                    availability,
                    status,
                    has_sport_pkg,
                    has_massage,
                    wheel_size,
                    dealer_adds,
                    dealer_adds_desc,
                    first_seen_iso,
                    last_seen_iso,
                ),
            )

            for ev_dt, ev_price, ev_src in price_events:
                conn.execute(
                    "INSERT INTO price_history (vin, price, source, recorded_at) VALUES (?, ?, ?, ?)",
                    (vin, ev_price, ev_src, ev_dt.strftime("%Y-%m-%dT%H:%M:%SZ")),
                )

            if status == "ACTIVE":
                seeded_vins.append((vin, dealer["name"], msrp, syndicated_price))

        # Seed 3 sample quotes & negotiation logs on early VINs for instant demo usability
        if len(seeded_vins) >= 3:
            sample_vin, sample_dealer, _, sample_price = seeded_vins[0]
            tax = round((sample_price + 85.0) * 0.0975, 2)
            dmv = round(sample_price * 0.0065 + 355.0, 2)
            otd = round(sample_price + tax + 85.0 + 33.0 + dmv, 2)
            conn.execute(
                """
                INSERT INTO dealer_quotes (
                    vin, dealer_name, quote_date, quoted_selling_price, doc_fee,
                    mandatory_addons_cost, sales_tax, dmv_fees, total_otd, verdict, notes, created_at
                ) VALUES (?, ?, ?, ?, 85.0, 0.0, ?, ?, ?, 'COUNTER_HARD', ?, ?)
                """,
                (
                    sample_vin,
                    sample_dealer,
                    "2026-12-05",
                    sample_price,
                    tax,
                    dmv,
                    otd,
                    "Initial internet desk sheet; no add-ons included.",
                    now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                ),
            )
            conn.execute(
                """
                INSERT INTO negotiation_logs (
                    dealer_name, vin, timestamp, direction, channel, stage, summary, next_action, created_at
                ) VALUES (?, ?, ?, 'INBOUND', 'Email', 'Opening Quote', ?, ?, ?)
                """,
                (
                    sample_dealer,
                    sample_vin,
                    "2026-12-05 16:30:00",
                    f"Internet Manager sent initial quote at ${sample_price:,.0f} selling price (${otd:,.2f} OTD).",
                    "Send Tier 1 aggressive counter-offer referencing regional comps.",
                    now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                ),
            )

    return {
        "db_path": str(path),
        "vehicles_seeded": num_vehicles,
        "active_vehicles": len(seeded_vins),
        "sample_vin": seeded_vins[0][0] if seeded_vins else None,
    }

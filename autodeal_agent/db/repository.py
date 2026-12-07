"""Typed SQLite repository functions for synthetic inventory and negotiation records."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from autodeal_agent.db.connection import ensure_seeded_db, get_db_connection


def search_vehicles(
    *,
    model: str | None = None,
    trim: str | None = None,
    max_price: float | None = None,
    min_days_on_lot: int | None = None,
    require_adaptive_damping: bool | None = None,
    require_sport_seats: bool | None = None,
    exterior_color: str | None = None,
    limit: int = 10,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Query active inventory matching optional buyer filters."""
    path = ensure_seeded_db(db_path)
    clauses = ["status = 'ACTIVE'"]
    params: list[Any] = []

    if model:
        clauses.append("LOWER(model) LIKE ?")
        params.append(f"%{model.strip().lower()}%")
    if trim:
        clauses.append("LOWER(trim) LIKE ?")
        params.append(f"%{trim.strip().lower()}%")
    if max_price is not None:
        clauses.append("COALESCE(dealer_website_price, current_price) <= ?")
        params.append(float(max_price))
    if min_days_on_lot is not None:
        clauses.append("estimated_days_on_lot >= ?")
        params.append(int(min_days_on_lot))
    if require_adaptive_damping is True:
        clauses.append("has_sport_package = 1")
    if require_sport_seats is True:
        clauses.append("has_massage_seats = 1")
    if exterior_color:
        clauses.append("LOWER(exterior_color) LIKE ?")
        params.append(f"%{exterior_color.strip().lower()}%")

    where_sql = " AND ".join(clauses)
    sql = f"""
        SELECT * FROM vehicles
        WHERE {where_sql}
        ORDER BY COALESCE(dealer_website_price, current_price) ASC, estimated_days_on_lot DESC
        LIMIT ?
    """
    params.append(int(limit))

    with get_db_connection(path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def get_vehicle_by_vin(vin: str, db_path: str | Path | None = None) -> dict[str, Any] | None:
    """Return a single vehicle record by VIN, or None if not found."""
    path = ensure_seeded_db(db_path)
    with get_db_connection(path) as conn:
        row = conn.execute(
            "SELECT * FROM vehicles WHERE UPPER(vin) = UPPER(?)",
            (vin.strip(),),
        ).fetchone()
    return dict(row) if row else None


def get_price_history(vin: str, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Return chronological price history rows for a given VIN."""
    path = ensure_seeded_db(db_path)
    with get_db_connection(path) as conn:
        rows = conn.execute(
            """
            SELECT price, source, recorded_at
            FROM price_history
            WHERE UPPER(vin) = UPPER(?)
            ORDER BY recorded_at ASC
            """,
            (vin.strip(),),
        ).fetchall()
    return [dict(r) for r in rows]


def get_active_vehicles(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Return all ACTIVE vehicles in the synthetic inventory."""
    path = ensure_seeded_db(db_path)
    with get_db_connection(path) as conn:
        rows = conn.execute(
            "SELECT * FROM vehicles WHERE status = 'ACTIVE' ORDER BY estimated_days_on_lot DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_recent_drops(
    *,
    days: int = 30,
    limit: int = 15,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Detect chronological price markdowns across listing channels."""
    path = ensure_seeded_db(db_path)
    with get_db_connection(path) as conn:
        rows = conn.execute(
            """
            SELECT ph.vin, ph.price, ph.source, ph.recorded_at,
                   v.dealer_name, v.year, v.model, v.trim, v.exterior_color,
                   v.msrp, v.estimated_days_on_lot AS days_on_lot
            FROM price_history ph
            JOIN vehicles v ON ph.vin = v.vin
            WHERE v.status = 'ACTIVE'
            ORDER BY ph.vin, ph.source, ph.recorded_at ASC
            """
        ).fetchall()

    stream_history: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        item = dict(row)
        stream_history.setdefault((item["vin"], item["source"]), []).append(item)

    drops: list[dict[str, Any]] = []
    for (vin, source), events in stream_history.items():
        prev: dict[str, Any] | None = None
        for ev in events:
            if prev is not None and float(ev["price"]) < float(prev["price"]):
                dollar_drop = round(float(prev["price"]) - float(ev["price"]), 2)
                pct_drop = round((dollar_drop / float(prev["price"])) * 100.0, 1)
                drops.append(
                    {
                        "vin": vin,
                        "dealer_name": ev["dealer_name"],
                        "year": ev["year"],
                        "model": ev["model"],
                        "trim": ev["trim"],
                        "exterior_color": ev["exterior_color"],
                        "msrp": float(ev["msrp"]),
                        "prev_price": float(prev["price"]),
                        "new_price": float(ev["price"]),
                        "dollar_drop": dollar_drop,
                        "pct_drop": pct_drop,
                        "source": source,
                        "days_on_lot": int(ev["days_on_lot"]),
                        "recorded_at": ev["recorded_at"],
                    }
                )
            prev = ev

    drops.sort(key=lambda x: (x["recorded_at"], x["dollar_drop"]), reverse=True)
    _ = days
    return drops[:limit]


def insert_dealer_quote(
    *,
    vin: str,
    dealer_name: str,
    quoted_selling_price: float,
    doc_fee: float,
    mandatory_addons_cost: float,
    sales_tax: float,
    dmv_fees: float,
    total_otd: float,
    verdict: str,
    notes: str | None = None,
    db_path: str | Path | None = None,
) -> int:
    """Persist a dealer quote and log a corresponding inbound negotiation event."""
    path = ensure_seeded_db(db_path)
    now = datetime.now(UTC)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    quote_date = now.strftime("%Y-%m-%d")
    ts_human = now.strftime("%Y-%m-%d %H:%M:%S")

    with get_db_connection(path) as conn:
        cur = conn.execute(
            """
            INSERT INTO dealer_quotes (
                vin, dealer_name, quote_date, quoted_selling_price, doc_fee,
                mandatory_addons_cost, sales_tax, dmv_fees, total_otd, verdict, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                vin.upper(),
                dealer_name,
                quote_date,
                quoted_selling_price,
                doc_fee,
                mandatory_addons_cost,
                sales_tax,
                dmv_fees,
                total_otd,
                verdict,
                notes,
                now_iso,
            ),
        )
        quote_id = int(cur.lastrowid or 0)
        summary = (
            f"Logged quote #{quote_id}: ${quoted_selling_price:,.0f} selling + "
            f"${mandatory_addons_cost:,.0f} add-ons = ${total_otd:,.2f} OTD ({verdict})."
        )
        conn.execute(
            """
            INSERT INTO negotiation_logs (
                dealer_name, vin, timestamp, direction, channel, stage, summary, next_action, created_at
            ) VALUES (?, ?, ?, 'INBOUND', 'Email', 'Counter-Offer', ?, ?, ?)
            """,
            (
                dealer_name,
                vin.upper(),
                ts_human,
                summary,
                "Prepare counter-offer" if verdict != "ACCEPT" else "Proceed to F&I paperwork",
                now_iso,
            ),
        )
    return quote_id


def get_negotiation_history(vin: str, db_path: str | Path | None = None) -> dict[str, Any]:
    """Return prior dealer quotes and negotiation log entries for a VIN."""
    path = ensure_seeded_db(db_path)
    with get_db_connection(path) as conn:
        quotes = [
            dict(r)
            for r in conn.execute(
                """
                SELECT id, quote_date, quoted_selling_price, doc_fee,
                       mandatory_addons_cost, total_otd, verdict, notes
                FROM dealer_quotes
                WHERE UPPER(vin) = UPPER(?)
                ORDER BY id DESC
                """,
                (vin.strip(),),
            ).fetchall()
        ]
        logs = [
            dict(r)
            for r in conn.execute(
                """
                SELECT timestamp, direction, channel, stage, summary, next_action
                FROM negotiation_logs
                WHERE UPPER(vin) = UPPER(?)
                ORDER BY id DESC
                """,
                (vin.strip(),),
            ).fetchall()
        ]
    return {"vin": vin.upper(), "quotes": quotes, "logs": logs}


def log_outbound_offer(
    *,
    vin: str,
    dealer_name: str,
    subject: str,
    offer_otd_usd: float,
    summary: str,
    db_path: str | Path | None = None,
) -> int:
    """Persist an approved outbound counter-offer event to negotiation_logs."""
    path = ensure_seeded_db(db_path)
    now = datetime.now(UTC)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    ts_human = now.strftime("%Y-%m-%d %H:%M:%S")
    full_summary = f"[{subject}] Target OTD ${offer_otd_usd:,.2f}: {summary}"

    with get_db_connection(path) as conn:
        cur = conn.execute(
            """
            INSERT INTO negotiation_logs (
                dealer_name, vin, timestamp, direction, channel, stage, summary, next_action, created_at
            ) VALUES (?, ?, ?, 'OUTBOUND', 'Email', 'Counter-Offer', ?, ?, ?)
            """,
            (
                dealer_name,
                vin.upper(),
                ts_human,
                full_summary,
                "Await dealer internet manager response",
                now_iso,
            ),
        )
        return int(cur.lastrowid or 0)


def count_vehicles(db_path: str | Path | None = None) -> int:
    """Return total active vehicle count."""
    path = ensure_seeded_db(db_path)
    with get_db_connection(path) as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM vehicles WHERE status = 'ACTIVE'"
        ).fetchone()
    return int(row["cnt"]) if row else 0

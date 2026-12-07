"""Central configuration and synthetic dealership fixtures for AutoDeal Concierge."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables or defaults."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_model: str = Field(default="gemini-2.5-flash", alias="GEMINI_MODEL")
    fast_model: str = Field(default="gemini-2.5-flash-lite", alias="GEMINI_FAST_MODEL")
    coordinator_model: str = Field(
        default="gemini-2.5-flash",
        alias="GEMINI_COORDINATOR_MODEL",
    )
    reasoning_model: str = Field(default="gemini-2.5-pro", alias="GEMINI_REASONING_MODEL")
    autodeal_db_path: str = Field(
        default=str(PROJECT_ROOT / "data" / "synthetic_inventory.db"),
        alias="AUTODEAL_DB_PATH",
    )
    session_db_url: str = Field(
        default=f"sqlite+aiosqlite:///{PROJECT_ROOT / 'data' / 'sessions.db'}",
        alias="SESSION_DB_URL",
    )
    memory_file_path: str = Field(
        default=str(PROJECT_ROOT / "data" / "long_term_memory.json"),
        alias="MEMORY_FILE_PATH",
    )
    otel_enabled: bool = Field(default=True, alias="OTEL_ENABLED")
    otel_exporter_otlp_endpoint: str | None = Field(
        default=None,
        alias="OTEL_EXPORTER_OTLP_ENDPOINT",
    )
    otel_console_export: bool = Field(default=False, alias="OTEL_CONSOLE_EXPORT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()


# 100% synthetic fictional Bay Area / Northern California dealerships.
SYNTHETIC_DEALERSHIPS: list[dict[str, Any]] = [
    {
        "name": "Bayfront Luxury Motors",
        "city": "Burlingame",
        "region": "Peninsula",
        "distance_miles": 18,
        "base_url": "https://example.invalid/bayfront-luxury",
        "archetype_hint": "aggressive",
    },
    {
        "name": "Peninsula Prestige Auto",
        "city": "Palo Alto",
        "region": "Peninsula",
        "distance_miles": 31,
        "base_url": "https://example.invalid/peninsula-prestige",
        "archetype_hint": "urgency",
    },
    {
        "name": "Silicon Crest Motors",
        "city": "San Jose",
        "region": "South Bay",
        "distance_miles": 44,
        "base_url": "https://example.invalid/silicon-crest",
        "archetype_hint": "aggressive",
    },
    {
        "name": "Marin Autohaus",
        "city": "San Rafael",
        "region": "North Bay",
        "distance_miles": 16,
        "base_url": "https://example.invalid/marin-autohaus",
        "archetype_hint": "aggressive",
    },
    {
        "name": "Diablo Valley Imports",
        "city": "Concord",
        "region": "East Bay",
        "distance_miles": 22,
        "base_url": "https://example.invalid/diablo-valley",
        "archetype_hint": "urgency",
    },
    {
        "name": "Pacific Coast Motors",
        "city": "San Francisco",
        "region": "Metro SF",
        "distance_miles": 12,
        "base_url": "https://example.invalid/pacific-coast",
        "archetype_hint": "holdout",
    },
    {
        "name": "Capital Metro Auto",
        "city": "Sacramento",
        "region": "Central Valley",
        "distance_miles": 78,
        "base_url": "https://example.invalid/capital-metro",
        "archetype_hint": "urgency",
    },
    {
        "name": "Tri-Valley Motorwerks",
        "city": "Livermore",
        "region": "East Bay",
        "distance_miles": 36,
        "base_url": "https://example.invalid/tri-valley",
        "archetype_hint": "urgency",
    },
    {
        "name": "Golden Gate Auto Group",
        "city": "Oakland",
        "region": "East Bay",
        "distance_miles": 9,
        "base_url": "https://example.invalid/golden-gate",
        "archetype_hint": "holdout",
    },
    {
        "name": "Monterey Bay Motors",
        "city": "Seaside",
        "region": "Central Coast",
        "distance_miles": 108,
        "base_url": "https://example.invalid/monterey-bay",
        "archetype_hint": "holdout",
    },
]

DEALER_DISTANCE_MAP: dict[str, int] = {
    d["name"]: int(d["distance_miles"]) for d in SYNTHETIC_DEALERSHIPS
}

DEFAULT_BUYER_PROFILE: dict[str, Any] = {
    "buyer_name": "Alex Rivera",
    "max_otd_budget": 75000.0,
    "preferred_trim": "Premium Plus",
    "require_adaptive_damping": True,
    "require_sport_seats": True,
    "preferred_wheel_size": 20,
    "preferred_colors": ["Daytona Gray Pearl", "Mythos Black Metallic", "Navarra Blue Metallic"],
    "sales_tax_rate_pct": 9.75,
    "finance_apr_pct": 3.99,
    "captive_credit_usd": 2500.0,
    "target_region": "Bay Area",
}

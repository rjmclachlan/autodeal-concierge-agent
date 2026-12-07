"""FastAPI server exposing ADK agent endpoints, A2A Agent Card, health, and metrics."""

from __future__ import annotations

from pathlib import Path

from google.adk.cli.fast_api import get_fast_api_app

from autodeal_agent.config import get_settings
from autodeal_agent.db.connection import ensure_seeded_db
from autodeal_agent.db.repository import count_vehicles
from autodeal_agent.observability.metrics import get_metrics_registry
from autodeal_agent.observability.tracing import configure_telemetry

PROJECT_ROOT = Path(__file__).resolve().parent


def create_server():
    """Build and configure the FastAPI application with ADK routes, A2A card, and metrics."""
    settings = get_settings()
    configure_telemetry(settings)
    ensure_seeded_db(settings.autodeal_db_path)

    session_uri = settings.session_db_url
    if session_uri.startswith("sqlite:///"):
        raw_path = session_uri.removeprefix("sqlite:///")
        Path(raw_path).parent.mkdir(parents=True, exist_ok=True)
        session_uri = f"sqlite+aiosqlite:///{raw_path}"
    elif session_uri.startswith("sqlite+aiosqlite:///") and ":memory:" not in session_uri:
        raw_path = session_uri.removeprefix("sqlite+aiosqlite:///")
        Path(raw_path).parent.mkdir(parents=True, exist_ok=True)

    fastapi_app = get_fast_api_app(
        agents_dir=str(PROJECT_ROOT),
        session_service_uri=session_uri,
        allow_origins=["*"],
        web=False,
        a2a=False,
        trace_to_cloud=False,
    )

    @fastapi_app.get("/healthz", tags=["Operations"])
    def health_check() -> dict[str, object]:
        """Liveness and synthetic database readiness probe."""
        return {
            "status": "healthy",
            "service": "autodeal-concierge-agent",
            "model_routing": {
                "fast_tier": settings.fast_model,
                "coordinator_tier": settings.coordinator_model,
                "reasoning_tier": settings.reasoning_model,
            },
            "active_synthetic_vehicles": count_vehicles(settings.autodeal_db_path),
        }

    @fastapi_app.get("/metrics", tags=["Operations"])
    def metrics_snapshot() -> dict[str, object]:
        """Return live agent, tool, latency, token, and guardrail counters."""
        return get_metrics_registry().snapshot()

    @fastapi_app.get("/.well-known/agent.json", tags=["A2A"])
    def agent_card() -> dict[str, object]:
        """A2A-compliant Agent Card describing AutoDeal Concierge capabilities."""
        return {
            "name": "AutoDeal Concierge Agent",
            "description": (
                "Multi-agent synthetic automotive valuation and negotiation concierge built "
                "with Google ADK (ParallelAgent due diligence + LoopAgent critique refinement)."
            ),
            "version": "1.0.0",
            "protocolVersion": "0.2.0",
            "defaultInputModes": ["text"],
            "defaultOutputModes": ["text"],
            "capabilities": {
                "streaming": True,
                "pushNotifications": False,
                "stateTransitionHistory": True,
            },
            "skills": [
                {
                    "id": "inventory-discovery",
                    "name": "Inventory Discovery & Price Drops",
                    "description": "Filter synthetic inventory by trim, packages, price, and lot aging.",
                },
                {
                    "id": "deal-otd-valuation",
                    "name": "Deal Scoring & 3-Tier OTD Matrix",
                    "description": "Compute 0-100 deal ratings, statutory tax/DMV fees, and captive credit arbitrage.",
                },
                {
                    "id": "negotiation-strategy",
                    "name": "Cross-Shop Negotiation Playbook",
                    "description": "Benchmark dealer quotes and draft critique-verified counter-offer emails.",
                },
            ],
        }

    return fastapi_app


app = create_server()

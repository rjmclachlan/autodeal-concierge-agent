"""Integration tests for FastAPI operations, metrics, and A2A Agent Card endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from server import create_server


def test_server_health_metrics_and_agent_card():
    app = create_server()
    with TestClient(app) as client:
        adk_health = client.get("/health")
        assert adk_health.status_code == 200
        assert adk_health.json()["status"] == "ok"

        health = client.get("/healthz")
        assert health.status_code == 200
        body = health.json()
        assert body["status"] == "healthy"
        assert body["active_synthetic_vehicles"] > 0
        assert set(body["model_routing"].keys()) == {
            "fast_tier",
            "coordinator_tier",
            "reasoning_tier",
        }

        metrics = client.get("/metrics")
        assert metrics.status_code == 200
        m_body = metrics.json()
        assert "tool_calls_total" in m_body
        assert "guardrail_blocks_total" in m_body
        assert "intended_actions_logged_total" in m_body
        assert "pii_redactions_total" in m_body

        card = client.get("/.well-known/agent.json")
        assert card.status_code == 200
        c_body = card.json()
        assert c_body["name"] == "AutoDeal Concierge Agent"
        assert len(c_body["skills"]) == 3

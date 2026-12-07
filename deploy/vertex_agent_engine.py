"""Deploy AutoDeal Concierge to Vertex AI Agent Engine using AdkApp."""

from __future__ import annotations

import os


def deploy_to_agent_engine() -> None:
    """Package and deploy the ADK root_agent to Vertex AI Agent Engine."""
    import vertexai
    from vertexai import agent_engines

    from autodeal_agent import app

    project_id = os.environ["GCP_PROJECT_ID"]
    location = os.environ.get("GCP_REGION", "us-central1")
    staging_bucket = os.environ["VERTEX_STAGING_BUCKET"]

    vertexai.init(project=project_id, location=location, staging_bucket=staging_bucket)

    adk_app = agent_engines.AdkApp(
        agent=app.root_agent,
        enable_tracing=True,
    )

    remote_agent = agent_engines.create(
        adk_app,
        requirements=[
            "google-adk>=2.0.0",
            "pydantic>=2.7.0",
            "pydantic-settings>=2.2.0",
            "opentelemetry-api>=1.27.0",
            "opentelemetry-sdk>=1.27.0",
        ],
        display_name="AutoDeal Concierge Agent",
        description="Synthetic multi-agent automotive valuation and negotiation concierge.",
    )
    print(f"Deployed Vertex AI Agent Engine resource: {remote_agent.resource_name}")


if __name__ == "__main__":
    deploy_to_agent_engine()

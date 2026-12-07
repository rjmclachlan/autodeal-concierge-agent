"""OpenTelemetry tracer configuration for AutoDeal Concierge."""

from __future__ import annotations

import logging

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
)

from autodeal_agent.config import Settings, get_settings

logger = logging.getLogger("autodeal.tracing")
_TELEMETRY_CONFIGURED = False


def configure_telemetry(settings: Settings | None = None) -> TracerProvider:
    """Configure OpenTelemetry TracerProvider with optional OTLP or console export."""
    global _TELEMETRY_CONFIGURED
    cfg = settings or get_settings()

    if _TELEMETRY_CONFIGURED:
        provider = trace.get_tracer_provider()
        if isinstance(provider, TracerProvider):
            return provider

    resource = Resource.create({"service.name": "autodeal-concierge-agent"})
    provider = TracerProvider(resource=resource)

    if cfg.otel_enabled and cfg.otel_exporter_otlp_endpoint:
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

            exporter = OTLPSpanExporter(endpoint=cfg.otel_exporter_otlp_endpoint)
            provider.add_span_processor(BatchSpanProcessor(exporter))
        except Exception as exc:
            logger.warning("Failed to configure OTLP span exporter: %s", exc)
    elif cfg.otel_enabled and cfg.otel_console_export:
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))

    trace.set_tracer_provider(provider)
    _TELEMETRY_CONFIGURED = True
    return provider


def get_tracer(name: str = "autodeal_agent") -> trace.Tracer:
    """Return an OpenTelemetry Tracer instance."""
    return trace.get_tracer(name)

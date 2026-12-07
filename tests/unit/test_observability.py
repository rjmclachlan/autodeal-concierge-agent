"""Unit tests for AutoDealObservabilityPlugin guardrails, metrics, and tracing."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from autodeal_agent.observability.metrics import MetricsRegistry
from autodeal_agent.observability.plugin import AutoDealObservabilityPlugin


@pytest.mark.asyncio
async def test_plugin_guardrails_and_metrics():
    registry = MetricsRegistry()
    plugin = AutoDealObservabilityPlugin(metrics=registry)

    tool = SimpleNamespace(name="get_vehicle_details")
    ctx = SimpleNamespace(invocation_id="inv-1", function_call_id="fc-1", state={})

    # Malformed VIN should be blocked cleanly before DB execution
    blocked = await plugin.before_tool_callback(
        tool=tool,
        tool_args={"vin": "INVALID; DROP TABLE vehicles;--"},
        tool_context=ctx,
    )
    assert blocked is not None
    assert blocked["error_code"] == "GUARDRAIL_INVALID_VIN"

    # Valid VIN passes before_tool_callback and records latency in after_tool_callback
    allowed = await plugin.before_tool_callback(
        tool=tool,
        tool_args={"vin": "WAUSYNT0000001001"},
        tool_context=ctx,
    )
    assert allowed is None
    await plugin.after_tool_callback(
        tool=tool,
        tool_args={"vin": "WAUSYNT0000001001"},
        tool_context=ctx,
        result={"status": "ok"},
    )

    # Invalid limit guardrail
    search_tool = SimpleNamespace(name="search_inventory")
    blocked_limit = await plugin.before_tool_callback(
        tool=search_tool,
        tool_args={"limit": 500},
        tool_context=ctx,
    )
    assert blocked_limit is not None
    assert blocked_limit["error_code"] == "GUARDRAIL_INVALID_LIMIT"

    snap = registry.snapshot()
    assert snap["guardrail_blocks_total"] == 2
    assert snap["tool_calls_total"] == 1
    assert snap["tool_calls_by_tool"]["get_vehicle_details"] == 1

"""Unit tests for pre-execution intent logging, PII-safe logs, guardrails, and metrics."""

from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest
from google.genai import types

from autodeal_agent.observability.metrics import MetricsRegistry
from autodeal_agent.observability.plugin import AutoDealObservabilityPlugin
from autodeal_agent.schemas import SearchInventoryResponse


@pytest.mark.asyncio
async def test_plugin_pre_execution_intent_logging_guardrails_and_metrics(caplog):
    caplog.set_level(logging.INFO, logger="autodeal.observability")
    registry = MetricsRegistry()
    plugin = AutoDealObservabilityPlugin(metrics=registry)

    tool = SimpleNamespace(name="get_vehicle_details", _require_confirmation=False)
    ctx = SimpleNamespace(
        invocation_id="inv-1",
        function_call_id="fc-1",
        agent_name="AutoDealCoordinator",
        state={},
    )

    # 1. after_model_callback logs planned_tool_actions BEFORE tools execute (with PII redacted)
    llm_resp = SimpleNamespace(
        usage_metadata=SimpleNamespace(prompt_token_count=120, candidates_token_count=45),
        content=types.Content(
            role="model",
            parts=[
                types.Part(
                    function_call=types.FunctionCall(
                        name="send_counter_offer_email",
                        args={
                            "vin": "WAUSYNT0000001031",
                            "email_body": "Reply to buyer@example.com",
                        },
                    )
                )
            ],
        ),
    )
    await plugin.after_model_callback(callback_context=ctx, llm_response=llm_resp)

    # 2. Malformed VIN blocked in before_tool_callback
    blocked = await plugin.before_tool_callback(
        tool=tool,
        tool_args={"vin": "INVALID; DROP TABLE vehicles;--"},
        tool_context=ctx,
    )
    assert blocked is not None
    assert blocked["error_code"] == "GUARDRAIL_INVALID_VIN"

    # 3. Valid VIN logs tool_intent before execution and accepts Pydantic BaseModel result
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
        result=SearchInventoryResponse(status="ok", total_matches=1),
    )

    # 4. Invalid limit guardrail
    search_tool = SimpleNamespace(name="search_inventory", _require_confirmation=False)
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
    assert snap["intended_actions_logged_total"] == 4
    assert snap["prompt_tokens_total"] == 120
    assert snap["completion_tokens_total"] == 45
    assert snap["pii_redactions_total"] >= 1

    log_blob = "\n".join(rec.message for rec in caplog.records)
    assert '"event_type": "planned_tool_actions"' in log_blob
    assert '"event_type": "tool_intent"' in log_blob
    assert "buyer@example.com" not in log_blob
    assert "[REDACTED_EMAIL]" in log_blob

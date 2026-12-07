"""ADK BasePlugin providing pre-execution intent logs, OTel spans, PII redaction, and guardrails."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import TYPE_CHECKING, Any, override

from google.adk.plugins.base_plugin import BasePlugin
from opentelemetry.trace import Span, Status, StatusCode
from pydantic import BaseModel

from autodeal_agent.observability.metrics import MetricsRegistry, get_metrics_registry
from autodeal_agent.observability.redaction import PIIRedactor
from autodeal_agent.observability.tracing import configure_telemetry, get_tracer

if TYPE_CHECKING:
    from google.adk.agents.base_agent import BaseAgent
    from google.adk.agents.callback_context import CallbackContext
    from google.adk.models.llm_request import LlmRequest
    from google.adk.models.llm_response import LlmResponse
    from google.adk.tools.base_tool import BaseTool
    from google.adk.tools.tool_context import ToolContext
    from google.genai import types

logger = logging.getLogger("autodeal.observability")

_VIN_PATTERN = re.compile(r"^[A-HJ-NPR-Z0-9]{6,17}$", re.IGNORECASE)


class AutoDealObservabilityPlugin(BasePlugin):
    """Cross-cutting ADK plugin for pre-execution intent logging, tracing, guardrails, and memory."""

    def __init__(
        self,
        name: str = "autodeal_observability",
        metrics: MetricsRegistry | None = None,
    ) -> None:
        super().__init__(name=name)
        configure_telemetry()
        self.tracer = get_tracer("autodeal_agent.plugin")
        self.metrics = metrics or get_metrics_registry()
        self._tool_timers: dict[str, float] = {}
        self._tool_spans: dict[str, Span] = {}
        self._agent_timers: dict[str, float] = {}

    def _log_event(self, event_type: str, **fields: Any) -> None:
        redacted_fields, cnt = PIIRedactor.redact_payload(fields)
        if cnt:
            self.metrics.record_pii_redactions(cnt)
        payload = {"event_type": event_type, **redacted_fields}
        logger.info(json.dumps(payload, default=str))

    @staticmethod
    def _extract_result_status(result: Any) -> tuple[str, bool, str | None]:
        if isinstance(result, BaseModel):
            data = result.model_dump()
        elif isinstance(result, dict):
            data = result
        else:
            return "ok", False, None
        status_val = str(data.get("status", "ok"))
        error_code = data.get("error_code")
        return status_val, status_val == "error", str(error_code) if error_code else None

    @override
    async def before_agent_callback(
        self,
        *,
        agent: BaseAgent,
        callback_context: CallbackContext,
    ) -> types.Content | None:
        key = f"{callback_context.invocation_id}:{agent.name}"
        self._agent_timers[key] = time.perf_counter()
        self.metrics.record_agent_invocation(agent.name)
        self._log_event(
            "agent_intent",
            agent_name=agent.name,
            model=getattr(agent, "model", None),
            invocation_id=callback_context.invocation_id,
            active_vin=callback_context.state.get("active_vin"),
        )
        return None

    @override
    async def after_agent_callback(
        self,
        *,
        agent: BaseAgent,
        callback_context: CallbackContext,
    ) -> types.Content | None:
        key = f"{callback_context.invocation_id}:{agent.name}"
        start = self._agent_timers.pop(key, None)
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2) if start else 0.0

        # Auto-persist session to PII-redacted long-term memory when preferences or offers change
        if callback_context.state.get("memory_dirty") and hasattr(
            callback_context, "_invocation_context"
        ):
            inv_ctx = callback_context._invocation_context
            if inv_ctx.memory_service is not None and inv_ctx.session is not None:
                try:
                    await inv_ctx.memory_service.add_session_to_memory(inv_ctx.session)
                    callback_context.state["memory_dirty"] = False
                except Exception as exc:
                    logger.warning("Auto-memory flush failed: %s", exc)

        self._log_event(
            "agent_end",
            agent_name=agent.name,
            invocation_id=callback_context.invocation_id,
            latency_ms=latency_ms,
        )
        return None

    @override
    async def before_model_callback(
        self,
        *,
        callback_context: CallbackContext,
        llm_request: LlmRequest,
    ) -> LlmResponse | None:
        last_prompt_preview = ""
        contents = getattr(llm_request, "contents", None) or []
        if contents:
            last_parts = getattr(contents[-1], "parts", None) or []
            texts = [getattr(p, "text", "") for p in last_parts if getattr(p, "text", None)]
            last_prompt_preview = " ".join(texts)[:180]

        self._log_event(
            "llm_intent",
            agent_name=callback_context.agent_name,
            invocation_id=callback_context.invocation_id,
            model=getattr(llm_request, "model", None),
            prompt_preview=last_prompt_preview,
        )
        return None

    @override
    async def after_model_callback(
        self,
        *,
        callback_context: CallbackContext,
        llm_response: LlmResponse,
    ) -> LlmResponse | None:
        prompt_tokens = 0
        completion_tokens = 0
        usage = getattr(llm_response, "usage_metadata", None)
        if usage is not None:
            prompt_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
            completion_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
        self.metrics.record_llm_usage(prompt_tokens, completion_tokens)

        # Pre-execution intent logging: record planned tool calls proposed by the model
        planned_actions: list[dict[str, Any]] = []
        content = getattr(llm_response, "content", None)
        for part in getattr(content, "parts", None) or []:
            fn_call = getattr(part, "function_call", None)
            if fn_call is not None:
                planned_actions.append(
                    {
                        "tool": getattr(fn_call, "name", "unknown"),
                        "args": dict(getattr(fn_call, "args", None) or {}),
                    }
                )

        if planned_actions:
            self.metrics.record_intended_action(len(planned_actions))
            self._log_event(
                "planned_tool_actions",
                agent_name=callback_context.agent_name,
                invocation_id=callback_context.invocation_id,
                planned_actions=planned_actions,
            )

        self._log_event(
            "llm_response",
            agent_name=callback_context.agent_name,
            invocation_id=callback_context.invocation_id,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            planned_action_count=len(planned_actions),
        )
        return None

    @override
    async def before_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
    ) -> dict[str, Any] | None:
        timer_key = f"{tool_context.invocation_id}:{tool.name}:{tool_context.function_call_id}"
        self._tool_timers[timer_key] = time.perf_counter()

        # Log intended tool action and open OTel span PRIOR to tool execution
        requires_confirmation = bool(getattr(tool, "_require_confirmation", False))
        self.metrics.record_intended_action(1)
        self._log_event(
            "tool_intent",
            tool_name=tool.name,
            invocation_id=tool_context.invocation_id,
            requires_human_approval=requires_confirmation,
            intended_args=tool_args,
        )
        span = self.tracer.start_span(f"tool.{tool.name}")
        span.set_attribute("tool.name", tool.name)
        span.set_attribute("tool.requires_human_approval", requires_confirmation)
        self._tool_spans[timer_key] = span

        # Input guardrail 1: Validate VIN arguments before database access
        if "vin" in tool_args and tool_args["vin"] is not None:
            vin_val = str(tool_args["vin"]).strip()
            if not _VIN_PATTERN.match(vin_val):
                self.metrics.record_guardrail_block()
                self._log_event(
                    "guardrail_block",
                    tool_name=tool.name,
                    reason="invalid_vin_format",
                    vin=vin_val,
                )
                self._finish_span(
                    timer_key,
                    latency_ms=0.0,
                    status_str="error",
                    error_code="GUARDRAIL_INVALID_VIN",
                )
                return {
                    "status": "error",
                    "error_code": "GUARDRAIL_INVALID_VIN",
                    "message": (
                        f"Blocked invalid VIN '{vin_val}'. A synthetic VIN must be "
                        "6-17 alphanumeric characters (excluding I, O, Q)."
                    ),
                }

        # Input guardrail 2: Enforce numeric bounds on price and result limits
        if "max_price" in tool_args and tool_args["max_price"] is not None:
            if float(tool_args["max_price"]) <= 0:
                self.metrics.record_guardrail_block()
                self._finish_span(
                    timer_key,
                    latency_ms=0.0,
                    status_str="error",
                    error_code="GUARDRAIL_INVALID_PRICE",
                )
                return {
                    "status": "error",
                    "error_code": "GUARDRAIL_INVALID_PRICE",
                    "message": "max_price must be a positive USD dollar amount.",
                }

        if "limit" in tool_args and tool_args["limit"] is not None:
            if int(tool_args["limit"]) > 50 or int(tool_args["limit"]) < 1:
                self.metrics.record_guardrail_block()
                self._finish_span(
                    timer_key,
                    latency_ms=0.0,
                    status_str="error",
                    error_code="GUARDRAIL_INVALID_LIMIT",
                )
                return {
                    "status": "error",
                    "error_code": "GUARDRAIL_INVALID_LIMIT",
                    "message": "limit must be between 1 and 50.",
                }

        return None

    def _finish_span(
        self,
        timer_key: str,
        *,
        latency_ms: float,
        status_str: str,
        error_code: str | None = None,
    ) -> None:
        self._tool_timers.pop(timer_key, None)
        span = self._tool_spans.pop(timer_key, None)
        if span is None:
            return
        span.set_attribute("tool.latency_ms", latency_ms)
        span.set_attribute("tool.status", status_str)
        if status_str == "error":
            span.set_status(Status(StatusCode.ERROR, error_code or "TOOL_ERROR"))
        span.end()

    @override
    async def after_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
        result: dict[str, Any] | BaseModel,
    ) -> dict[str, Any] | None:
        timer_key = f"{tool_context.invocation_id}:{tool.name}:{tool_context.function_call_id}"
        start = self._tool_timers.get(timer_key)
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2) if start else 0.0
        status_str, is_error, error_code = self._extract_result_status(result)

        self.metrics.record_tool_call(tool.name, latency_ms, is_error=is_error)
        self._finish_span(
            timer_key,
            latency_ms=latency_ms,
            status_str=status_str,
            error_code=error_code,
        )

        self._log_event(
            "tool_result",
            tool_name=tool.name,
            invocation_id=tool_context.invocation_id,
            latency_ms=latency_ms,
            status=status_str,
            is_error=is_error,
            arg_keys=sorted(tool_args.keys()),
        )
        return None

    @override
    async def on_tool_error_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
        error: Exception,
    ) -> dict[str, Any] | None:
        timer_key = f"{tool_context.invocation_id}:{tool.name}:{tool_context.function_call_id}"
        start = self._tool_timers.get(timer_key)
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2) if start else 0.0
        self.metrics.record_tool_call(tool.name, latency_ms, is_error=True)
        self._finish_span(
            timer_key,
            latency_ms=latency_ms,
            status_str="error",
            error_code="TOOL_EXECUTION_ERROR",
        )
        self._log_event(
            "tool_error",
            tool_name=tool.name,
            arg_keys=sorted(tool_args.keys()),
            error=str(error),
        )
        return {
            "status": "error",
            "error_code": "TOOL_EXECUTION_ERROR",
            "message": f"Tool '{tool.name}' failed gracefully: {error}",
        }

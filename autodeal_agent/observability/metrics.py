"""Thread-safe in-process telemetry counters and latency metrics."""

from __future__ import annotations

import threading
from collections import defaultdict
from typing import Any


class MetricsRegistry:
    """Thread-safe metrics store exposed via /metrics and inspected in tests."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._agent_invocations: dict[str, int] = defaultdict(int)
            self._tool_calls: dict[str, int] = defaultdict(int)
            self._tool_errors: dict[str, int] = defaultdict(int)
            self._tool_latency_sum_ms: dict[str, float] = defaultdict(float)
            self._tool_latency_max_ms: dict[str, float] = defaultdict(float)
            self._llm_calls: int = 0
            self._prompt_tokens: int = 0
            self._completion_tokens: int = 0
            self._guardrail_blocks: int = 0
            self._intended_actions_logged: int = 0
            self._pii_redactions: int = 0

    def record_agent_invocation(self, agent_name: str) -> None:
        with self._lock:
            self._agent_invocations[agent_name] += 1

    def record_tool_call(self, tool_name: str, latency_ms: float, is_error: bool = False) -> None:
        with self._lock:
            self._tool_calls[tool_name] += 1
            if is_error:
                self._tool_errors[tool_name] += 1
            self._tool_latency_sum_ms[tool_name] += latency_ms
            if latency_ms > self._tool_latency_max_ms[tool_name]:
                self._tool_latency_max_ms[tool_name] = latency_ms

    def record_llm_usage(self, prompt_tokens: int = 0, completion_tokens: int = 0) -> None:
        with self._lock:
            self._llm_calls += 1
            self._prompt_tokens += max(0, int(prompt_tokens))
            self._completion_tokens += max(0, int(completion_tokens))

    def record_guardrail_block(self) -> None:
        with self._lock:
            self._guardrail_blocks += 1

    def record_intended_action(self, count: int = 1) -> None:
        with self._lock:
            self._intended_actions_logged += max(0, int(count))

    def record_pii_redactions(self, count: int) -> None:
        with self._lock:
            self._pii_redactions += max(0, int(count))

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-serializable summary of all recorded metrics."""
        with self._lock:
            avg_latencies = {
                name: round(self._tool_latency_sum_ms[name] / count, 2)
                for name, count in self._tool_calls.items()
                if count > 0
            }
            return {
                "agent_invocations_total": sum(self._agent_invocations.values()),
                "agent_invocations_by_agent": dict(self._agent_invocations),
                "tool_calls_total": sum(self._tool_calls.values()),
                "tool_calls_by_tool": dict(self._tool_calls),
                "tool_errors_by_tool": dict(self._tool_errors),
                "tool_latency_avg_ms": avg_latencies,
                "tool_latency_max_ms": {
                    k: round(v, 2) for k, v in self._tool_latency_max_ms.items()
                },
                "llm_calls_total": self._llm_calls,
                "prompt_tokens_total": self._prompt_tokens,
                "completion_tokens_total": self._completion_tokens,
                "guardrail_blocks_total": self._guardrail_blocks,
                "intended_actions_logged_total": self._intended_actions_logged,
                "pii_redactions_total": self._pii_redactions,
            }


_DEFAULT_REGISTRY = MetricsRegistry()


def get_metrics_registry() -> MetricsRegistry:
    """Return the singleton MetricsRegistry instance."""
    return _DEFAULT_REGISTRY

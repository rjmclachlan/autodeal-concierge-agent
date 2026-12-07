"""Integration tests verifying model routing, HITL tool registration, Pydantic outputs, and evalset."""

from __future__ import annotations

import typing
from pathlib import Path

from google.adk.agents import LlmAgent, LoopAgent, ParallelAgent, SequentialAgent
from google.adk.evaluation.eval_set import EvalSet
from google.adk.tools import FunctionTool
from pydantic import BaseModel

from autodeal_agent import app, root_agent
from autodeal_agent.config import get_settings

EVALSET_PATH = Path(__file__).resolve().parent.parent / "eval" / "autodeal.evalset.json"


def test_agent_hierarchy_model_routing_and_hitl():
    settings = get_settings()
    assert app.name == "autodeal_agent"
    assert app.root_agent is root_agent
    assert isinstance(root_agent, LlmAgent)
    assert root_agent.name == "AutoDealCoordinator"
    assert root_agent.model == settings.coordinator_model
    assert len(app.plugins) == 1
    assert app.resumability_config is not None
    assert app.resumability_config.is_resumable is True

    # Verify HITL confirmation gate on send_counter_offer_email
    hitl_tools = [
        t
        for t in root_agent.tools
        if isinstance(t, FunctionTool) and t.name == "send_counter_offer_email"
    ]
    assert len(hitl_tools) == 1
    assert hitl_tools[0]._require_confirmation is True

    scout = root_agent.sub_agents[0]
    pipeline = root_agent.sub_agents[1]
    assert isinstance(scout, LlmAgent)
    assert scout.model == settings.fast_model
    assert isinstance(pipeline, SequentialAgent)

    parallel_dd, refinement_loop = pipeline.sub_agents
    assert isinstance(parallel_dd, ParallelAgent)
    assert [a.name for a in parallel_dd.sub_agents] == [
        "ValuationAnalystAgent",
        "MarketIntelAnalystAgent",
    ]
    for specialist in parallel_dd.sub_agents:
        assert specialist.model == settings.fast_model

    assert isinstance(refinement_loop, LoopAgent)
    assert refinement_loop.max_iterations == 2
    strategist, critic = refinement_loop.sub_agents
    assert strategist.name == "NegotiationStrategistAgent"
    assert critic.name == "StrategyCriticAgent"
    assert strategist.model == settings.reasoning_model
    assert critic.model == settings.reasoning_model


def test_all_callable_tools_have_docstrings_and_pydantic_outputs():
    def _collect_agents(node):
        yield node
        for sub in getattr(node, "sub_agents", []) or []:
            yield from _collect_agents(sub)

    for node in _collect_agents(root_agent):
        for tool in getattr(node, "tools", []) or []:
            fn = tool.func if isinstance(tool, FunctionTool) else tool
            if callable(fn) and getattr(fn, "__module__", "").startswith("autodeal_agent."):
                assert fn.__doc__, f"Tool {fn.__name__} is missing a docstring"
                hints = typing.get_type_hints(fn)
                ret_type = hints.get("return")
                assert isinstance(ret_type, type) and issubclass(ret_type, BaseModel), (
                    f"Tool {fn.__name__} must return an explicit Pydantic BaseModel, got {ret_type}"
                )


def test_evalset_validates_against_adk_schema():
    raw = EVALSET_PATH.read_text(encoding="utf-8")
    parsed = EvalSet.model_validate_json(raw)
    assert parsed.eval_set_id == "autodeal_concierge_eval_set"
    assert len(parsed.eval_cases) == 4

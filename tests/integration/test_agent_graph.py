"""Integration tests verifying the ADK multi-agent topology, tool schemas, and evalset."""

from __future__ import annotations

from pathlib import Path

from google.adk.agents import LlmAgent, LoopAgent, ParallelAgent, SequentialAgent
from google.adk.evaluation.eval_set import EvalSet

from autodeal_agent import app, root_agent

EVALSET_PATH = Path(__file__).resolve().parent.parent / "eval" / "autodeal.evalset.json"


def test_agent_hierarchy_and_tools():
    assert app.name == "autodeal_agent"
    assert app.root_agent is root_agent
    assert isinstance(root_agent, LlmAgent)
    assert root_agent.name == "AutoDealCoordinator"
    assert len(app.plugins) == 1

    sub_names = [s.name for s in root_agent.sub_agents]
    assert sub_names == ["InventoryScoutAgent", "DealAnalysisPipeline"]

    scout = root_agent.sub_agents[0]
    pipeline = root_agent.sub_agents[1]
    assert isinstance(scout, LlmAgent)
    assert isinstance(pipeline, SequentialAgent)

    parallel_dd, refinement_loop = pipeline.sub_agents
    assert isinstance(parallel_dd, ParallelAgent)
    assert [a.name for a in parallel_dd.sub_agents] == [
        "ValuationAnalystAgent",
        "MarketIntelAnalystAgent",
    ]
    assert isinstance(refinement_loop, LoopAgent)
    assert refinement_loop.max_iterations == 2
    assert [a.name for a in refinement_loop.sub_agents] == [
        "NegotiationStrategistAgent",
        "StrategyCriticAgent",
    ]


def test_all_callable_tools_have_docstrings():
    def _collect_agents(node):
        yield node
        for sub in getattr(node, "sub_agents", []) or []:
            yield from _collect_agents(sub)

    for node in _collect_agents(root_agent):
        for tool in getattr(node, "tools", []) or []:
            if callable(tool):
                assert tool.__doc__, f"Tool {tool.__name__} is missing a docstring"


def test_evalset_validates_against_adk_schema():
    raw = EVALSET_PATH.read_text(encoding="utf-8")
    parsed = EvalSet.model_validate_json(raw)
    assert parsed.eval_set_id == "autodeal_concierge_eval_set"
    assert len(parsed.eval_cases) == 4

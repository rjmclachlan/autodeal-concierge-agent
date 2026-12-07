"""ADK AgentEvaluator suite (runs live when GOOGLE_API_KEY is available)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from google.adk.evaluation.agent_evaluator import AgentEvaluator

EVALSET_FILE = Path(__file__).resolve().parent / "autodeal.evalset.json"


@pytest.mark.asyncio
@pytest.mark.skipif(
    not (os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")),
    reason="GOOGLE_API_KEY/GEMINI_API_KEY not set; skipping live LLM ADK evaluation",
)
async def test_autodeal_agent_evalset():
    await AgentEvaluator.evaluate(
        agent_module="autodeal_agent",
        eval_dataset_file_path_or_dir=str(EVALSET_FILE),
        num_runs=1,
    )

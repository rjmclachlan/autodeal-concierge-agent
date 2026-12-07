"""CLI utility for seeding synthetic data, inspecting the agent graph, and chatting."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import uuid

from google.adk.runners import Runner
from google.genai import types

from autodeal_agent import app as adk_app
from autodeal_agent import root_agent
from autodeal_agent.config import DEFAULT_BUYER_PROFILE, get_settings
from autodeal_agent.db import repository
from autodeal_agent.db.seeder import seed_synthetic_inventory
from autodeal_agent.domain.market import build_market_intelligence
from autodeal_agent.domain.otd import compute_otd_matrix
from autodeal_agent.domain.scoring import compute_deal_score
from autodeal_agent.memory.services import create_memory_service, create_session_service


def _cmd_seed() -> int:
    settings = get_settings()
    summary = seed_synthetic_inventory(db_path=settings.autodeal_db_path, reset=True)
    print(json.dumps(summary, indent=2))
    return 0


def _print_agent_tree(agent, indent: int = 0) -> None:
    prefix = "  " * indent
    kind = type(agent).__name__
    model_val = getattr(agent, "model", None)
    model_str = f" [model={model_val}]" if model_val else ""
    tools = [
        f"{getattr(t, 'name', getattr(t, '__name__', str(t)))}"
        f"{' (HITL)' if getattr(t, '_require_confirmation', False) else ''}"
        for t in getattr(agent, "tools", [])
    ]
    tool_str = f" | tools={tools}" if tools else ""
    print(f"{prefix}- {agent.name} ({kind}){model_str}{tool_str}")
    for sub in getattr(agent, "sub_agents", []) or []:
        _print_agent_tree(sub, indent + 1)


def _cmd_inspect() -> int:
    settings = get_settings()
    seed_synthetic_inventory(db_path=settings.autodeal_db_path, reset=True)
    print("=== AutoDeal Concierge ADK Graph ===")
    _print_agent_tree(root_agent)

    active = repository.get_active_vehicles(settings.autodeal_db_path)
    sample = active[0]
    score = compute_deal_score(sample, DEFAULT_BUYER_PROFILE)
    otd = compute_otd_matrix(sample)
    intel = build_market_intelligence(sample, active)

    print("\n=== Offline Deterministic Sample Report ===")
    print(f"Sample VIN: {sample['vin']} ({sample['year']} {sample['model']} {sample['trim']})")
    print(f"Dealer: {sample['dealer_name']} ({intel.target_archetype.archetype})")
    print(f"Deal Score: {score.total_score}/100 ({score.rating_tier})")
    print(f"Baseline Dealer OTD: ${otd.baseline_dealer_otd:,.2f}")
    for tier in otd.tiers:
        print(
            f"  - {tier.tier_label}: ${tier.total_otd:,.2f} OTD (w/ credit: ${tier.otd_with_captive_credit:,.2f})"
        )
    return 0


async def _run_chat(user_id: str, session_id: str | None) -> int:
    if not (os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")):
        print(
            "GOOGLE_API_KEY (or GEMINI_API_KEY) is not set. Export it in your environment "
            "or run `python cli.py inspect` for an offline deterministic demo.",
            file=sys.stderr,
        )
        return 1

    settings = get_settings()
    seed_synthetic_inventory(db_path=settings.autodeal_db_path, reset=False)
    session_service = create_session_service(settings)
    memory_service = create_memory_service(settings)

    runner = Runner(
        app=adk_app,
        session_service=session_service,
        memory_service=memory_service,
    )

    sid = session_id or f"cli-{uuid.uuid4().hex[:8]}"
    existing = await session_service.get_session(
        app_name=adk_app.name, user_id=user_id, session_id=sid
    )
    if existing is None:
        await session_service.create_session(app_name=adk_app.name, user_id=user_id, session_id=sid)

    print(f"AutoDeal Concierge session '{sid}' ready. Type 'exit' or 'quit' to stop.\n")
    while True:
        try:
            prompt = input("You> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not prompt:
            continue
        if prompt.lower() in {"exit", "quit"}:
            break

        content = types.Content(role="user", parts=[types.Part(text=prompt)])
        async for event in runner.run_async(
            user_id=user_id,
            session_id=sid,
            new_message=content,
        ):
            if event.is_final_response() and event.content and event.content.parts:
                text = "\n".join(p.text for p in event.content.parts if getattr(p, "text", None))
                if text:
                    print(f"\nConcierge>\n{text}\n")

    latest_session = await session_service.get_session(
        app_name=adk_app.name, user_id=user_id, session_id=sid
    )
    if latest_session is not None:
        await memory_service.add_session_to_memory(latest_session)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="AutoDeal Concierge Agent CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("seed", help="Reset and seed the synthetic inventory SQLite database")
    sub.add_parser("inspect", help="Inspect the ADK agent hierarchy and run an offline sample")

    chat_p = sub.add_parser("chat", help="Start an interactive multi-turn agent chat session")
    chat_p.add_argument("--user-id", default="demo_buyer", help="Buyer user ID for session/memory")
    chat_p.add_argument("--session-id", default=None, help="Optional existing session ID to resume")

    args = parser.parse_args()
    if args.command == "seed":
        return _cmd_seed()
    if args.command == "inspect":
        return _cmd_inspect()
    if args.command == "chat":
        return asyncio.run(_run_chat(args.user_id, args.session_id))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Multi-agent ADK orchestration graph with strategic model routing and HITL hooks."""

from __future__ import annotations

from google.adk.agents import LlmAgent, LoopAgent, ParallelAgent, SequentialAgent
from google.adk.apps import App
from google.adk.apps._configs import EventsCompactionConfig, ResumabilityConfig
from google.adk.tools import FunctionTool, load_memory

from autodeal_agent.config import get_settings
from autodeal_agent.observability.plugin import AutoDealObservabilityPlugin
from autodeal_agent.tools.inventory_tools import (
    get_recent_price_drops,
    get_vehicle_details,
    search_inventory,
)
from autodeal_agent.tools.negotiation_tools import (
    approve_negotiation_strategy,
    get_buyer_preferences,
    get_negotiation_history,
    log_dealer_quote,
    save_buyer_preferences,
    send_counter_offer_email,
)
from autodeal_agent.tools.valuation_tools import (
    analyze_market_intelligence,
    calculate_otd_matrix,
    score_vehicle_deal,
)


def build_agent_app(model_name: str | None = None) -> tuple[LlmAgent, App]:
    """Construct the AutoDeal multi-agent hierarchy with tiered model routing and HITL."""
    settings = get_settings()

    # Strategic model routing:
    # - Fast/lightweight tier for deterministic tool-dispatch specialists
    # - Balanced tier for primary user-facing intent routing and state orchestration
    # - Reasoning tier for complex multi-source synthesis and mathematical verification
    fast_model = model_name or settings.fast_model
    coordinator_model = model_name or settings.coordinator_model
    reasoning_model = model_name or settings.reasoning_model

    # Explicit Human-in-the-Loop (HITL) gate for outbound dealer offer dispatch
    hitl_send_offer_tool = FunctionTool(
        send_counter_offer_email,
        require_confirmation=True,
    )

    inventory_scout = LlmAgent(
        name="InventoryScoutAgent",
        model=fast_model,
        description=(
            "Discovers synthetic Bay Area inventory, inspects VIN specifications, "
            "and surfaces recent multi-channel price drops."
        ),
        instruction="""You are the Inventory Scout for AutoDeal Concierge.
Your job is to find matching vehicles in the synthetic inventory database and report exact VINs, trims, packages, dealer names, days on lot, and pricing.

Rules:
- ALWAYS call `search_inventory`, `get_vehicle_details`, or `get_recent_price_drops` rather than guessing inventory.
- Highlight whether each vehicle has Sport Adaptive Damping, Sport Seats Plus, 20-inch wheels, and any mandatory dealer add-ons.
- Clearly present the 17-character synthetic VIN for each vehicle so the buyer can ask for a full deal evaluation.""",
        tools=[search_inventory, get_vehicle_details, get_recent_price_drops],
        output_key="inventory_summary",
    )

    valuation_analyst = LlmAgent(
        name="ValuationAnalystAgent",
        model=fast_model,
        description=(
            "Computes deterministic 0-100 deal scores and 3-tier Out-The-Door (OTD) "
            "pricing matrices with statutory fees and captive credit arbitrage."
        ),
        instruction="""You are the Quantitative Valuation Analyst.
Target active VIN in state (if set): {active_vin?}.
Saved buyer preferences: {user:preferences?}.

For the requested VIN (or active VIN in context):
1. Call `score_vehicle_deal` to get the deterministic 0-100 Deal Rating Score and point breakdown.
2. Call `calculate_otd_matrix` to compute the baseline dealer OTD vs Tier 1/2/3 negotiation targets (stripping mandatory dealer add-ons and avoiding captive-credit double counting).
3. Summarize the exact numbers faithfully without altering or rounding away cents/dollars from tool outputs.""",
        tools=[score_vehicle_deal, calculate_otd_matrix, get_vehicle_details],
        output_key="valuation_report",
    )

    market_intel_analyst = LlmAgent(
        name="MarketIntelAnalystAgent",
        model=fast_model,
        description=(
            "Assesses dealer markdown archetypes, regional floorplan carrying costs, "
            "cross-shop comparables, and prior negotiation history."
        ),
        instruction="""You are the Market Intelligence & Cross-Shop Analyst.
Target active VIN in state (if set): {active_vin?}.

For the requested VIN:
1. Call `analyze_market_intelligence` to obtain the target dealer's markdown archetype, regional floorplan carrying-cost velocity, top 3 cross-shop comps, and leverage bullets.
2. Call `get_negotiation_history` to check if any quotes or messages have already been logged for this VIN.
3. Present concrete comparable VINs, dollar gaps, and dealer behavior patterns.""",
        tools=[analyze_market_intelligence, get_negotiation_history],
        output_key="market_comp_report",
    )

    parallel_due_diligence = ParallelAgent(
        name="ParallelDueDiligence",
        description="Concurrently runs financial OTD/deal valuation and regional market intelligence.",
        sub_agents=[valuation_analyst, market_intel_analyst],
    )

    negotiation_strategist = LlmAgent(
        name="NegotiationStrategistAgent",
        model=reasoning_model,
        description=(
            "Synthesizes valuation math and cross-shop leverage into a 3-tier OTD offer "
            "playbook and ready-to-send dealer counter-offer email."
        ),
        instruction="""You are the Senior Negotiation Strategist.
Use ONLY verified facts from the upstream reports:
- Valuation Report: {valuation_report}
- Market & Comp Report: {market_comp_report}
- Buyer Preferences: {user:preferences?}
- Prior Critic Feedback (if revising): {critique_feedback?}

Produce a concise, actionable negotiation playbook containing:
1. **Deal Verdict & Score Summary** (Deal Score, tier, MSRP vs true asking price).
2. **3-Tier OTD Offer Table** (Tier 1 Aggressive Opening, Tier 2 Realistic Target, Tier 3 Walk-Away Ceiling — exact OTD figures from `valuation_report`, explicitly stating $0 dealer add-ons and captive financing arbitrage net profit).
3. **Dealer Archetype Playbook** (tailored to the dealer's archetype and lot age).
4. **Ready-to-Send Counter-Offer Email** citing exact comparable VIN(s) and dollar savings from `market_comp_report`.

Never invent VINs, dollar amounts, or add-on terms not present in the reports.""",
        output_key="draft_strategy",
    )

    strategy_critic = LlmAgent(
        name="StrategyCriticAgent",
        model=reasoning_model,
        description=(
            "Audits the drafted negotiation strategy for mathematical fidelity, add-on "
            "removal, and grounded comp citations before approving."
        ),
        instruction="""You are the Negotiation Quality & Math Critic.
Audit `{draft_strategy}` against `{valuation_report}` and `{market_comp_report}`.

Checklist:
1. Do the Tier 1, Tier 2, and Tier 3 OTD totals in `{draft_strategy}` match `{valuation_report}`?
2. Does the strategy explicitly demand removal of any mandatory dealer add-ons (or confirm $0 add-ons)?
3. Are every cited comparable VIN and dealer name grounded in `{market_comp_report}`?
4. Is there a clear Walk-Away Ceiling and a professional counter-offer email?

If ALL four checks pass, call `approve_negotiation_strategy` with a one-sentence summary and immediately conclude.
If ANY check fails, do NOT call `approve_negotiation_strategy`; instead output specific bulleted corrections needed.""",
        tools=[approve_negotiation_strategy],
        output_key="critique_feedback",
    )

    strategy_refinement_loop = LoopAgent(
        name="StrategyRefinementLoop",
        description="Iteratively drafts and audits the negotiation playbook until verified.",
        sub_agents=[negotiation_strategist, strategy_critic],
        max_iterations=2,
    )

    deal_analysis_pipeline = SequentialAgent(
        name="DealAnalysisPipeline",
        description=(
            "End-to-end deal evaluation pipeline: runs parallel financial & market due "
            "diligence followed by a critique-verified negotiation strategy loop."
        ),
        sub_agents=[parallel_due_diligence, strategy_refinement_loop],
    )

    coordinator = LlmAgent(
        name="AutoDealCoordinator",
        model=coordinator_model,
        description=(
            "Primary concierge orchestrator managing buyer preferences, memory recall, "
            "inventory discovery, deal analysis pipelines, quote benchmarking, and HITL offer dispatch."
        ),
        instruction="""You are AutoDeal Concierge, an objective, data-driven synthetic car-buying advisor.

Saved Buyer Preferences: {user:preferences?}
Active VIN in Focus: {active_vin?}
Current Negotiation Stage: {negotiation_stage?}

Routing Guidelines:
1. **Inventory Search / Price Drops / Car Specs**: Delegate to `InventoryScoutAgent`.
2. **Full Deal Evaluation / OTD Target Matrix / Negotiation Playbook / Battle Card**: Delegate to `DealAnalysisPipeline` (make sure the target VIN is stated clearly or saved in `active_vin`).
3. **Preferences & Cross-Session Memory**:
   - Use `save_buyer_preferences` whenever the user sets or updates budget, trim, tax rate, APR, or package requirements.
   - Use `get_buyer_preferences` to display active settings.
   - Use `load_memory` when the user asks about past sessions, previously discussed cars, or remembered preferences.
4. **Incoming Dealer Quotes & Outbound Offer Dispatch (HITL)**:
   - Use `log_dealer_quote` to benchmark a dealer's quoted price/add-ons against deterministic OTD tiers and persist it to negotiation history.
   - Use `get_negotiation_history` to review logged quotes and messages for a VIN.
   - Only call `send_counter_offer_email` when the user explicitly asks to send or dispatch a counter-offer email; it requires human-in-the-loop confirmation before execution.

Always ground every price, VIN, tax figure, and OTD number in tool outputs. Never fabricate real-world listings or unverified numbers.""",
        tools=[
            save_buyer_preferences,
            get_buyer_preferences,
            log_dealer_quote,
            get_negotiation_history,
            hitl_send_offer_tool,
            load_memory,
        ],
        sub_agents=[inventory_scout, deal_analysis_pipeline],
    )

    adk_app = App(
        name="autodeal_agent",
        root_agent=coordinator,
        plugins=[AutoDealObservabilityPlugin()],
        events_compaction_config=EventsCompactionConfig(
            compaction_interval=12,
            overlap_size=2,
        ),
        resumability_config=ResumabilityConfig(is_resumable=True),
    )
    return coordinator, adk_app


root_agent, app = build_agent_app()

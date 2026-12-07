# AutoDeal Concierge Agent (ADK-Python)

A production-structured, multi-agent automotive valuation and negotiation concierge built with **Google Agent Development Kit (ADK)** (`google-adk`).

> **Synthetic Data & Security Notice:** This repository uses **100% synthetic, deterministic vehicle listings, fictional dealerships, and synthetic buyer defaults** (`autodeal_agent/db/seeder.py`). No real-world PII, live scrapers, customer records, internal URLs, or API credentials are stored in this repository.

---

## Problem & Solution

**Problem:** Buying a vehicle across competing dealerships requires reconciling hidden captive-financing rebates, stripping mandatory dealer add-ons, calculating statutory taxes/DMV fees for true Out-The-Door (OTD) totals, tracking inventory aging pressure, and benchmarking counter-offers—a process where generic LLM chat frequently hallucinates math.

**Solution:** **AutoDeal Concierge** separates **deterministic quantitative tools** (with strict Pydantic v2 input/output schemas) from **tiered ADK reasoning agents** that run concurrent due diligence, verify math inside a critique loop, redact PII before memory persistence, and pause for explicit **Human-in-the-Loop (HITL)** approval before dispatching outbound dealer counter-offers.

---

## Multi-Agent Architecture & Model Routing

```mermaid
flowchart TD
    User["Buyer (ADK Web / FastAPI / CLI)"] --> Coord["AutoDealCoordinator (gemini-2.5-flash)<br/>Prefs, Quote Logging, load_memory"]
    Coord -->|"Search / Drops / Specs"| Scout["InventoryScoutAgent (gemini-2.5-flash-lite)<br/>search_inventory, get_vehicle_details, get_recent_price_drops"]
    Coord -->|"Evaluate VIN / Build Playbook"| Pipe["DealAnalysisPipeline (SequentialAgent)"]
    Coord -->|"HITL Gate (require_confirmation=True)"| HITL["send_counter_offer_email<br/>ToolConfirmation Pause & Dispatch"]

    subgraph Pipe["DealAnalysisPipeline (SequentialAgent)"]
        Parallel["ParallelDueDiligence (ParallelAgent)"]
        Parallel --> Val["ValuationAnalystAgent (gemini-2.5-flash-lite)<br/>score_vehicle_deal, calculate_otd_matrix"]
        Parallel --> Mkt["MarketIntelAnalystAgent (gemini-2.5-flash-lite)<br/>analyze_market_intelligence, get_negotiation_history"]
        Parallel --> Loop["StrategyRefinementLoop (LoopAgent, max=2)"]
        subgraph Loop["StrategyRefinementLoop"]
            Strat["NegotiationStrategistAgent (gemini-2.5-pro)<br/>Drafts 3-tier OTD table & counter email"] --> Critic["StrategyCriticAgent (gemini-2.5-pro)<br/>Audits math & comps -> approve_negotiation_strategy (escalate)"]
        end
    end

    Plugin["AutoDealObservabilityPlugin (BasePlugin)<br/>Pre-Execution Intent Logs • OTel Spans • PII Redaction • Guardrails"] -.-> Coord
```

### Strategic Model Routing

| Agent | Model Tier | Rationale |
| :--- | :--- | :--- |
| `InventoryScoutAgent`, `ValuationAnalystAgent`, `MarketIntelAnalystAgent` | `gemini-2.5-flash-lite` (`GEMINI_FAST_MODEL`) | High-speed, low-cost tool dispatch and structured data retrieval over SQLite & deterministic engines. |
| `AutoDealCoordinator` | `gemini-2.5-flash` (`GEMINI_COORDINATOR_MODEL`) | Balanced latency/intelligence for multi-turn intent routing, memory recall, and HITL confirmation flows. |
| `NegotiationStrategistAgent`, `StrategyCriticAgent` | `gemini-2.5-pro` (`GEMINI_REASONING_MODEL`) | Deep reasoning for multi-source synthesis, cross-shop persuasion, and strict mathematical verification. |

---

## Assessment Rubric Alignment

| Criterion | Implementation Highlights |
| :--- | :--- |
| **1. Tool & Interface Design** | 12 typed ADK tools across [`inventory_tools.py`](autodeal_agent/tools/inventory_tools.py), [`valuation_tools.py`](autodeal_agent/tools/valuation_tools.py), and [`negotiation_tools.py`](autodeal_agent/tools/negotiation_tools.py) with explicit Pydantic v2 response models ([`schemas.py`](autodeal_agent/schemas.py)), Google-style docstrings, guided `error_code` recovery, FastAPI REST endpoints, CLI, and an A2A Agent Card at `/.well-known/agent.json`. |
| **2. Context & Memory** | SQLite-backed `DatabaseSessionService` (`sqlite+aiosqlite`), `EventsCompactionConfig` + `ResumabilityConfig(is_resumable=True)` on `App`, typed `ToolContext.state` (`user:preferences`, `active_vin`, `last_search_vins`, `negotiation_stage`), `load_memory`, and PII-redacted `PersistentJsonMemoryService` in [`memory/services.py`](autodeal_agent/memory/services.py). |
| **3. Orchestration & Logic** | Strategic 3-tier model routing across `LlmAgent` Coordinator, `InventoryScoutAgent`, and `DealAnalysisPipeline` (`SequentialAgent` combining `ParallelAgent` due diligence + `LoopAgent` strategist-critic verification), plus an explicit HITL `FunctionTool(..., require_confirmation=True)` + `ToolConfirmation` gate on `send_counter_offer_email`. |
| **4. Observability & Tracing** | `AutoDealObservabilityPlugin` ([`plugin.py`](autodeal_agent/observability/plugin.py)) logging pre-execution `"llm_intent"`, `"planned_tool_actions"`, and `"tool_intent"` events before execution, full-lifecycle OpenTelemetry spans ([`tracing.py`](autodeal_agent/observability/tracing.py)), active `PIIRedactor` ([`redaction.py`](autodeal_agent/observability/redaction.py)) scrubbing emails/phones/SSNs/cards/addresses/secrets across logs & memory, VIN/bounds guardrails, and a 4-case golden `.evalset.json` suite. |
| **5. Infrastructure & CI/CD** | Non-root `Dockerfile`, GitHub Actions CI (`.github/workflows/ci.yml` running `ruff`, `pytest` coverage gate, offline `cli.py inspect`, Docker build, and optional live `AgentEvaluator`), Cloud Run deploy workflow & script, and Vertex AI Agent Engine deployment script (`deploy/vertex_agent_engine.py`). |

---

## Quick Start

### 1. Local Installation

```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

### 2. Offline Inspection & Synthetic Seed (No API Key Required)

```bash
# Reset and seed 40 deterministic synthetic vehicles in SQLite (WAL mode)
python cli.py seed

# Print the full ADK agent hierarchy (including model routing & HITL gates) and OTD report
python cli.py inspect
```

### 3. Run Interactive Chat, ADK Web UI, or FastAPI Server

Set `GOOGLE_API_KEY` in `.env`, then launch any interface:

```bash
# Interactive multi-turn CLI with persistent sessions & PII-redacted cross-session memory
python cli.py chat

# Official ADK Developer Web UI
adk web .

# Production FastAPI server with /healthz, /metrics, and /.well-known/agent.json
uvicorn server:app --host 0.0.0.0 --port 8080
```

---

## Testing & Evaluation

```bash
# Lint & format verification
ruff check .
ruff format --check .

# Unit & integration tests with coverage
pytest -v --cov=autodeal_agent --cov-report=term-missing

# Live ADK trajectory & groundedness evaluation (requires GOOGLE_API_KEY)
adk eval autodeal_agent tests/eval/autodeal.evalset.json --config_file_path tests/eval/test_config.json
```

---

## Cloud Deployment

- **Google Cloud Run:**
  ```bash
  export GCP_PROJECT_ID="your-gcp-project"
  ./deploy/deploy_cloud_run.sh
  ```
- **Vertex AI Agent Engine:**
  ```bash
  export GCP_PROJECT_ID="your-gcp-project"
  export VERTEX_STAGING_BUCKET="gs://your-staging-bucket"
  python deploy/vertex_agent_engine.py
  ```

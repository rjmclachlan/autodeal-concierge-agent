# AutoDeal Concierge Agent (ADK-Python)

A production-structured, multi-agent automotive valuation and negotiation concierge built with **Google Agent Development Kit (ADK)** (`google-adk`).

> **Synthetic Data & Security Notice:** This repository uses **100% synthetic, deterministic vehicle listings, fictional dealerships, and synthetic buyer defaults** (`autodeal_agent/db/seeder.py`). No real-world PII, live scrapers, customer records, internal URLs, or API credentials are stored in this repository.

---

## Problem & Solution

**Problem:** Buying a vehicle across competing dealerships requires reconciling hidden captive-financing rebates, stripping mandatory dealer add-ons, calculating statutory taxes/DMV fees for true Out-The-Door (OTD) totals, tracking inventory aging pressure, and benchmarking counter-offers—a process where generic LLM chat frequently hallucinates math.

**Solution:** **AutoDeal Concierge** separates **deterministic quantitative tools** (exact OTD fee matrices, 0–100 deal scoring, dealer markdown archetype classification, and quote grading) from **coordinated ADK reasoning agents** that run concurrent due diligence, draft tailored negotiation playbooks, and audit their own math before replying.

---

## Multi-Agent Architecture

```mermaid
flowchart TD
    User["Buyer (ADK Web / FastAPI / CLI)"] --> Coord["AutoDealCoordinator (LlmAgent)<br/>Prefs, Quote Logging, load_memory"]
    Coord -->|"Search / Drops / Specs"| Scout["InventoryScoutAgent (LlmAgent)<br/>search_inventory, get_vehicle_details, get_recent_price_drops"]
    Coord -->|"Evaluate VIN / Build Playbook"| Pipe["DealAnalysisPipeline (SequentialAgent)"]

    subgraph Pipe["DealAnalysisPipeline (SequentialAgent)"]
        Parallel["ParallelDueDiligence (ParallelAgent)"]
        Parallel --> Val["ValuationAnalystAgent (LlmAgent)<br/>score_vehicle_deal, calculate_otd_matrix"]
        Parallel --> Mkt["MarketIntelAnalystAgent (LlmAgent)<br/>analyze_market_intelligence, get_negotiation_history"]
        Parallel --> Loop["StrategyRefinementLoop (LoopAgent, max=2)"]
        subgraph Loop["StrategyRefinementLoop"]
            Strat["NegotiationStrategistAgent (LlmAgent)<br/>Drafts 3-tier OTD table & counter email"] --> Critic["StrategyCriticAgent (LlmAgent)<br/>Audits math & comps -> approve_negotiation_strategy (escalate)"]
        end
    end

    Plugin["AutoDealObservabilityPlugin (BasePlugin)<br/>OTel Spans • Input Guardrails • Token/Latency Metrics • Auto-Memory Flush"] -.-> Coord
```

---

## Assessment Rubric Alignment

| Criterion | Implementation Highlights |
| :--- | :--- |
| **1. Tool & Interface Design** | 11 typed ADK tools across [`inventory_tools.py`](autodeal_agent/tools/inventory_tools.py), [`valuation_tools.py`](autodeal_agent/tools/valuation_tools.py), and [`negotiation_tools.py`](autodeal_agent/tools/negotiation_tools.py) with Google-style docstrings, Pydantic v2 validation, deterministic math, structured `error_code` handling, FastAPI REST endpoints, CLI, and an A2A Agent Card at `/.well-known/agent.json`. |
| **2. Context & Memory** | SQLite-backed `DatabaseSessionService` (`sqlite+aiosqlite`), `EventsCompactionConfig` on `App`, typed `ToolContext.state` (`user:preferences`, `active_vin`, `last_search_vins`, `negotiation_stage`), `load_memory` tool, and disk-backed `PersistentJsonMemoryService` in [`memory/services.py`](autodeal_agent/memory/services.py). |
| **3. Orchestration & Logic** | `LlmAgent` Coordinator delegating to `InventoryScoutAgent` and `DealAnalysisPipeline` (`SequentialAgent` combining `ParallelAgent` due diligence with a `LoopAgent` strategist-critic verification loop that exits cleanly via `tool_context.actions.escalate = True`). |
| **4. Observability & Tracing** | `AutoDealObservabilityPlugin` (`BasePlugin`) providing structured JSON lifecycle logs, OpenTelemetry spans (`tracing.py`), thread-safe `/metrics` counters (`metrics.py`), VIN/numeric input guardrails, plus a 4-case golden ADK `.evalset.json` suite (`tests/eval/`). |
| **5. Infrastructure & CI/CD** | Multi-stage non-root `Dockerfile`, GitHub Actions CI (`.github/workflows/ci.yml` running `ruff`, `pytest` coverage gate, offline `cli.py inspect`, Docker build, and optional live `AgentEvaluator`), Cloud Run deploy workflow & script, and Vertex AI Agent Engine deployment script (`deploy/vertex_agent_engine.py`). |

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

# Print the full ADK agent hierarchy and a live deterministic OTD + Deal Score report
python cli.py inspect
```

### 3. Run Interactive Chat, ADK Web UI, or FastAPI Server

Set `GOOGLE_API_KEY` in `.env`, then launch any interface:

```bash
# Interactive multi-turn CLI with persistent sessions & cross-session memory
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

---

## Project Layout

```text
autodeal-concierge-agent/
├── autodeal_agent/
│   ├── __init__.py                 # Exports root_agent & app for ADK CLI/Web/Eval
│   ├── agent.py                    # Coordinator, Scout, Parallel, Sequential & Loop agents
│   ├── config.py                   # Settings & synthetic dealership catalog
│   ├── schemas.py                  # Pydantic v2 domain models
│   ├── db/                         # SQLite WAL schema, connection, seeder & repository
│   ├── domain/                     # Deterministic scoring, OTD matrix & market intelligence
│   ├── memory/                     # DatabaseSessionService & PersistentJsonMemoryService
│   ├── observability/              # OTel tracing, metrics registry & BasePlugin guardrails
│   └── tools/                      # Typed ADK FunctionTools
├── deploy/                         # Cloud Run script & Vertex AI Agent Engine deployer
├── tests/
│   ├── unit/                       # Domain, tool, memory & plugin guardrail tests
│   ├── integration/                # ADK topology, EvalSet schema & FastAPI endpoint tests
│   └── eval/                       # ADK .evalset.json & AgentEvaluator suite
├── cli.py                          # Seed, offline inspect & interactive chat CLI
├── server.py                       # FastAPI server + /health + /metrics + A2A Agent Card
├── Dockerfile
├── Makefile
└── pyproject.toml
```

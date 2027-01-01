# Harness-Probe

**Project ID:** 28_CS_4G_17 · **Institution:** PSIT, Kanpur (AKTU) · **Baseline:** 1.0

> **Status:** documentation stage. No code exists yet. See [Current Project Status](#9-current-project-status).

---

## 1. Project Overview

Small language models (SLMs) succeed or fail at multi-step tool-use tasks partly because of the **harness**, the code around the model that writes prompts and reads its replies. Changing one harness part can help one model and hurt another, and finding out usually means running many expensive multi-turn episodes.

**Research question:** can cheap single-turn **probes**, costing at most 20% of full rollout tokens (ρ ≤ 0.20), predict the direction and size of the change in multi-turn task success (Δ = S_B − S_A) caused by switching one harness mechanism on an SLM?

## 2. How It Works

**Three harness mechanisms**, each with a default state **A** and an alternative state **B**:

| Mechanism | State A | State B |
|---|---|---|
| Schema | Full JSON Schema for each tool | Compact one-line signature |
| Parser | Strict JSON parsing | Limited, documented repairs |
| Decoding | Free generation | Constrained generation (JSON Schema or GBNF grammar) |

**Experiment workflow (planned):**

1. Generate deterministic tasks in four simulated core worlds (plus two external S4 worlds).
2. Run multi-turn **episodes** with 6 SLMs under five configurations (`H0`, `schema_B`, `parser_B`, `decoding_B`, `inter_PB_DB`) to measure the true Δ for 72 units (model × world × mechanism).
3. Run single-turn **probes** (families P1–P6) on the same models.
4. Train predictors that use probe features to predict whether switching to B is worth it, and evaluate them against baselines.

The experiments (EXP-0 to EXP-9) are defined in the Master Specification §15.

## 3. Tech Stack

| Layer | Technology |
|---|---|
| Controller, Panel, CLI | Java 21, Spring Boot 4.2.0, Jackson 3, Thymeleaf + htmx 2.x + SSE, Picocli, Maven |
| Storage | SQLite (run state, response cache), DuckDB (staging), Zstd Parquet (handoff and archives) |
| AI/ML service and analysis | Python 3.12 with `uv`, FastAPI, Pydantic v2, `httpx`, pandas, pyarrow, numpy, scikit-learn, scipy, matplotlib, Plotly |
| Model inference | Pinned `llama.cpp` (`llama-server`) running GGUF models |
| Quality | JUnit 5, AssertJ, ArchUnit, Maven Enforcer, pytest, ruff, mypy; CI on Ubuntu and Windows |

Three local processes: Java controller (`127.0.0.1:9090`), Python service (`127.0.0.1:9100`), `llama-server` (`127.0.0.1:8081`). Details: [`ARCHITECTURE.md`](./docs/Architecture/ARCHITECTURE.md).

## 4. Repository Structure

**This layout is planned, not yet created.** It comes from [`IMPLEMENTATION_MASTER_PLAN.md`](./docs/Implementation/IMPLEMENTATION_MASTER_PLAN.md) §2.1 and is agreed by the team in the first task (R0-A1).

| Path | Purpose |
|---|---|
| `hp-contracts/` | Shared Java records, enums and API types |
| `hp-mech/` | Harness mechanisms shared by rollouts and probes |
| `hp-worlds/` | Simulated worlds, task generator, oracle |
| `hp-engine/` | Runs, episodes, probes, cache, storage, process control |
| `hp-app/` | Control Panel (Tabs 1–6) and CLI |
| `python/src/hp_inference/` | Python HTTP service and the only `llama-server` client |
| `python/src/hp_llmops/` | Model checks: GGUF metadata, SHA-256, VRAM estimate |
| `python/src/hp_analysis/` | Statistics, predictors, analysis outputs |
| `python/src/hp_bfcl/` | Optional BFCL benchmark bridge |
| `contracts/openapi/inference.yaml` | Source of truth for the Java–Python API |
| `contracts/fixtures/` | Shared test fixtures used by Java and Python |
| `configs/` | Models, runtime profiles, prompts, sampling, experiments, worlds |
| `bin/<platform>/llama-server` | Pinned inference server binary |
| `data/` | Runtime data: databases, Parquet, analysis outputs, artifacts, freeze (not committed) |
| `docs/prereg.md` | Pre-registration (written by Week 8) |

## 5. Team & Ownership

| Member | Primary responsibilities |
|---|---|
| **Mohammad Zeeshan** | Python service, LLMOps, statistical analysis and predictors, model registry and benchmarks, Hospital world; project approver |
| **Sachin Pakrashi** | Repository and CI, Java backend and orchestration, storage and cache, process supervision, CLI, experiment files, Smart-Home world |
| **Nikhil Wadhwani** | Harness mechanisms (`hp-mech`), episode loop, world framework, oracle, Files and Calendar worlds, prompts |
| **Namrata Yadav** | Control Panel, run events, probe engine, cost tracking, QA workflow, Inventory and Ledger worlds |

Full ownership table: [`IMPLEMENTATION_MASTER_PLAN.md`](./docs/Implementation/IMPLEMENTATION_MASTER_PLAN.md) §3.

## 6. Getting Started

New here? Read **[`GETTING_STARTED.md`](./docs/GETTING_STARTED.md)** first. It explains which document to open, how the documents relate, and how to begin a task.

## 7. Documentation Guide

| Document | Purpose |
|---|---|
| Master Implementation Specification (PDF) | Research design, experiments, statistics, roadmap |
| [`ARCHITECTURE.md`](./docs/Architecture/ARCHITECTURE.md) | Processes, modules, technology, data flow |
| [`DATA_CONTRACT_REGISTER.md`](./docs/Contracts/DATA_CONTRACT_REGISTER.md) | Index of the data contracts, owners, priorities |
| [`CT-1_SHARED_CONFIGURATION_AND_IDENTIFIERS.md`](./docs/Contracts/CT-1_SHARED_CONFIGURATION_AND_IDENTIFIERS.md) | IDs, enums, provenance, hashes, config files |
| [`CT-2_CORE_EXECUTION.md`](./docs/Contracts/CT-2_CORE_EXECUTION.md) | Worlds, mechanisms, agent loop, oracle |
| [`CT-3_JAVA_PYTHON_AND_MODEL_INFERENCE_APIS.md`](./docs/Contracts/CT-3_JAVA_PYTHON_AND_MODEL_INFERENCE_APIS.md) | Java–Python API and model inference |
| [`CT-4_PROBE_AND_EXPERIMENT_DATA.md`](./docs/Contracts/CT-4_PROBE_AND_EXPERIMENT_DATA.md) | Probe and episode data, storage, cache, merge, freeze |
| [`CT-5_RESULTS_AND_PANEL_INTERFACES.md`](./docs/Contracts/CT-5_RESULTS_AND_PANEL_INTERFACES.md) | Run control, events, analysis outputs, predictor |
| [`IMPLEMENTATION_MASTER_PLAN.md`](./docs/Implementation/IMPLEMENTATION_MASTER_PLAN.md) | Team roadmap: phases, tasks, handoffs, checkpoints |
| [`IMPLEMENTATION_SACHIN.md`](./docs/Implementation/IMPLEMENTATION_SACHIN.md) · [`IMPLEMENTATION_NIKHIL.md`](./docs/Implementation/IMPLEMENTATION_NIKHIL.md) · [`IMPLEMENTATION_ZEESHAN.md`](./docs/Implementation/IMPLEMENTATION_ZEESHAN.md) · [`IMPLEMENTATION_NAMRATA.md`](./docs/Implementation/IMPLEMENTATION_NAMRATA.md) | Individual implementation plans |

Links assume these files sit next to this README. Update them if the team moves the documents into a folder.

## 8. Development Workflow

1. Find your task in your `IMPLEMENTATION_<name>.md`.
2. Read the contract sections it cites. Contracts define every shared interface.
3. Check that the inputs you need are ready, or use the listed stub or fixture.
4. Implement and write the tests named in your plan and the contract.
5. Get a review from a second team member (required for `contracts/`, `hp-mech` and `hp-worlds`). While no teammate can review, the rule in CT-1 §16.2 applies.
6. Integrate at the checkpoint named in the master plan.

Never change a shared interface on your own. After Week 3, contract changes need a written change request, a review, and approval by Zeeshan.

## 9. Current Project Status

**Completed (verified):**

- Master Implementation Specification (Baseline 1.0) and `ARCHITECTURE.md`.
- Data contract register and five data contracts (CT-1 to CT-5), **drafted**. They are frozen after team review at IC-1 (Week 3).
- Implementation master plan, four individual plans, and `GETTING_STARTED.md`.

**Not started:** all code, configuration files, worlds, experiments and data. The project is at **Week 1**.

**Planned checkpoints** (from the master plan):

| Checkpoint | Week | Goal |
|---|---|---|
| IC-0 | 2 | Services start; smoke test passes on mock and real server |
| IC-1 | 3–4 | Contracts, prompts and world specs frozen |
| IC-2 | 8 | World 1 runs end to end; pre-registration committed |
| IC-3 | 16 | All worlds pass oracle tests; compute budget verified |
| IC-4 | 23 | Data collected and frozen |
| Final Defense | 40 | Live demo with an unseen model |

No experiment has been run and no results exist yet.

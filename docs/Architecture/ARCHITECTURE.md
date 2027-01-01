# Harness-Probe System Architecture

**Project ID:** `28 CS_4G_17` | **Baseline:** `1.0 (Locked for Implementation)` | **Institution:** PSIT, Kanpur (AKTU)

---

## 1. System Overview

### 1.1 Project Purpose
Harness-Probe is an experimental research and engineering platform designed to answer a single core question: **Can inexpensive, single-turn diagnostic probes (costing $\le 20\%$ of full rollout tokens, $\rho \le 0.20$) accurately predict the direction and magnitude of multi-turn task-success changes ($\Delta = S_B - S_A$) caused by toggling individual agent harness mechanisms on Small Language Models (SLMs)?**

The system evaluates 3 harness switches (`Schema`, `Parser`, `Decoding`) across 5 configurations (`H0`, `schema_B`, `parser_B`, `decoding_B`, `inter_PB_DB`), 6 primary SLMs (+2 reserves), 4 deterministic core worlds, and 2 external out-of-distribution (S4) worlds—spanning 72 core experimental units and ~12,000+ episodes.

### 1.2 Architecture Goals
* **Zero Skew & Single Ownership:** Multi-turn rollouts and single-turn probes execute through the exact same Java harness mechanism layer (`hp-mech`). Statistical analysis and predictor inference execute exclusively in Python (`hp_analysis`, `POST /v1/predict`).
* **Contract-First Hybrid Execution:** Strict process isolation between Java orchestration, Python AI/ML & LLMOps, and C++ GPU inference (`llama-server`), governed by a versioned OpenAPI 3.1 contract (`contracts/openapi/inference.yaml`).
* **Deterministic Reproducibility:** 100% in-memory deterministic sandbox worlds, deterministic task seeding, content-addressed response caching, mandatory provenance metadata on every record, and SHA-256 frozen Parquet archives (`data-freeze-v1`).
* **Hardware-Agnostic Local-First Operation:** Runs on consumer 6 GB VRAM laptops (`laptop_6gb`) for development and the 2-minute live viva demo, while scaling to Colab 16 GB GPUs (`cloud_colab_16gb`) and lab machines (`lab_32gb`) via `configs/gpu_profiles.yaml`.

### 1.3 High-Level Technical Approach
Harness-Probe is a **single-machine, three-process, contract-first hybrid system**:
1. **Java 21 LTS (`hp.jar`)** is the sole controller, orchestrator, web UI host, CLI host, and process supervisor.
2. **Python 3.12 (`hp-python`)** is a passive local HTTP service owning all HTTP communication with `llama-server`, LLMOps model verification, async batch/analysis jobs, statistical pipelines, and predictor inference.
3. **`llama-server` (C++ `llama.cpp`)** is a single-instance GPU inference daemon executing GGUF models, constrained decoding (`json_schema` / `gbnf`), and token log-probability scoring.

---

## 2. Technology Stack

All dependencies are pinned via Maven `dependencyManagement` + Enforcer (Java), `uv.lock` (Python), `configs/llama_cpp.lock` (native server), and SHA-256 hashes (GGUF weights). GPL-licensed dependencies are banned in distributed artifacts.

| Layer | Technology & Locked Version | Purpose & Rationale |
| :--- | :--- | :--- |
| **Java Runtime** | Java 21 LTS (Eclipse Temurin) | Virtual threads for lightweight concurrent rollout orchestration; JVM heap capped at `-Xmx512m`. |
| **Java Framework** | Spring Boot 4.2.0 | Unified MVC, SSE streaming, configuration, and testing (OSS support through Dec 31, 2027). |
| **JSON & Parsing** | Jackson 3 (`tools.jackson`) | Immutable `JsonMapper.Builder` isolates strict (State A) vs. lenient (State B) parser configurations. |
| **Control Panel UI** | Thymeleaf + htmx 2.x + SSE | Server-rendered HTML with live partial updates and progress streaming; zero Node/npm build chain. |
| **CLI & Build** | Picocli 4.7.x, Maven 3.9.x, Enforcer, ArchUnit | Scriptable CLI sharing `hp-engine` services; Enforcer pins deps & bans GPL; ArchUnit enforces layering. |
| **Storage (Java)** | SQLite JDBC, DuckDB 2.0.1 LTS (`duckdb_jdbc`) | SQLite for transactional run state & response cache; DuckDB for immediate analytical staging, Parquet export, and UI Parquet queries. |
| **Python Runtime** | Python 3.12 + `uv` (`uv.lock`) | Deterministic environment management and fast dependency resolution. |
| **Python Service** | FastAPI, Uvicorn, Pydantic v2, `httpx` | Typed JSON contracts, automatic OpenAPI 3.1 generation for CI drift checks, async HTTP client to `llama-server`. |
| **Data, ML & Plots** | `pandas`, `pyarrow`, `numpy`, `scikit-learn`, `scipy`, `matplotlib`, `Plotly` | Parquet I/O, Ridge/Logistic predictors, 10,000-draw two-stage cluster bootstrap, static paper figures, interactive dashboards. |
| **Inference Server** | Pinned `llama.cpp` (`llama-server`, CUDA) | Exact release tag locked in `configs/llama_cpp.lock` after Week-2 smoke and P5 feasibility tests. |
| **Quality & CI** | JUnit 5, AssertJ, `pytest`, `ruff`, `mypy` | Automated CI verification on Ubuntu and Windows (< 60 s on CPU). |

---

## 3. System Architecture

### 3.1 Process Topology & Boundaries
Only **one** `hp.jar` controller process runs at a time (either the Web Control Panel via `hp panel` or a Picocli CLI command; they are mutually exclusive to prevent local GPU and port contention). Java manages **one** `hp-python` process and **one** `llama-server` instance at a time.

| Process | Runtime & Bind Address | Lifecycle Owner | Core Responsibilities |
| :--- | :--- | :--- | :--- |
| **Controller & Panel** (`hp.jar`) | Java 21 LTS `127.0.0.1:9090` | User (CLI or Panel, mutually exclusive) | Web Control Panel (Tabs 1–6), Picocli CLI, experiment orchestration, task generation, sandbox worlds & oracle, shared harness mechanisms (`hp-mech`), rollout loop, probe engine, SQLite control/cache DB, DuckDB staging/export/query, process supervision. |
| **AI/ML & LLMOps Service** (`hp-python`) | Python 3.12 `127.0.0.1:9100` | Java (`PythonServiceSupervisor`) | Sole HTTP client to `llama-server`, GGUF metadata & SHA-256 verification, VRAM estimation, chat-template checks, P5 token-ID scoring, async job runner (`generate_batch`, `analysis`, `model_verify`, `model_smoke`, `bfcl_pilot`), probe feature aggregation, statistical pipeline, predictor training/inference, charts & dashboards. |
| **Model Daemon** (`llama-server`) | C++ (`llama.cpp`) `127.0.0.1:8081` | Java (`LlamaServerManager`) | Single active GGUF model loaded onto the GPU; executes chat completions, enforces JSON Schema / GBNF decoding constraints, and performs token log-probability scoring. |

### 3.2 Engineering Ownership
Changes to `contracts/`, `hp-mech`, and `hp-worlds` require peer review from a second team member. While no teammate can review, the rule in CT-1 §16.2 applies.

| Workstream | Owner | Owned Modules & Subsystems | Peer Review Role |
| :--- | :--- | :--- | :--- |
| **WS1: Frontend & Probes** | Namrata Yadav | `hp-app` Web Control Panel (Tabs 1–6), `RunEventBus`, `ProbeEngine` (`PrefixExtractor`, `CostRatioTracker`), Core Worlds 3–4 (`InventoryEnv`, `LedgerEnv`), blind human QA rating UI. | Worlds 1–2, `hp-mech` |
| **WS2: Java Backend** | Sachin Pakrashi | Repo & CI, `hp-contracts`, `hp-engine` (`RunService`, `RolloutBatchRunner`, `CacheService`, `ParquetStorageService`, supervisors, `InferenceClient`, `ScriptedInferenceStub`), Picocli CLI (`hp merge`, `hp freeze`, `hp validate`), `OodSmartHomeEnv`. | `contracts/`, `OodHospitalEnv`, Python API |
| **WS3: Agent Harness & Worlds** | Nikhil Wadhwani | `hp-mech` (`PromptAssembler`, `SchemaRenderer`, `RoleFoldAdapter`, `OutputParser`, `GrammarCompiler`, `GbnfEmitter`), `EpisodeRunner`, `StateOracle`, `TaskGenerator`, Core Worlds 1–2 (`FilesEnv`, `CalendarEnv`), system prompt & parser specs. | Worlds 3–4, `hp-engine` |
| **WS4: LLMOps & AI/ML** | Mohammad Zeeshan | Architecture & spec ownership, `hp-python` (`hp_inference`, `hp_llmops`, `hp_analysis`, `hp_bfcl`), `MockLlamaServer`, `P5ScoringTest`, model registry & GPU benchmarking, statistical pipeline & predictor artifacts, `OodHospitalEnv`. | `contracts/`, `hp-mech`, `OodSmartHomeEnv` |

---

## 4. Component Interactions

### 4.1 Java–Python HTTP Contract
* **Transport:** Plain HTTP/1.1 + UTF-8 JSON on `http://127.0.0.1:9100`.
* **Direction:** Strictly Java $\rightarrow$ Python. Python never initiates connections to Java.
* **Authentication & Tracing:** Every request carries:
  * `Authorization: Bearer <token>` (cryptographic token generated per Java launch and injected into `hp-python` via `HP_API_TOKEN`).
  * `X-HP-Contract: 1`
  * Java-generated `request_id` (UUID), echoed in all responses and logs.
* **Conventions:** All JSON keys use `snake_case`; all timestamps use ISO-8601 UTC. `contracts/openapi/inference.yaml` is the single source of truth; CI fails on FastAPI OpenAPI drift.

| Endpoint | Mode | Caller & Purpose |
| :--- | :--- | :--- |
| `GET /v1/health`, `GET /v1/runtime/status` | Sync | `PythonServiceSupervisor` (5 s health poll) & Tab 1 telemetry (liveness, contract version, attached server, busy slots, tokens/sec, GPU memory). |
| `POST /v1/runtime/attach`, `POST /v1/runtime/detach` | Sync | `LlamaServerManager` verifies running `llama-server` build/flags and retrieves `server_fingerprint` (`409` on mismatch). |
| `POST /v1/generate` | Sync | `EpisodeRunner` executes one multi-turn model call with constraint (`none`, `json_schema`, or `gbnf`) and sampling config. |
| `POST /v1/score` | Sync | `ProbeEngine` executes token-ID log-probability scoring for Probe P5 (active only if Week-2 `P5ScoringTest` passes). |
| `POST /v1/jobs`, `GET /v1/jobs/{id}`, `/events`, `/result`, `/cancel` | Async / SSE | `ProbeEngine` (`generate_batch`), Tab 5 (`analysis`), Tab 1/6 (`model_verify`, `model_smoke`), and optional `bfcl_pilot`. |
| `POST /v1/features/unit`, `POST /v1/predict`, `GET /v1/artifacts` | Sync | Tab 6 live pre-screener aggregates raw probe items into unit features and runs trained predictor inference. |
| `POST /v1/bfcl/{reset, step, state, evaluate}` | Sync | Optional remote `SandboxEnv` bridge for BFCL Multi-Turn tasks (EXP-8). |

### 4.2 Error Mapping & Retry Policy
Non-2xx responses return `{"request_id", "error": {"code", "message", "retryable", "details"}}`.
* **Never Retried by Java:** `BAD_REQUEST` (400), `ATTACH_MISMATCH` (409), `CONTEXT_OVERFLOW` (422), `CONSTRAINT_REJECTED` (422).
* **Retried with Exponential Backoff (1 s / 4 s / 16 s):** `BUSY` (429), `SERVER_UNREACHABLE` (503), `TIMEOUT` (504).

### 4.3 Process Supervision & `llama-server` Lifecycle
* **`PythonServiceSupervisor`:** Launches `python -m hp_inference --port 9100 --data-dir <path>` inside the locked `uv` environment with `HP_API_TOKEN`. Polls `GET /v1/health` every 5 s; 3 consecutive misses trigger a restart and `llama-server` re-attachment.
* **`LlamaServerManager` (Single-Instance):**
  1. Verifies `bin/<platform>/llama-server --version` against `configs/llama_cpp.lock` (refuses to start on mismatch).
  2. Stops any currently running `llama-server` before loading a different model.
  3. Launches `llama-server` on `127.0.0.1:8081` with flags from `configs/gpu_profiles.yaml`.
  4. Calls `POST /v1/runtime/attach` so Python validates the server and returns `server_fingerprint`.
  5. On crash, restarts up to 3 times with exponential backoff; exhausting retries pauses the run and marks it `FAILED_INFRA` (infrastructure failures are never scored as model failures).

### 4.4 Control Panel & SSE Streaming
* Binds strictly to `http://127.0.0.1:9090` with CSRF and `Host`-header protections.
* `RunEventBus` streams live rollout progress, slot usage, tokens/sec, cache hit rate, and ETA to Tab 2 via SSE.
* Tab 5 proxies Python async analysis job SSE logs (`/v1/jobs/{id}/events`) to the browser.
* Tabs 3, 4, and 5 query Parquet datasets (`episode_turns.parquet`, `probes.parquet`, `units.parquet`) directly from Java via DuckDB JDBC (`ParquetStorageService`).

---

## 5. End-to-End Data Flow

1. **Experiment Initiation:** User starts an experiment (`EXP-0` to `EXP-9`) via Tab 2 or Picocli CLI (`hp run EXP-<n>`). `RunService` validates the YAML spec (`configs/experiments/EXP-<n>.yaml`), creates a run record in SQLite (`data/hp_control.db`) in state `CREATED` $\rightarrow$ `QUEUED` $\rightarrow$ `RUNNING`, and ensures `hp-python` and `llama-server` are healthy and attached.
2. **Task & Prefix Preparation:** `TaskGenerator` deterministically generates tasks using `task_seed = base(split) + 100 * world_index + task_index` (`calib=1000`, `probe=2000`, `eval=3000`, `s4=4000`). For probes, `PrefixExtractor` slices 60 gold-trajectory prefixes per world (20 early, 25 middle, 15 completion) from the disjoint probe split.
3. **Multi-Turn Rollout Execution (`RolloutBatchRunner` + `EpisodeRunner`):**
   * Virtual threads bound in-flight requests to the active GPU profile's `slots` count.
   * For each turn, `PromptAssembler` (with `SchemaRenderer` and `RoleFoldAdapter`) builds the prompt; `GrammarCompiler` emits the constraint (`none`, `json_schema`, or `gbnf`).
   * `CacheService` checks SQLite (`data/hp_control.db`) using a SHA-256 content-addressed key (`model_id`, model SHA-256, post-fold messages, constraint hash, sampling params, `replicate_id`, `server_fingerprint`).
   * On cache miss, `InferenceClient` calls `POST /v1/generate` synchronously; Python forwards to `llama-server` via `httpx` and returns raw text, `finish_reason`, token counts, timings, and `server_fingerprint`.
   * `OutputParser` parses the raw reply (strict State A or lenient State B). Valid tool calls execute in-memory against `SandboxEnv`; loop rules R1–R8 govern step limits (8 steps/user turn), consecutive parse failures (2 $\rightarrow$ `format_budget`), and truncation (`finish_reason=length` $\rightarrow$ parse failure).
   * At episode end, `StateOracle` evaluates target fields, protected records (side effects), and proper termination.
4. **Single-Turn Probe Execution (`ProbeEngine`):**
   * Uses the exact same `hp-mech` layer to assemble prompts and constraints for P1–P6.
   * Submits probe batches asynchronously to Python via `POST /v1/jobs` (`generate_batch`), or `POST /v1/score` for P5 log-probs, and tracks token cost ratio ($\rho$) via `CostRatioTracker`.
5. **Immediate Persistence & Parquet Export:**
   * Completed episodes, turns, and probes are written immediately to DuckDB (`data/hp.duckdb`) per episode/probe for crash recovery without duplicate rows; SQLite (`data/hp_control.db`) maintains run state and the response cache.
   * On run checkpoint, pause, or completion, `ParquetStorageService` exports Zstd-compressed Parquet archives (`episodes.parquet`, `episode_turns.parquet`, `probes.parquet`) to `data/parquet/` with a SHA-256 `manifest.json`.
   * Multi-machine shards (laptop, Colab, Lab) are merged via `hp merge` (verifying SHA-256 checksums and `comparability_key` equality) and frozen at Week 23 via `hp freeze` (`data/freeze/MANIFEST.json`, tag `data-freeze-v1`).
6. **Statistical Analysis & Reporting:**
   * Java triggers a Python `analysis` job (`POST /v1/jobs`). `hp_analysis` runs in an isolated subprocess with fixed seed `20261102`, reading exclusively from `data/parquet/`.
   * Computes $\Delta(u) = S_B(u) - S_A(u)$, noise floor $\tau$, reliability CIs, decision regret, baselines B0–B5, predictors M1–M3, and 10,000-draw two-stage cluster bootstrap across splits S0–S4.
   * Writes atomically (temp dir $\rightarrow$ atomic rename) to `data/analysis/<analysis_id>/` (including `units.parquet`, `analysis_manifest.json`, static figures, and Plotly dashboards) and `data/artifacts/<id>/predictor_artifact.json`.
   * The Control Panel reads `units.parquet`, `probes.parquet`, and `episode_turns.parquet` directly via DuckDB JDBC for Tabs 3–5, and calls `/v1/features/unit` + `/v1/predict` for the Tab 6 2-minute live pre-screener.

---

## 6. Module Breakdown

### 6.1 Java Modules (`hp.jar`)
Dependencies flow strictly downward: `hp-app` $\rightarrow$ `hp-engine` $\rightarrow$ (`hp-mech`, `hp-worlds`) $\rightarrow$ `hp-contracts`. ArchUnit enforces zero Spring dependencies in `hp-mech` and `hp-worlds`.

| Module | Package(s) | Responsibilities | Inputs / Outputs | Dependencies |
| :--- | :--- | :--- | :--- | :--- |
| **`hp-contracts`** | `edu.hp.contracts` | Immutable Java records (`Task`, `MechanismConfig`, `EpisodeLogRecord`, `ProbeRecord`, `UnitRow`, `GoldStep`, `ToolDef`, `ParamDef`, `ToolObs`, `OracleResult`), `SandboxEnv` interface, OpenAPI-mirrored DTOs. | Shared domain & wire types across all Java modules. | None (leaf module) |
| **`hp-mech`** | `edu.hp.mech` | `PromptAssembler`, `SchemaRenderer` (Schema A/B), `RoleFoldAdapter` (Gemma system-role folding), `OutputParser` (Jackson 3 strict/lenient), `GrammarCompiler`, `GbnfEmitter`. | **In:** `ToolDef`, conversation history, `MechanismConfig`, raw model text.<br>**Out:** Post-fold messages, JSON Schema/GBNF constraints, parsed actions. | `hp-contracts`, Jackson 3 |
| **`hp-worlds`** | `edu.hp.worlds`, `edu.hp.gen`, `edu.hp.bench.ood` | Deterministic in-memory sandboxes (`FilesEnv`, `CalendarEnv`, `InventoryEnv`, `LedgerEnv`, `OodHospitalEnv`, `OodSmartHomeEnv`), `TaskGenerator`, `StateOracle`. | **In:** World YAML specs, `task_seed`, tool calls.<br>**Out:** Generated `Task` sets, `ToolObs`, `OracleResult`. | `hp-contracts` |
| **`hp-engine`** | `edu.hp.rollout`, `probe`, `cache`, `store`, `runtime`, `client` | `RunService`, `RolloutBatchRunner`, `EpisodeRunner`, `ProbeEngine`, `PrefixExtractor`, `CostRatioTracker`, `CacheService` (SQLite), `ParquetStorageService` (DuckDB), `PythonServiceSupervisor`, `LlamaServerManager`, `InferenceClient`, `ScriptedInferenceStub`. | **In:** Experiment YAMLs, CLI/Panel commands.<br>**Out:** HTTP calls to `hp-python`, SQLite state/cache, DuckDB staging, Parquet archives, SSE events. | `hp-mech`, `hp-worlds`, `hp-contracts`, SQLite JDBC, DuckDB JDBC |
| **`hp-app`** | `edu.hp.web`, `edu.hp.cli` | Spring Boot startup, Thymeleaf + htmx controllers (Tabs 1–6), `RunEventBus` (SSE), Picocli CLI (`hp services`, `smoke`, `generate`, `calibrate`, `rollout`, `probe`, `analyze`, `run`, `validate`, `merge`, `freeze`, `panel`). | **In:** Browser HTTP requests or CLI arguments.<br>**Out:** Rendered HTML/SSE streams or CLI exit codes (`0`–`5`). | `hp-engine`, Spring Boot 4.2.0, Picocli |

### 6.2 Python Packages (`hp-python` under `python/src/`)

| Package | Responsibilities | Inputs / Outputs | Dependencies |
| :--- | :--- | :--- | :--- |
| **`hp_inference`** | FastAPI routers, Pydantic v2 schemas, `llama_client.py` (sole HTTP client to `llama-server`), async job runner (`generate_batch`, `analysis`, `model_verify`, `model_smoke`, `bfcl_pilot`), SSE job event streaming. | **In:** Authenticated HTTP/JSON from Java.<br>**Out:** Raw generations, log-probs, job manifests, SSE logs. | FastAPI, Uvicorn, Pydantic v2, `httpx` |
| **`hp_llmops`** | GGUF metadata reader (`n_layers`, `n_kv_heads`, `head_dim`, `n_ctx_train`, chat template), SHA-256 verifier, VRAM estimator (`vram.py`), system-role template checker, readiness smoke runner. | **In:** GGUF file paths, `gpu_profiles.yaml`.<br>**Out:** Verification reports, VRAM estimates, readiness status. | Python stdlib, `hp_inference` |
| **`hp_analysis`** | Subprocess-isolated statistical pipeline (seed `20261102`): feature aggregation, $\Delta$ & $\tau$ calculation, 10,000-draw two-stage bootstrap, baselines B0–B5, predictors M1–M3, S0–S4 CV, cost ratio $\rho$, `power_sim.py`, figures & Plotly dashboards. | **In:** `data/parquet/*.parquet`.<br>**Out:** `data/analysis/<analysis_id>/` (`units.parquet`, `analysis_manifest.json`, plots), `data/artifacts/<id>/predictor_artifact.json`. | `pandas`, `pyarrow`, `numpy`, `scikit-learn`, `scipy`, `matplotlib`, `Plotly` |
| **`hp_bfcl`** | Optional remote `SandboxEnv` bridge for BFCL Multi-Turn tasks (EXP-8). | **In:** `POST /v1/bfcl/{reset, step, state, evaluate}`.<br>**Out:** Tool observations, state snapshots, evaluation verdicts. | FastAPI, BFCL runtime |

---

## 7. Architecture Diagram

```mermaid
flowchart TB
    User([User: Browser or Terminal])

    subgraph JavaProc["Java 21 Controller — hp.jar (127.0.0.1:9090, -Xmx512m)<br/>Mutually Exclusive: hp panel OR Picocli CLI"]
        subgraph AppLayer["hp-app"]
            WebUI["Control Panel Tabs 1–6<br/>(Thymeleaf + htmx + SSE)"]
            CLI["Picocli CLI<br/>(hp run / rollout / probe / merge / freeze)"]
            EventBus["RunEventBus (SSE)"]
        end

        subgraph EngineLayer["hp-engine"]
            RunSvc["RunService"]
            Rollout["RolloutBatchRunner (Virtual Threads)<br/>+ EpisodeRunner"]
            ProbeEng["ProbeEngine<br/>(PrefixExtractor + CostRatioTracker)"]
            CacheSvc["CacheService"]
            ParquetSvc["ParquetStorageService"]
            InfClient["InferenceClient"]
            PySup["PythonServiceSupervisor"]
            LlamaMgr["LlamaServerManager<br/>(Single-Instance)"]
        end

        subgraph CoreLayer["Zero-Spring Domain Modules"]
            Mech["hp-mech<br/>PromptAssembler, SchemaRenderer,<br/>RoleFoldAdapter, OutputParser,<br/>GrammarCompiler, GbnfEmitter"]
            Worlds["hp-worlds<br/>4 Core + 2 S4 SandboxEnv,<br/>TaskGenerator, StateOracle"]
            Contracts["hp-contracts<br/>Immutable Records & DTOs"]
        end
    end

    subgraph Storage["Local Storage (data/)"]
        SQLite[("SQLite<br/>hp_control.db<br/>(Run State & Cache)")]
        DuckDB[("DuckDB 2.0.1 LTS<br/>hp.duckdb<br/>(Immediate Staging)")]
        Parquet[("Parquet Archives<br/>data/parquet/<br/>+ manifest.json")]
        AnalysisOut[("Analysis & Artifacts<br/>data/analysis/ &<br/>data/artifacts/")]
    end

    subgraph PyProc["Python 3.12 Service — hp-python (127.0.0.1:9100)"]
        FastAPI["hp_inference<br/>FastAPI + Async Job Runner"]
        LLMOps["hp_llmops<br/>GGUF / SHA-256 / VRAM"]
        Analysis["hp_analysis<br/>(Subprocess-Isolated Stats & ML)"]
        BFCL["hp_bfcl<br/>(Optional S4 Bridge)"]
        LlamaClient["llama_client.py (httpx)"]
    end

    subgraph CppProc["C++ Model Daemon — llama-server (127.0.0.1:8081)"]
        LlamaServer["llama-server (CUDA)<br/>Single Active GGUF Model"]
    end

    User --> WebUI
    User --> CLI
    WebUI <--> EventBus
    WebUI --> RunSvc
    CLI --> RunSvc
    WebUI -- "Query Parquet (DuckDB JDBC)" --> ParquetSvc

    RunSvc --> Rollout
    RunSvc --> ProbeEng
    Rollout --> Mech
    ProbeEng --> Mech
    Rollout --> Worlds
    ProbeEng --> Worlds
    Mech --> Contracts
    Worlds --> Contracts

    Rollout --> CacheSvc
    ProbeEng --> CacheSvc
    CacheSvc --> SQLite
    RunSvc --> SQLite

    Rollout -- "Immediate Write" --> ParquetSvc
    ProbeEng -- "Immediate Write" --> ParquetSvc
    ParquetSvc <--> DuckDB
    ParquetSvc -- "Export Zstd Parquet" --> Parquet
    ParquetSvc -- "Read units/turns/probes" --> Parquet
    ParquetSvc -- "Read units.parquet" --> AnalysisOut

    Rollout -- "Sync POST /v1/generate" --> InfClient
    ProbeEng -- "Async POST /v1/jobs (generate_batch)<br/>& Sync POST /v1/score" --> InfClient
    InfClient -- "HTTP/1.1 + JSON<br/>Bearer Token + X-HP-Contract: 1" --> FastAPI

    PySup -. "Spawn & 5s /v1/health" .-> FastAPI
    LlamaMgr -. "Spawn / Stop / Lock Check" .-> LlamaServer
    LlamaMgr -- "POST /v1/runtime/attach" --> InfClient

    FastAPI --> LLMOps
    FastAPI --> Analysis
    FastAPI --> BFCL
    FastAPI --> LlamaClient
    LlamaClient -- "HTTP (Chat / Grammar / LogProbs)" --> LlamaServer

    Analysis -- "Read Only" --> Parquet
    Analysis -- "Atomic Write" --> AnalysisOut
```

---

## 8. Execution Flow Diagram

```mermaid
flowchart TD
    Start([Start Experiment: Tab 2 or hp run EXP-n]) --> InitRun["RunService: Validate YAML &<br/>Create Run in SQLite (CREATED → RUNNING)"]
    InitRun --> Supervise["PythonServiceSupervisor & LlamaServerManager:<br/>Verify llama_cpp.lock, Start Single llama-server,<br/>POST /v1/runtime/attach → server_fingerprint"]
    Supervise --> GenTasks["TaskGenerator: Deterministic Seeded Tasks<br/>(calib / probe / eval / s4)"]

    GenTasks --> Branch{Execution Mode?}

    %% Multi-Turn Rollout Branch
    Branch -- "Multi-Turn Rollouts<br/>(EXP-1..4, 6..8)" --> Batch["RolloutBatchRunner (Virtual Threads)<br/>Bounded to GPU Profile Slots"]
    Batch --> BuildPrompt["hp-mech: PromptAssembler + SchemaRenderer<br/>+ RoleFoldAdapter + GrammarCompiler"]
    BuildPrompt --> CacheCheck{"SQLite Cache Hit?<br/>(SHA-256 Content Key)"}
    CacheCheck -- "Yes" --> Parse["hp-mech: OutputParser (State A or B)"]
    CacheCheck -- "No" --> SyncGen["Java → Python: Sync POST /v1/generate<br/>Python → llama-server"]
    SyncGen --> RetryCheck{"Retryable HTTP Error?<br/>(429 / 503 / 504)"}
    RetryCheck -- "Yes (1s/4s/16s)" --> SyncGen
    RetryCheck -- "Exhausted / Crash (3x)" --> InfraFail["Pause Run → FAILED_INFRA<br/>(Never Scored as Model Failure)"]
    RetryCheck -- "200 OK" --> StoreCache["Save to SQLite Cache"] --> Parse
    Parse --> LoopRule{"Parsed Tool Call,<br/>Final, or Format Error?"}
    LoopRule -- "Tool Call" --> ExecTool["SandboxEnv: Execute Tool<br/>(Reset Consecutive Error Counter)"] --> StepCheck{"8 calls in this<br/>user turn?"}
    StepCheck -- "No" --> BuildPrompt
    StepCheck -- "Yes (step_limit)" --> Oracle["StateOracle: Grade Targets,<br/>Protected Records & Termination"]
    LoopRule -- "Format Error / Length" --> ErrBudget{"2 Consecutive<br/>Parse Failures?"}
    ErrBudget -- "No" --> StepCheck
    ErrBudget -- "Yes (format_budget)" --> Oracle
    LoopRule -- "Final Action" --> Oracle
    Oracle --> WriteDuck1["Immediate Write Episode & Turns<br/>to DuckDB (hp.duckdb)"]

    %% Single-Turn Probe Branch
    Branch -- "Single-Turn Probes<br/>(EXP-5, Tab 6)" --> Prefixes["PrefixExtractor: Slice 60 Gold Prefixes<br/>(20 Early, 25 Middle, 15 Completion)"]
    Prefixes --> ProbeMech["hp-mech: Assemble Prompts & Constraints"]
    ProbeMech --> AsyncBatch["Java → Python: Async POST /v1/jobs (generate_batch)<br/>& Sync POST /v1/score (P5 if enabled)"]
    AsyncBatch --> WriteDuck2["Immediate Write Probe Records<br/>to DuckDB (hp.duckdb)"]

    %% Export & Analysis
    WriteDuck1 --> Export["ParquetStorageService: Export Zstd Parquet<br/>(episodes, episode_turns, probes) + manifest.json"]
    WriteDuck2 --> Export
    Export --> MarkDone["RunService: Update SQLite Run State → COMPLETED"]
    MarkDone --> TriggerAnalysis["Trigger Python Async Job: analysis (POST /v1/jobs)"]
    TriggerAnalysis --> Subproc["hp_analysis (Isolated Subprocess, Seed 20261102):<br/>Read Parquet → Δ, τ, Bootstrap, B0–B5, M1–M3, ρ"]
    Subproc --> AtomicWrite["Atomic Rename → data/analysis/analysis_id/<br/>(units.parquet, plots) & predictor_artifact.json"]
    AtomicWrite --> Dashboard["Control Panel (Tabs 3–6):<br/>DuckDB JDBC Parquet Queries + /v1/predict Live Demo"]
```

---

## 9. Architectural Constraints

1. **Zero Skew & Single Ownership:** Both multi-turn rollouts and single-turn probes MUST invoke `hp-mech` (`PromptAssembler.build()` parity verified byte-for-byte by `PromptParityTest`). All statistics and predictor inference MUST run in Python; Java never re-implements statistical or prediction logic.
2. **Strict Process & Network Isolation:**
   * All processes bind strictly to `127.0.0.1` (`9090`, `9100`, `8081`).
   * Java NEVER calls `llama-server` directly. Python NEVER initiates connections to Java.
   * Only one `hp.jar` controller process (CLI or Web Panel) and one `llama-server` instance may run at a time.
3. **Module Layering (ArchUnit Enforced):** Dependencies flow strictly downward (`hp-app` $\rightarrow$ `hp-engine` $\rightarrow$ `hp-mech` / `hp-worlds` $\rightarrow$ `hp-contracts`). `hp-mech` and `hp-worlds` MUST have zero Spring dependencies.
4. **Protocol & Constraint Rules:**
   * Uniform JSON tool-call protocol inside standard chat messages; model-specific native tool templates are never used.
   * `POST /v1/generate` MUST reject requests specifying both `json_schema` and `gbnf` with HTTP `400`.
   * Parser B MUST keep brace balancing OFF and NEVER use fuzzy tool-name matching.
   * Infrastructure failures (`FAILED_INFRA`) are never scored as model failures.
5. **Reproducibility & Comparability:**
   * All configurations for a given model MUST execute on the same `comparability_key` so $\Delta = S_B - S_A$ is strictly paired.
   * Replicates 0 and 1 never share SQLite cache entries (`replicate_id` is part of the SHA-256 cache key).
   * Mandatory provenance columns (the 15 columns of CT-1 §6.1: `llama_cpp_build`, `server_fingerprint`, `comparability_key`, `ctx_per_slot`, `slots`, `cache_type_k`, `cache_type_v`, `machine_id`, `git_commit`, `contract_version`, `created_at`, `prompts_sha256`, `execution_mode`, `hardware_profile`, `runtime_profile`) are required on every episode and probe row.
6. **Resource & Licensing Limits:** JVM heap is capped at `-Xmx512m`. No GPL-licensed dependencies are permitted in distributed artifacts (enforced by Maven Enforcer).

---

## 10. External Dependencies & Integration Points

| Integration Point | Type | Description & Contract |
| :--- | :--- | :--- |
| **`llama.cpp` (`llama-server`)** | Local Native Binary (CUDA) | Pinned release tag in `configs/llama_cpp.lock`. Managed by `LlamaServerManager` on `127.0.0.1:8081`; accessed exclusively by Python's `llama_client.py` over HTTP. |
| **GGUF Model Weights** | Local Filesystem Artifacts | 6 primary SLMs + 2 reserves across $\ge 4$ families (Qwen, Llama, Gemma, SmolLM/Phi), verified via SHA-256 hashes and GGUF header inspection in `hp_llmops`. |
| **Hardware Profiles** | Configuration (`configs/gpu_profiles.yaml`) | Selects `laptop_6gb` (RTX 3050 6 GB, 2 slots $\times$ 4,096 ctx), `cloud_colab_16gb` (T4 16 GB, 4 slots $\times$ 4,096 ctx), `lab_32gb`, or the `cpu_smoke` runtime profile on hardware `cpu`. `mock` is an `execution_mode`, not a profile (CT-1 §12). |
| **Multi-Machine Shard Merge** | Offline File Transfer + CLI (`hp merge`) | Combines Parquet shards generated on laptops, Google Colab, and Lab PCs; verifies SHA-256 manifests and `comparability_key` equality, aborting on conflicts. |
| **BFCL Multi-Turn (Optional)** | Python Bridge (`hp_bfcl`) | Optional external S4 benchmark (EXP-8) exposed to Java via `POST /v1/bfcl/{reset, step, state, evaluate}` implementing `SandboxEnv`. First item on the contingency cut list. |
| **CI / Verification Doubles** | Dev/Test Only | `MockLlamaServer` (Python) and `ScriptedInferenceStub` (Java) enable < 60 s CPU CI runs on Ubuntu and Windows and Week-6 mathematical proofs. |

---

## 11. Architectural Decisions & Assumptions

### 11.1 Established Decisions (From Baseline 1.0 Specification)
* **Three-Process Local Hybrid:** Java 21 controller (`9090`), Python 3.12 passive HTTP service (`9100`), C++ `llama-server` (`8081`).
* **Contract-First OpenAPI 3.1:** `contracts/openapi/inference.yaml` is authoritative; CI enforces zero schema drift.
* **Subprocess-Isolated Analysis:** `hp_analysis` runs in a separate subprocess and writes via temp directory + atomic rename so cancelled jobs never leave partial files.
* **Storage Split:** SQLite (`hp_control.db`) for transactional run state & cache; DuckDB 2.0.1 LTS (`hp.duckdb`) for analytical staging and Parquet export; Parquet (`data/parquet/`) as the sole Java $\rightarrow$ Python data handoff.

### 11.2 Confirmed Architectural Clarifications
1. **Single-Instance `llama-server`:** `LlamaServerManager` runs strictly one `llama-server` process at a time on `127.0.0.1:8081`, stopping the active instance before loading a different model.
2. **Mutually Exclusive CLI & Web Panel:** Only one `hp.jar` controller process runs at a time (either `hp panel` or a Picocli CLI command) to prevent local GPU and port contention.
3. **Probe Batching via `generate_batch`:** Python's async `generate_batch` job (`POST /v1/jobs`) is used specifically for single-turn probe batches (`ProbeEngine`), while multi-turn rollouts always call synchronous `POST /v1/generate` per turn.
4. **Immediate DuckDB Persistence:** Completed episodes, turns, and probes are written immediately to DuckDB (`data/hp.duckdb`) per episode/probe for crash recovery; SQLite (`data/hp_control.db`) holds only run metadata/state and the response cache; DuckDB exports Zstd Parquet on flush/pause/completion.
5. **Direct DuckDB UI Reads:** The Java Control Panel (Tabs 3, 4, and 5) queries Parquet datasets (`episode_turns.parquet`, `probes.parquet`, `units.parquet`) directly via DuckDB JDBC (`ParquetStorageService`).

### 11.3 Documented Assumptions
* **Virtual-Thread Concurrency Bound:** `RolloutBatchRunner` bounds in-flight inference calls to match the active GPU profile's `slots` count.
* **Per-Launch Token Rotation:** `HP_API_TOKEN` is freshly generated on every `hp.jar` launch, passed to `hp-python` via environment variable, and rotated on controller restart.
* **Test Doubles Excluded from Production:** `MockLlamaServer` and `ScriptedInferenceStub` are strictly CI/offline verification doubles and are never enabled during data collection.

---

## 12. Remaining Open Issues

None at the architecture level. The interface-level open items were decided on 2027-01-02 ([DECISIONS.md](../DECISIONS.md)). They are tracked in the open-items sections of CT-1 to CT-5 and scheduled in `IMPLEMENTATION_MASTER_PLAN.md` §9.

**Precedence.** Where this document and the data contracts differ, the contracts win (`DATA_CONTRACT_REGISTER.md` §1, CT-1 §16.4). The loop rules in the execution flow diagram are defined exactly by CT-2 §8 (step limit checked after every model call).
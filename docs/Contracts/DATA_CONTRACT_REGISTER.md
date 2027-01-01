# DATA_CONTRACT_REGISTER.md: Harness-Probe

Project 28_CS_4G_17 · Baseline 1.0 · 20 December 2026

## 1. Purpose and Rules

This register is the team's shared reference for how independently developed components communicate. It defines five contracts, their ownership, dependencies and priorities. Field-level definitions belong in the contract documents.

**Reference order:** this register for the decisions in section 2; otherwise the Master Implementation Specification, then ARCHITECTURE.md (including its confirmed clarifications).

**Scope:** HTTP APIs, configuration files, persistent schemas, and Java interfaces that cross owners. Internal data structures, browser-to-Panel routes and the internal analysis subprocess call are not covered.

**Do not rely on an item listed in section 9 until it is resolved.**

## 2. Decisions

**System boundaries**

- Java is the sole controller. Java calls Python; Python never initiates connections to Java. Java never calls `llama-server` directly.
- One `llama-server` instance runs at a time, on `127.0.0.1:8081`. Python is on `127.0.0.1:9100`, the Panel on `127.0.0.1:9090`.
- Only one `hp.jar` controller (Panel or CLI) runs at a time.
- Rollouts and probes use the same `hp-mech` layer.
- Parquet is the sole Java-to-Python data handoff. Statistics and predictor inference run only in Python.
- `contracts/openapi/inference.yaml` is the single source of truth for Java-Python endpoints.

**Data**

- DuckDB is the durable record of episodes and probes until Parquet export.
- Java scores probe items. Python aggregates features and computes the cost ratio ρ.
- QA ratings are stored in SQLite and exported as `qa_ratings.parquet`. Python computes agreement and Cohen's κ.
- One analysis-results definition covers `units.parquet` and the additional tables listed in `analysis_manifest.json`.
- The model registry is `configs/models.yaml`.

**Probe configurations**

| Probe | Mechanism changed against `H0` |
|---|---|
| P1 | All three: `schema_B`, `parser_B`, `decoding_B` |
| P2 | Parser |
| P3 | Schema |
| P4 | Decoding |
| P5 (active only if the Week-2 gate passes) | Schema |
| P6 | Decoding |

P1 derives `parser_B` by re-parsing the `H0` reply and reuses P3's schema replies through the cache, keeping P1 within 90 calls. Java generates identical requests only once. Every probe record must identify its configuration.

## 3. Ownership Rules

- The **primary maintainer** writes and updates a section. This is generally the producer of the data.
- The **technical reviewer** validates it, generally from the consuming side.
- Shared interfaces are split by producer and consumer side, or jointly owned.
- Zeeshan approves cross-component architectural decisions. Approval does not replace technical review.
- Changes to `contracts/`, `hp-mech` and `hp-worlds` require review by a second team member. While no teammate can review, the rule in CT-1 §16.2 applies.

| Member | Area of responsibility |
|---|---|
| Sachin | Java backend, orchestration, storage, databases, runtime management, infrastructure |
| Zeeshan | Python, LLMOps, inference, probe analysis, statistics, predictors |
| Nikhil | Agent harness, parser, schema, decoding, tools, worlds, episode execution |
| Namrata | Frontend, probe execution, prefixes, cost tracking, QA |

## 4. Contract Inventory

| ID | Contract | Primary maintainer | Technical reviewer | Depends on | Priority | Status |
|---|---|---|---|---|---|---|
| CT-1 | Shared Configuration & Identifiers | Joint by section: Sachin, Nikhil, Zeeshan | By section | None | P1 | Drafted; frozen at IC-1 (Week 3) |
| CT-2 | Core Execution | Nikhil | Namrata | CT-1 | P1 | Drafted; frozen at IC-1 (Week 3) |
| CT-3 | Java-Python & Model Inference APIs | Zeeshan (service side) with Sachin (Java process control) | Sachin | CT-1, CT-2 | P1 | Drafted; frozen at IC-1 (Week 3) |
| CT-4 | Probe & Experiment Data | Joint by section: Namrata, Nikhil, Sachin | Zeeshan | CT-1, CT-2, CT-3 | P1 | Drafted; frozen at IC-1 (Week 3) |
| CT-5 | Results & Panel-Facing Interfaces | Zeeshan (results); Sachin and Namrata (run events) | Namrata; see 5.3 | CT-1, CT-3, CT-4 | P2 | Drafted; frozen at IC-1 (Week 3) |

A section marked P2 or P3 can follow after the rest of its contract is approved.

## 5. Contract Definitions

### CT-1: Shared Configuration & Identifiers (P1)

**Purpose:** one meaning for every shared ID, enum and setting, in Java and Python.

| Section | Covers | Producer → Consumer | Priority |
|---|---|---|---|
| 1.1 Identifiers, enums, provenance | `slice_id`, `lineage`, `comparability_key`, `run_id`, `exp_id`, `task_id`, `prefix_id`, `episode_id`, `unit_id`, `config_id`, `replicate_id`, split, `failure_reason`, provenance columns | `hp-contracts` → all components | P1 |
| 1.2 Mechanism and prompt configuration | `MechanismConfig`; `H0`, `schema_B`, `parser_B`, `decoding_B`, `inter_PB_DB`; system prompt, format rules, parse-error message, `prompts_sha256` | Harness → rollout and probe engines, Tab 1 | P1 |
| 1.3 Experiment definitions | `configs/experiments/EXP-<n>.yaml`: models, worlds, splits, configurations, replicates, dependencies, pass gates | Experiment files → `RunService`, Tab 2 | P2 |
| 1.4 Model registry | `configs/models.yaml`: 6 primary and 2 reserve models, GGUF files, SHA-256, `lineage`, `param_b` | Registry → LLMOps, Java runtime, analysis | P1 |
| 1.5 Runtime configuration | `configs/gpu_profiles.yaml`, `configs/llama_cpp.lock`: build, slots, context, cache types, server flags | Benchmarking → supervisors, LLMOps | P1 |

Provenance columns on every episode and probe record (15): `llama_cpp_build`, `server_fingerprint`, `comparability_key`, `ctx_per_slot`, `slots`, `cache_type_k`, `cache_type_v`, `machine_id`, `git_commit`, `contract_version`, `created_at`, `prompts_sha256`, `execution_mode`, `hardware_profile`, `runtime_profile`. Definitions are in CT-1 §6.

Experiment files refer to worlds only by the IDs in 1.1.

| Section | Maintainer | Reviewer | Other contributors | Reason |
|---|---|---|---|---|
| 1.1 | Sachin | Zeeshan | Nikhil, Namrata | Sachin owns `hp-contracts` and storage; Zeeshan consumes these keys in analysis |
| 1.2 | Nikhil | Namrata | None | Nikhil owns the harness and prompts; Namrata's probes consume them |
| 1.3 | Sachin | Zeeshan | Namrata | Sachin owns orchestration; Zeeshan validates the experimental protocol |
| 1.4 | Zeeshan | Sachin | None | Zeeshan owns model verification; the Java runtime loads the models |
| 1.5 | Zeeshan | Sachin | Sachin (lock check, launch flags) | Zeeshan owns GPU benchmarking; Sachin's supervisors apply the settings |

### CT-2: Core Execution (P1)

**Purpose:** how worlds, tools, the harness and the oracle are called during rollouts and probes.

| Section | Covers | Producer → Consumer | Priority |
|---|---|---|---|
| 2.1 Worlds, tasks, tools | `configs/worlds/<id>.yaml`; `Task`, `GoldStep`, `ToolDef`, `ParamDef`; state schema, error codes, goals, protected records, seeds | World authors, `TaskGenerator` → rollout engine, `PrefixExtractor` | P1 |
| 2.2 Sandbox and oracle | `SandboxEnv`, `ToolObs`, `OracleResult`; tool calls, observations, errors, verdict, side effects, final-state diff | Worlds, `StateOracle` → `EpisodeRunner`, probe engine | P1 |
| 2.3 Harness and tool-call protocol | `PromptAssembler`, `SchemaRenderer`, `RoleFoldAdapter`, `OutputParser`, `GrammarCompiler`, `GbnfEmitter`; uniform JSON action protocol, constraints, parse errors, loop rules R1-R8 | `hp-mech` → `EpisodeRunner`, `ProbeEngine`, Tab 1 | P1 |

**Maintainer:** Nikhil. **Reviewer:** Namrata. **Reason:** Nikhil owns the harness, tools and oracle; Namrata's probe engine consumes them.

| World | Implementation owner | Reviewer |
|---|---|---|
| Files, Calendar | Nikhil | Namrata |
| Inventory, Ledger | Namrata | Nikhil |
| Hospital (S4) | Zeeshan | Sachin |
| Smart-Home (S4) | Sachin | Zeeshan |

World owners contribute their world's definitions. Required tests: `PromptParityTest`, `SchemaEquivalenceTest`, `GoldenMalformed100Test`, `OracleValidityTest`, `LoopRulesTest`.

### CT-3: Java-Python & Model Inference APIs (P1)

**Purpose:** every HTTP exchange needed to run inference and jobs.

| Section | Covers | Producer → Consumer | Priority |
|---|---|---|---|
| 3.1 Common rules | HTTP/1.1 JSON; `Authorization` bearer token, `X-HP-Contract: 1`, `request_id`; `snake_case`; ISO-8601 UTC; error envelope; retry rules | Both directions | P1 |
| 3.2 Launch and runtime control | `HP_API_TOKEN`, port, data directory; `GET /v1/health`, `GET /v1/runtime/status`, `POST /v1/runtime/attach`, `/detach` | Java supervisors ↔ `hp_inference` | P1 |
| 3.3 Generation and scoring | `POST /v1/generate`; `POST /v1/score` (P5) | `InferenceClient`, `ProbeEngine` ↔ `hp_inference` | P1 |
| 3.4 Async jobs | `POST /v1/jobs`, `GET /v1/jobs/{id}`, `/events`, `/result`, `/cancel`; `generate_batch`, `analysis`, `model_verify`, `model_smoke`, `bfcl_pilot` | Probe engine, Panel ↔ job runner | P1 |
| 3.5 Python to `llama-server` | Chat completion, JSON Schema/GBNF, sampling, log-probs, server properties of the locked build | `llama_client.py` ↔ `llama-server` | P1 |
| 3.6 BFCL bridge (optional) | `POST /v1/bfcl/{reset,step,state,evaluate}` | Remote `SandboxEnv` ↔ `hp_bfcl` | P3 |

`json_schema` and `gbnf` are mutually exclusive (HTTP 400). Never retried: 400, 409, both 422 errors. Retried after 1 s, 4 s, 16 s: 429, 503, 504.

| Section | Maintainer | Reviewer | Other contributors | Reason |
|---|---|---|---|---|
| 3.1 | Zeeshan and Sachin (joint) | Each reviews the other's side | None | Shared by the Python service and Java client |
| 3.2 | Sachin (requests, supervision) and Zeeshan (responses) | Each reviews the other's side | None | Process lifecycle is Java infrastructure; the service is Python |
| 3.3 | Zeeshan | Sachin (generation), Namrata (scoring) | None | Zeeshan owns inference; reviewers own the callers |
| 3.4 | Zeeshan | Namrata | Sachin (client) | Zeeshan owns the job runner; Namrata consumes probe batches |
| 3.5 | Zeeshan | Sachin | None | Zeeshan owns the only `llama-server` client; Sachin manages the server process |
| 3.6 | Zeeshan | Nikhil | None | Zeeshan owns `hp_bfcl`; Nikhil owns the sandbox interface it implements |

The dependency on CT-2 comes from section 3.6, which implements the sandbox interface.

### CT-4: Probe & Experiment Data (P1)

**Purpose:** what Java records and stores, and what Python reads.

| Section | Covers | Producer → Consumer | Priority |
|---|---|---|---|
| 4.1 Probe definitions and records | Gold prefixes (20 early, 25 middle, 15 completion per world), configurations, synthetic broken call, item scoring, token counts; `ProbeRecord`, `probes.parquet` | `PrefixExtractor`, `ProbeEngine` → analysis, Tab 4 | P1 |
| 4.2 Episode and turn content | `EpisodeLogRecord`; outcome, oracle result, counters, tokens, turns | `EpisodeRunner` → analysis, Tab 3 | P1 |
| 4.3 Storage and cache | `data/hp.duckdb` tables, `episodes.parquet`, `episode_turns.parquet`, `probes.parquet`; `data/hp_control.db` run state and response cache | `hp-engine` → analysis, Panel, engines | P1 |
| 4.4 Human QA ratings | Sampled episode, rater, verdict, timestamps; `qa_ratings.parquet` | Rating UI → analysis | P2 |
| 4.5 Manifest, merge, freeze | `data/parquet/manifest.json`, `data/freeze/MANIFEST.json`, checksums, comparability and conflict checks | `hp merge`, `hp freeze` → `hp validate`, analysis | P3 |

| Dataset | Logical primary key |
|---|---|
| Episodes | `model_id`, `slice_id`, `split`, `task_id`, `config_id`, `replicate_id` |
| Episode turns | `episode_id`, `turn_index` |
| Probes | `model_id`, `slice_id`, `task_id`, `prefix_id`, `family`, `config_id`, `replicate_id` (CT-1 §4.3; `state` is not a key component, CT-4 C4-D-1) |

The response cache key is the SHA-256 of canonical JSON containing model ID and SHA-256, post-fold messages, constraint hash, sampling parameters, `replicate_id` and `server_fingerprint`. Replicates never share entries.

QA raters must not be authors of the audited world and must not see the oracle verdict.

| Section | Maintainer | Reviewer | Other contributors | Reason |
|---|---|---|---|---|
| 4.1 | Namrata | Zeeshan | Nikhil | Namrata owns probe execution; Zeeshan consumes the records; Nikhil owns parsing |
| 4.2 | Nikhil | Zeeshan | Namrata (Tab 3 needs) | Nikhil owns episode execution; analysis consumes the content |
| 4.3 | Sachin | Zeeshan | Namrata (probe cache reuse) | Sachin owns storage and databases; Zeeshan reads the exports |
| 4.4 | Namrata | Zeeshan | Sachin (storage, export) | Namrata owns QA; Zeeshan computes agreement |
| 4.5 | Sachin | Zeeshan | None | Sachin owns merge, freeze and validation |

Sections 4.1 and 4.2 define record content and meaning. Section 4.3 defines how that content is stored.

### CT-5: Results & Panel-Facing Interfaces (P2)

**Purpose:** what the Control Panel and CLI receive from Python and the Java engine.

| Section | Covers | Producer → Consumer | Priority |
|---|---|---|---|
| 5.1 Analysis results | `data/analysis/<analysis_id>/`: `units.parquet` (`UnitRow`), additional tables, `analysis_manifest.json`, figures, dashboards | `hp_analysis` → Tabs 4-5 | P2 |
| 5.2 Predictor and prediction API | `predictor_artifact.json`; `POST /v1/features/unit`, `POST /v1/predict`, `GET /v1/artifacts` | `hp_analysis`, `hp_inference` → Tab 6 | P3 |
| 5.3 Run control and events | Commands, run states, progress, slot use, tokens/s, cache hit rate, ETA, CLI exit codes | `RunService`, `RunEventBus` → Tabs 1-2, CLI | P2 |

Run states: `CREATED → QUEUED → RUNNING (⇄ PAUSED) → COMPLETED | FAILED_INFRA | CANCELLED`.

| Section | Maintainer | Reviewer | Other contributors | Reason |
|---|---|---|---|---|
| 5.1 | Zeeshan | Namrata | None | Zeeshan produces results; Namrata displays them |
| 5.2 | Zeeshan | Namrata | None | Zeeshan owns predictors; Namrata owns Tab 6 |
| 5.3 | Sachin (commands, states) and Namrata (event bus, SSE) | Each reviews the other's side | None | Sachin owns run orchestration; Namrata owns `RunEventBus` |

Endpoints in 5.2 follow section 3.1 and are defined in `inference.yaml`.

## 6. Dependency Map

`A --> B` means B depends on A.

```mermaid
flowchart LR
    C1["CT-1 Configuration and Identifiers (P1)"]
    C2["CT-2 Core Execution (P1)"]
    C3["CT-3 Java-Python and Inference APIs (P1)"]
    C4["CT-4 Probe and Experiment Data (P1)"]
    C5["CT-5 Results and Panel Interfaces (P2)"]
    C1 --> C2
    C1 --> C3
    C2 --> C3
    C1 --> C4
    C2 --> C4
    C3 --> C4
    C1 --> C5
    C3 --> C5
    C4 --> C5
```

## 7. Priorities

| Priority | Meaning | Items |
|---|---|---|
| P1 | Required before parallel implementation can safely begin | CT-1 to CT-4, except sections marked P2 or P3 |
| P2 | Required before dependent modules are integrated | CT-5; sections 1.3, 4.4 |
| P3 | Finalized in later implementation stages | Sections 3.6, 4.5, 5.2 |

## 8. Implementation Workflow

**Step 1: agree the critical interfaces.**

| Interface | Participants |
|---|---|
| Identifiers, enums, configuration names | All |
| `SandboxEnv`, tool definitions, `hp-mech` inputs and outputs | Nikhil, Namrata, Sachin |
| API rules, launch and attach, generation, scoring | Zeeshan, Sachin, Namrata |
| Episode, turn and probe record content and keys | Nikhil, Namrata, Sachin, Zeeshan |

**Step 2: write the contracts** in the order CT-1, then CT-2, CT-3, CT-4, CT-5. Core sections of CT-2 and CT-3 can be written in parallel. Drafting may overlap; approval follows dependency order.

**Step 3: build in parallel** against approved interfaces, using `ScriptedInferenceStub` and `MockLlamaServer`.

**Step 4: complete later sections** before the work that depends on them.

**Specification milestones:** OpenAPI v0 and the P5 keep/cut decision by end of Week 2 (IC-0); Contracts v1 frozen at Week 3 and prompts and world specifications by Week 4 (IC-1).

## 9. Implementation Blockers

CT-1 to CT-5 close the identifier, configuration and data decisions. The items below were decided on 2027-01-02 by Zeeshan, for every resolver, without a teammate's review. Every decision and its reason is in [DECISIONS.md](../DECISIONS.md). Full detail is in CT-1 §17 and the open-items section of each contract; dates are in `IMPLEMENTATION_MASTER_PLAN.md` §9.

| ID | Decision needed | Resolver (with) | Decision (2027-01-02, Zeeshan) | Blocks |
|---|---|---|---|---|
| CT1-OD-2 | Mapping of each registered model to its lineage | Zeeshan (Sachin) | Provisional roster, CT-1 §11.1. Final in Week 9 | Family-level validation |
| CT1-OD-3 | Cross-machine inference-consistency validation method | Zeeshan (Sachin) | **Decided.** One machine per model, otherwise a consistency record, CT-4 §4.5 | Merging shards from different machines |
| CT1-OD-4 | `max_tokens` value | Zeeshan (Sachin) | **Rule fixed**, CT-1 §17. Value in Week 6 | Starting any collection run |
| CT1-OD-5 | Extra fields of `llama_cpp.lock` | Zeeshan (Sachin) | **Decided.** None | Lock fixtures |
| CT1-OD-6 | Complete prompt component list | Nikhil (Namrata) | **Decided.** Seven components, CT-1 §8.2 | Prompt freeze |
| CT1-OD-7 | Experiment dependency edges, gate registry and parameters | Sachin (Zeeshan) | **Decided.** CT-1 §10.4 | Experiment files |
| CT1-OD-10 | Representation of `inter_PB_DB` in unit outputs | Zeeshan (Namrata) | **Decided.** `interactions.parquet`, CT-5 derived 7.1 | CT-5 |
| B7 | Exact item scoring equations for each probe | Zeeshan, Namrata (Nikhil) | **Decided, provisional.** CT-4 §4.1, until compared with Master Specification §11 | Probe records |

Collection must not start until `max_tokens` has its Week-6 value (CT1-OD-4). One model's shards from different machines must not be merged without a passing consistency record (CT1-OD-3).

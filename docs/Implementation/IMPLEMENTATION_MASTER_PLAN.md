# Harness-Probe: Implementation Master Plan

**Project:** 28_CS_4G_17 · **Baseline:** 1.0 · **Plan date:** 19 December 2026 · **Starting point:** Week 1, nothing built (no repository, no project structure)
**Team:** Zeeshan (Python, LLMOps, analysis; project approver) · Sachin (Java backend, storage, infrastructure) · Nikhil (harness, worlds, episodes) · Namrata (Panel, probes, QA)

---

## 0. How to Use This Plan

This is the common roadmap. Each member's individual implementation plan is derived from it and must not contradict it.

**Authority.** Interfaces are defined only in the approved contracts. This plan schedules them and never redefines them.

| Order | Document | Governs |
|---|---|---|
| 1 | `DATA_CONTRACT_REGISTER.md` §2 | Confirmed system decisions |
| 2 | CT-1 to CT-5 (current versions, including the amendments that closed CT-1 OD-1, OD-8, OD-9; CT2-OP-6; CT4-OP-1, CT4-OP-6) | Every interface, field, key, error code and test |
| 3 | Master Implementation Specification | Roadmap (§16.2), gates, experiments, statistics |
| 4 | `ARCHITECTURE.md` | Module layout. Superseded where CT-1 §16.4 says so (`gpu_profile`, `data/analysis/<run_id>/`) |

**Labels used in this plan**

- **Confirmed:** stated by one of the documents above. The source is cited.
- **Rec.:** an implementation recommendation made by this plan. The owner may change it without a contract change, but must record the change in their individual plan.
- **Task IDs** (`R2-N3` and so on) are plan identifiers: phase, owner initial (Z, S, N, M, A for all), number.

**Contract status.** CT-1 to CT-5 are drafted but **not yet frozen**. Every derived rule was confirmed and every open item decided on 2027-01-02 ([DECISIONS.md](../DECISIONS.md)). They are reviewed and frozen at IC-1 (Week 3, spec §16.2). Their derived rules and open items are scheduled in §9.

---

## 1. Scope and Principles

**Scope.** Everything needed to reach the Week-40 defense: five Java modules, four Python packages, configuration and fixtures, six worlds, the Panel, CI, experiments EXP-0 to EXP-9, the data freeze, analysis, and the live demo.

**Confirmed principles that shape the schedule**

| Principle | Source | Planning consequence |
|---|---|---|
| Java is the sole controller. Python is passive. Java never calls `llama-server` | Register §2, CT-3 §1 | Inference work is split cleanly: Sachin builds the Java client and supervisors, Zeeshan the service |
| Rollouts and probes share `hp-mech` | Register §2, CT-2 §6.7 | Namrata's `ProbeEngine` waits on Nikhil's `hp-mech` interfaces (§5) |
| Parquet is the only Java-to-Python handoff. Statistics run only in Python | Register §2, CT-4 §4.3 | Zeeshan can build analysis on synthetic Parquet before any real data exists |
| Test doubles allow work without a GPU | Spec §16.1, ARCHITECTURE §10 | `ScriptedInferenceStub` and `MockLlamaServer` are R0 deliverables, so R2 can run in parallel |
| No collection run before `max_tokens` is set | CT-1 OD-4 | Week-6 benchmark is on the critical path |
| Contracts v1 frozen at W3, prompts and world specs at W4 | Spec §16.2, CT-1 §16.2 | R1 is a hard stop for interface changes |

---

## 2. Shared Setup

### 2.1 Repository structure

Paths marked **Confirmed** are fixed by the documents. Everything else is **Rec.** and is decided in task `R0-S1`.

```
harness-probe/
├── pom.xml                         Rec.: Maven parent (dependencyManagement, Enforcer)
├── hp-contracts/                   Confirmed module (edu.hp.contracts)
├── hp-mech/                        Confirmed module (edu.hp.mech)
├── hp-worlds/                      Confirmed module (edu.hp.worlds, edu.hp.gen, edu.hp.bench.ood)
├── hp-engine/                      Confirmed module (edu.hp.rollout, probe, cache, store, runtime, client)
├── hp-app/                         Confirmed module (edu.hp.web, edu.hp.cli)
├── python/
│   ├── pyproject.toml, uv.lock     Confirmed: uv-locked environment
│   ├── src/hp_inference/           Confirmed
│   ├── src/hp_llmops/              Confirmed
│   ├── src/hp_analysis/            Confirmed (includes power_sim.py)
│   ├── src/hp_bfcl/                Confirmed (optional)
│   └── tests/                      Rec.
├── contracts/
│   ├── openapi/inference.yaml      Confirmed: single source of truth
│   └── fixtures/ct1/               Confirmed (CT-1 §14); ct2/ to ct5/ Rec.
├── configs/
│   ├── models.yaml                 Confirmed (CT-1 §11)
│   ├── gpu_profiles.yaml           Confirmed (CT-1 §12.2)
│   ├── llama_cpp.lock              Confirmed (CT-1 §12.3)
│   ├── prompts.yaml                Confirmed (CT-1 §8.2)
│   ├── sampling.yaml               Confirmed (CT-1 §9)
│   ├── local.yaml                  Confirmed, git-ignored (machine_id, models_dir)
│   ├── experiments/EXP-<n>.yaml    Confirmed (CT-1 §10)
│   └── worlds/<slice_id>.yaml      Confirmed (CT-2 §4.2)
├── bin/<platform>/llama-server     Confirmed location of the pinned binary
├── data/                           Confirmed runtime layout, git-ignored (Rec.)
│   ├── hp_control.db, hp.duckdb
│   ├── parquet/ (+ manifest.json)
│   ├── analysis/<analysis_id>/
│   ├── artifacts/<artifact_id>/
│   └── freeze/ (MANIFEST.json)
└── docs/
    ├── prereg.md                   Confirmed (hashed at IC-2)
    └── contracts/                  Rec.: the register, CT-1 to CT-5, this plan
```

GGUF files live outside the repository, in the folder named by `models_dir` in `configs/local.yaml` (CT-1 §11).

### 2.2 Development environment (Confirmed, ARCHITECTURE §2)

| Layer | Version or tool |
|---|---|
| Java | 21 LTS (Temurin), `-Xmx512m`, Maven 3.9.x, Enforcer (pins, GPL ban), ArchUnit |
| Java libraries | Spring Boot 4.2.0, Jackson 3, Thymeleaf + htmx 2.x, Picocli 4.7.x, SQLite JDBC, DuckDB 2.0.1 LTS |
| Python | 3.12 with `uv`; FastAPI, Uvicorn, Pydantic v2, `httpx`, pandas, pyarrow, numpy, scikit-learn, scipy, matplotlib, Plotly |
| Inference | Pinned `llama.cpp` `llama-server` (CUDA); tag written to `llama_cpp.lock` after the Week-2 smoke test |
| Quality | JUnit 5, AssertJ, pytest, ruff, mypy |
| Hardware profiles | `laptop_6gb`, `cloud_colab_16gb`, `lab_32gb`, `cpu` (`cpu_smoke`) per CT-1 §12 |

**Rec.:** every member can run the full CI suite on CPU with the stubs. Only Zeeshan and Sachin need a GPU machine before Week 6.

### 2.3 Common rules for all work

- A change to `contracts/`, `hp-mech` or `hp-worlds` needs review by a second member (Confirmed, ARCHITECTURE §3.2). While no teammate can review, CT-1 §16.2 applies (decided 2027-01-02).
- After IC-1, a contract change needs a written change request, review and Zeeshan's approval (Confirmed, CT-1 §16.2).
- A collection run needs a clean working tree (`CFG_DIRTY_TREE`, CT-1 §6.1).
- **Rec.:** trunk-based work with short-lived branches; one pull request per task ID; the task ID in the pull-request title.

---

## 3. Component Breakdown and Ownership

### 3.1 Java (`hp.jar`)

| Component | Module | Owner | Reviewer | Contract |
|---|---|---|---|---|
| CT-1 identifiers, enums, provenance, canonical JSON, hashing | `hp-contracts` | Sachin | Zeeshan | CT-1 §4–7 |
| CT-2 records (`Task`, `GoldStep`, `ToolDef`, `ParamDef`, `ToolObs`, `OracleResult`, `MechanismConfig`), `SandboxEnv` | `hp-contracts` | Nikhil (content), Sachin (module) | Sachin | CT-2 §3, §11 |
| OpenAPI-mirrored DTOs | `hp-contracts` | Sachin | Zeeshan | CT-3 §4.1 |
| `PromptAssembler`, `SchemaRenderer`, `RoleFoldAdapter`, `OutputParser`, `GrammarCompiler`, `GbnfEmitter` | `hp-mech` | Nikhil | Namrata | CT-2 §6 |
| `TaskGenerator`, `StateOracle` | `hp-worlds` | Nikhil | Namrata | CT-2 §4, §7 |
| `FilesEnv`, `CalendarEnv` | `hp-worlds` | Nikhil | Namrata | CT-2 §4–5 |
| `InventoryEnv`, `LedgerEnv` | `hp-worlds` | Namrata | Nikhil | CT-2 §4–5 |
| `OodHospitalEnv` | `hp-worlds` | Zeeshan | Sachin | CT-2 §4–5 |
| `OodSmartHomeEnv` | `hp-worlds` | Sachin | Zeeshan | CT-2 §4–5 |
| `EpisodeRunner` | `hp-engine` | Nikhil | Namrata | CT-2 §8–9 |
| `RunService`, `RolloutBatchRunner` | `hp-engine` | Sachin | Namrata | CT-5 §5.3, CT-2 §3 |
| `CacheService`, `ParquetStorageService` (incl. the read-only query API used by Tabs 3–5) | `hp-engine` | Sachin | Zeeshan | CT-4 §4.3 |
| `PythonServiceSupervisor`, `LlamaServerManager`, `InferenceClient`, `ScriptedInferenceStub` | `hp-engine` | Sachin | Zeeshan | CT-3 §3.1–3.4. `InferenceClient` is the only Java client of `hp-python`: runtime control, generate, score, jobs and the job event stream. `ProbeEngine` and Tab 5 use it |
| `ProbeEngine`, `PrefixExtractor`, `CostRatioTracker` | `hp-engine` | Namrata | Zeeshan | CT-4 §4.1. `CostRatioTracker` keeps live running token totals for display only; the authoritative ρ is Python's |
| Panel Tabs 1–6, web controllers, `RunEventBus` (SSE), Tab 5 job-stream proxy, QA rating UI | `hp-app` | Namrata | Sachin | CT-5 §5.3, CT-4 §4.4. Calls the `RunService` API and the read-only query API of `ParquetStorageService`; writes no SQL against the stores |
| Picocli CLI incl. `hp merge`, `hp freeze`, `hp validate` | `hp-app` | Sachin | Zeeshan | CT-4 §4.5, CT-5 §5.3 |

### 3.2 Python (`hp-python`)

| Component | Package | Owner | Reviewer | Contract |
|---|---|---|---|---|
| FastAPI service, auth, errors, health, runtime control, generate, score, jobs, SSE | `hp_inference` | Zeeshan | Sachin (Namrata for score, jobs) | CT-3 |
| `llama_client.py` | `hp_inference` | Zeeshan | Sachin | CT-3 §3.5 |
| Python CT-1 types and canonical JSON parity | `hp_inference` | Zeeshan | Sachin | CT-1 §14 |
| GGUF metadata, SHA-256, VRAM, system-role check, readiness smoke | `hp_llmops` | Zeeshan | Sachin | CT-3 §3.4, CT-1 §11 |
| Statistics, features, ρ, predictors, artifacts, QA summary, `power_sim.py` | `hp_analysis` | Zeeshan | Namrata | CT-5 §5.1–5.2 |
| `/v1/features/unit`, `/v1/predict`, `/v1/artifacts` | `hp_inference` | Zeeshan | Namrata | CT-5 §5.2 |
| BFCL bridge (optional) | `hp_bfcl` | Zeeshan | Nikhil | CT-3 §3.6 |
| `MockLlamaServer`, `P5ScoringTest` | tests | Zeeshan | Namrata | CT-3 §5 |

### 3.3 Configuration and authored content

| Item | Owner | Reviewer | Due | Contract |
|---|---|---|---|---|
| `prompts.yaml` (all components) | Nikhil | Namrata | W4 | CT-1 §8, CT-2 §6.6 |
| `worlds/<slice_id>.yaml` | Each world owner | World reviewer | W4 | CT-2 §4.2 |
| `models.yaml` (candidates, then locked roster) | Zeeshan | Sachin | Candidates W2, lock W9 | CT-1 §11 |
| `gpu_profiles.yaml`, `llama_cpp.lock` | Zeeshan | Sachin | Lock W2, profiles W6 | CT-1 §12 |
| `sampling.yaml` (`max_tokens`) | Zeeshan | Sachin | W6 | CT-1 §9 |
| `experiments/EXP-0..9.yaml` incl. gates and `depends_on` | Sachin | Zeeshan | Rec.: W7 (before EXP-1 at IC-2) | CT-1 §10 |
| Probe item definitions P1–P6 | Namrata | Zeeshan | W4 | CT-4 §4.1 |
| `docs/prereg.md` | Zeeshan | All | W8 | Spec §16.2 |
| `smoke_toy` world for EXP-0 (minimal; no full allocation or oracle suite) | Nikhil | Sachin | W2 | CT-1 §5 |

---

## 4. Dependency Map

`A --> B` means B needs A.

```mermaid
flowchart LR
    subgraph R0["R0 foundations (W1-2)"]
      SK[Repo, CI, skeleton - S]
      C1J[CT-1 Java types and hashing - S]
      C1P[CT-1 Python parity - Z]
      STUB[ScriptedInferenceStub - S]
      MOCK[MockLlamaServer - Z]
      OAS[OpenAPI v0 - Z,S]
      SUP[Supervisors and InferenceClient - S]
      SVC[hp_inference core - Z]
    end
    subgraph R1["R1 spec closure (W2-4)"]
      REC[CT-2 records in hp-contracts - N]
      PR[prompts.yaml - N]
      WY[World YAMLs - owners]
      ITEM[Probe item definitions - M]
    end
    subgraph R2["R2 core build (W3-6)"]
      MECH[hp-mech - N]
      WLD[TaskGenerator, StateOracle, FilesEnv - N]
      EPI[EpisodeRunner - N]
      RUN[RunService, RolloutBatchRunner - S]
      STORE[Cache, DuckDB, Parquet - S]
      PROBE[ProbeEngine - M]
      BUS[RunEventBus, Tabs 1-2 - M]
      JOBS[score, jobs, generate_batch - Z]
      LLM[hp_llmops - Z]
      ANA[Analysis skeleton - Z]
    end
    BENCH[Week-6 benchmark: max_tokens, GrammarLiveTest - Z,S]
    EXP1[IC-2: EXP-1 end to end - All]

    SK --> C1J --> REC --> MECH
    C1J --> C1P
    OAS --> SUP
    OAS --> SVC --> JOBS
    MOCK --> SVC
    STUB --> EPI
    STUB --> PROBE
    PR --> MECH
    WY --> WLD
    REC --> WLD --> EPI
    MECH --> EPI --> RUN
    MECH --> PROBE
    ITEM --> PROBE
    JOBS --> PROBE
    C1J --> STORE --> ANA
    RUN --> BUS
    SUP --> RUN
    LLM --> BENCH
    SUP --> BENCH
    RUN --> EXP1
    PROBE --> EXP1
    ANA --> EXP1
    BENCH --> EXP1
```

### 4.1 Interface handoffs

Each handoff names what the consumer can use **before** the producer finishes, so nobody waits idle.

| # | Producer → consumer | What is handed over | Needed by | Until then, the consumer uses |
|---|---|---|---|---|
| H1 | Sachin → all Java | CT-1 enums, IDs, canonical JSON, `comparability_key`, `prompts_sha256` | W2 | Nothing; first task of R0 |
| H2 | Zeeshan ↔ Sachin | Shared golden vectors for canonical JSON and hashes (`CT1-T10`) | W2 | — |
| H3 | Sachin → Nikhil, Namrata | `ScriptedInferenceStub` | W2 | — |
| H4 | Zeeshan, Sachin → Sachin, Zeeshan | OpenAPI v0 (`inference.yaml`) | W2 (IC-0) | Draft schema from CT-3 §3 |
| H5 | Nikhil (review Sachin) → Namrata, Sachin | CT-2 records and `SandboxEnv` in `hp-contracts` | W3 | CT-2 §3 information tables |
| H6 | Nikhil → all | Frozen `prompts.yaml` and `prompts_sha256` | W4 | Placeholder components (CT-1 §8.2 list) |
| H7 | World owners → Nikhil | World YAMLs | W4 | `smoke_toy` and `w1_files` draft |
| H8 | Nikhil → Namrata | `PromptAssembler.build()` and `OutputParser` usable from `ProbeEngine` | W5 | Interfaces from H5; stubbed builder |
| H9 | Nikhil → Sachin | `EpisodeRunner` callable per episode | W5 | Fake runner returning canned outcomes |
| H10 | Zeeshan → Namrata | `generate_batch` jobs and `/v1/score` | W5 | `ScriptedInferenceStub` batch mode (Rec.) |
| H11 | Sachin → Namrata | Run state changes and progress from `RunService` | W5 | Synthetic event source |
| H12 | Sachin → Zeeshan | Parquet exports matching CT-4 | W6 | Synthetic Parquet and known-answer files from Zeeshan's generator in `contracts/fixtures/ct4/`; Sachin's exports pass the same schema checks |
| H13 | Zeeshan → all | `max_tokens`, ready runtime profiles, constraint kind per model | W6 | `null` `max_tokens` blocks collection by design |
| H14 | Zeeshan → Namrata | `units.parquet` and analysis tables | W8 shell, W16 full | Synthetic analysis outputs |
| H15 | Zeeshan → Namrata | `/v1/features/unit`, `/v1/predict`, artifact | W16 | Fixture artifact |

---

## 5. Implementation Sequence

Phases, weeks and gates are **Confirmed** (spec §16.2). Task breakdown is **Rec.** unless a contract is cited. R0–R4 are at task level. R5–R7 are at checkpoint level.

### R0 Foundations (Weeks 1–2) → IC-0

| ID | Task | Owner | Depends on | Acceptance |
|---|---|---|---|---|
| R0-A1 | Agree repository layout (§2.1) and branch rules | All | — | Layout committed; README describes it |
| R0-S1 | Repo, Maven parent, five-module skeleton, Enforcer pins and GPL ban, ArchUnit layering rules | Sachin | R0-A1 | `mvn verify` green; ArchUnit fails on an upward dependency or Spring in `hp-mech`/`hp-worlds` |
| R0-S2 | CI on Ubuntu and Windows: JUnit, pytest, ruff, mypy, Enforcer, ArchUnit, OpenAPI drift | Sachin (Zeeshan for Python jobs) | R0-S1, R0-Z1 | CI under 60 s on CPU |
| R0-S3 | CT-1 types in `hp-contracts`: enums, identifiers, provenance record, canonical JSON, hashes, config loaders with CT-1 §13 codes | Sachin | R0-S1 | `CT1-T01`–`T03`, `T08`, `T10`, `T13`–`T16` green (Java side) |
| R0-Z1 | `uv` project and the four package skeletons | Zeeshan | R0-A1 | `uv sync` reproducible; pytest runs |
| R0-Z2 | Python CT-1 types and canonical JSON; shared golden vectors with Sachin | Zeeshan | R0-S3 | `CT1-T10` parity green in both languages |
| R0-Z3 | `hp_inference` core: auth, `X-HP-Contract`, error envelope, health, status, attach, detach, generate | Zeeshan | R0-Z1 | `CT3-T02`, `T03`, `T04` green against `MockLlamaServer` |
| R0-Z4 | `MockLlamaServer` | Zeeshan | R0-Z1 | Used by R0-Z3 tests |
| R0-Z5 | OpenAPI v0 committed; drift check in CI | Zeeshan (Sachin reviews) | R0-Z3 | `CT3-T01` green |
| R0-S4 | `ScriptedInferenceStub` | Sachin | R0-S3 | Scripts replies, `finish_reason`, faults (BUSY, TIMEOUT, error) |
| R0-S5 | `InferenceClient` with CT-3 retry policy | Sachin | R0-Z5, R0-S4 | `CT3-T05` green |
| R0-S6 | `PythonServiceSupervisor`, `LlamaServerManager` (lock check, launch from profile, attach), `hp services start|stop|status` | Sachin | R0-S5 | Services start/stop on CPU with `cpu_smoke`; `LOCK_MISMATCH` refuses start |
| R0-Z6 | **Week-2 smoke on a real `llama-server`**: pin build and write `llama_cpp.lock`; confirm `top_k = 0`, same-seed determinism, readable launch settings, `json_schema`/GBNF parameter mapping, context-overflow behaviour | Zeeshan (Sachin) | R0-S6 | `CT3-T06`, `T07`, `T13` green; results recorded; closes CT-1 OD-5, CT3-OP-2, CT3-OP-3 |
| R0-Z7 | `/v1/score` and `P5ScoringTest` on a ≤1 B model; record keep or cut | Zeeshan (Namrata) | R0-Z6 | `CT3-T12` run; decision recorded in `inference.yaml` (CT-3 §3.3); closes CT3-OP-4 |
| R0-Z8 | Candidate `models.yaml` | Zeeshan | R0-S3 | Validates against CT-1 §11 (candidates allowed) |
| R0-N1 | `smoke_toy` world and draft prompt components list | Nikhil | R0-S3 | EXP-0 can run one episode on the stub |
| R0-N2 | Start CT-2 records in `hp-contracts` | Nikhil (Sachin) | R0-S3 | Compiles; reviewed |
| R0-M1 | `hp-app` shell: Spring Boot on `127.0.0.1:9090`, CSRF and Host-header protection, Tab 1 health view | Namrata | R0-S1 | Panel starts; Tab 1 shows Python and `llama-server` health |
| R0-M2 | Draft probe item definitions P1–P6 | Namrata (Zeeshan) | — | Draft circulated for R1 |
| R0-A2 | `hp smoke` green on mock and on the real server | All (Sachin lead) | R0-S6, R0-Z6, R0-N1 | **IC-0** |

### R1 Spec Closure (Weeks 2–4) → IC-1

| ID | Task | Owner | Depends on | Acceptance |
|---|---|---|---|---|
| R1-A1 | Review CT-1 to CT-5; confirm or correct every derived rule (§9.1) | Named confirmers | — | Each rule marked confirmed or changed |
| R1-A2 | **Freeze Contracts v1** (W3) | All; Zeeshan approves | R1-A1 | Contracts tagged v1; change control starts |
| R1-N1 | Finish CT-2 records and `SandboxEnv` | Nikhil (Sachin) | R0-N2 | Compiles; ArchUnit green (CT-2 §11, W3) |
| R1-N2 | Freeze `prompts.yaml`, wrapper templates, Schema B syntax, Jackson 3 parser flags and coercion list | Nikhil (Namrata) | — | `prompts_sha256` recorded; closes CT-1 OD-6, CT2-OP-7 |
| R1-A3 | Author and peer-review all six world YAMLs (S4 structure per CT2-OP-3) | World owners | R1-N1 | All load; allocation checks pass (`WRL_ALLOCATION_INVALID`) |
| R1-M1 | Finalize P1–P6 item scoring, `metric_name` values, P5 value, request ownership for reused requests | Namrata (Zeeshan) | R0-M2 | Closes CT4-OP-2 (blocker B7), CT5-OP-1 |
| R1-N3 | Define the 10 fault categories; Namrata writes the golden malformed cases from them | Nikhil (Namrata) | R1-N2 | Fixture committed |
| R1-N4 | Shared world framework in `hp-worlds`: world-spec loading, seeded RNG, round-robin numbering, allocation checks, oracle-validity harness; generic `TaskGenerator` and `StateOracle` engines | Nikhil | R1-N1 | Other world owners build only world-specific code on it (by W4) |
| R1-N5 | Canonical action text and action equality rule in `hp-mech`, used by prefixes, P5 target text, `matches_gold` and `steps_on_gold_prefix` | Nikhil (Namrata, Zeeshan review) | R1-N1 | Fixtures committed; frozen at IC-1 |
| R1-A4 | ArchUnit and drift tests green; **IC-1** (W3 contracts, W4 content) | All | above | **IC-1** |

### R2 Core Build (Weeks 3–6) → W6 Core Gate

| ID | Task | Owner | Depends on | Acceptance |
|---|---|---|---|---|
| R2-N1 | `SchemaRenderer`, `OutputParser` (A/B) | Nikhil | R1-N2 | `CT2-T02`, `T03`, `T04` green |
| R2-N2 | `GrammarCompiler`, `GbnfEmitter` | Nikhil | R1-N1 | Flat-union schema and GBNF from `ToolDef`; never both in one request |
| R2-N3 | `PromptAssembler`, `RoleFoldAdapter` | Nikhil | R1-N2 | Handoff H8; `CT2-T06` green with Namrata |
| R2-N4 | `FilesEnv` on the shared framework | Nikhil | R1-N4, R1-A3 | `CT2-T07` (w1), `T09`, `T10` (w1), `T11` green |
| R2-N5 | `EpisodeRunner` (R1–R8, C2-D-1, C2-D-2) | Nikhil | R2-N1–N4, R0-S4 | `CT2-T01`, `T08` green; handoff H9 |
| R2-S1 | `RunService` states, commands, events source; restart handling | Sachin | R0-S3 | `CT5-T01`, `T02`, `T03` green on stub |
| R2-S2 | `RolloutBatchRunner` with slot-bounded virtual threads, fresh world per episode | Sachin | R2-N5 | `CT2-T11`, `CT3-T08` (stub) green |
| R2-S3 | `CacheService` | Sachin | R0-S3 | `CT4-T05`, `T06` green |
| R2-S4 | DuckDB immediate write, Parquet export, `manifest.json` | Sachin | R0-S3 | `CT4-T01`, `T02`, `T07`, `T08`, `T10` green; handoff H12 |
| R2-S5 | CLI: `generate`, `rollout`, `probe`, `run`, `validate` (record checks) | Sachin | R2-S1–S4 | Exit codes per CT-5 §5.3 (`CT5-T16`) |
| R2-M1 | `PrefixExtractor` | Namrata | R2-N4 | `CT4-T16` green on w1 |
| R2-M2 | `ProbeEngine` with derived and reused rows; `CostRatioTracker` | Namrata | R2-N3, R1-M1, R2-Z1 | `CT4-T03`, `T04` green |
| R2-M3 | `RunEventBus`, SSE replay rules, Tab 2 | Namrata | R2-S1 | `CT5-T04`, `T05` green |
| R2-Z1 | `/v1/score`, jobs API, `generate_batch`, `model_verify` (incl. `supports_system_role`), `model_smoke` | Zeeshan | R0-Z3 | `CT3-T09`, `T10`, `T11` green; handoff H10 |
| R2-Z2 | `hp_llmops`: GGUF metadata, SHA-256, VRAM estimate, system-role check | Zeeshan | R0-Z1 | `MODEL_HASH_MISMATCH` raised on bad file |
| R2-Z3 | Analysis skeleton on synthetic Parquet: Δ, τ, labels, regret, manifest | Zeeshan | H12 synthetic | `CT5-T07`, `T08`, `T09` green; `CT4-T09` green |
| R2-A1 | Bidirectional `ParquetRoundTripTest` | Sachin, Zeeshan | R2-S4, R2-Z3 | Green in CI |
| R2-A2 | Mock-model proofs (Mock 1, Mock 2) | Nikhil, Sachin | R2-N5, R2-S2 | `CT2-T12` green: Δparser = +0.400 ± 0.005; Mock 2 inside 99% interval |
| R2-A3 | **W6 Core Gate**: all unit tests, `GoldenMalformed100Test`, mock proofs green | All | above | Gate passed |

### R3 MVP (Weeks 4–8) → IC-2

| ID | Task | Owner | Depends on | Acceptance |
|---|---|---|---|---|
| R3-Z1 | **Week-6 benchmark**: VRAM, latency, `max_tokens`, `GrammarLiveTest` per candidate model, `ctx_per_slot`/`slots` for pending profiles, timeouts | Zeeshan (Sachin) | R2-Z2, R0-S6 | `CT2-T05` green per model; closes CT-1 OD-4, CT3-OP-1, CT2-OP-2 (constraint kind per model) |
| R3-Z2 | Cross-machine consistency method (laptop, Colab) | Zeeshan (Sachin) | R3-Z1 | Method recorded; closes CT-1 OD-3, CT4-OP-5, CT3-OP-7 |
| R3-S1 | Experiment files EXP-0..9 with gate registry and `depends_on` | Sachin (Zeeshan) | R1-A2 | Files validate; closes CT-1 OD-7, CT5-OP-4 |
| R3-A1 | **EXP-1** end to end on World 1: `hp generate` → rollouts → probes → Parquet → analysis → `units.parquet` → Panel | All | R2-A3, R3-Z1, R3-S1 | 120 episodes + 60 prefixes; `hp validate` clean |
| R3-M1 | Tab 3 (episode review) and Tab 5 (analysis job, SSE) shells | Namrata | R2-S4, R2-Z1 | Tab 3 shows raw vs parsed JSON and diffs; Tab 5 streams a job |
| R3-Z3 | `power_sim.py` | Zeeshan | R2-Z3 | ≥ 80% power reported or fallback recorded; closes CT5-OP-7 |
| R3-Z4 | Commit hashed `docs/prereg.md`, including the statistical method details (M1 threshold, M2 feature choice, regularization tuning, regression decision rule, S0 folds, bootstrap with LOMO) and the headline-m rule | Zeeshan (All) | R3-Z3 | Hash recorded; these details do not change afterwards |
| R3-A2 | **IC-2** (end W8) | All | above | **IC-2** |

### R4 Scale-Out (Weeks 9–16) → IC-3

| ID | Task | Owner | Depends on | Acceptance |
|---|---|---|---|---|
| R4-Z1 | Lock 6 + 2 roster (W9) and lineage mapping | Zeeshan (Sachin) | R3-Z1 | Roster validation (CT-1 §11.1); closes CT-1 OD-2, CT5-OP-5 |
| R4-A1 | **EXP-2** calibration; Gate G1; lock τ | Sachin runs, Zeeshan analyses | R4-Z1, all four core worlds | G1 recorded; τ locked |
| R4-N1 | `CalendarEnv` | Nikhil | R2-N4 | `CT2-T07`, `T10` green |
| R4-M1 | `InventoryEnv`, `LedgerEnv` | Namrata | R2-N4 | `CT2-T07`, `T10` green |
| R4-Z2 | `OodHospitalEnv` | Zeeshan | R2-N4 | `CT2-T07` green |
| R4-S1 | `OodSmartHomeEnv` | Sachin | R2-N4 | `CT2-T07` green |
| R4-Z3 | Optional BFCL bridge and 20-task pilot (W12) | Zeeshan (Nikhil) | R2-Z1 | Pilot result recorded; EXP-8 go or cut |
| R4-S2 | `hp merge`, `hp freeze`, completeness checks | Sachin | R2-S4, R3-Z2 | `CT4-T11`–`T14` green |
| R4-Z4 | Full analysis on synthetic data: baselines, M1–M3, S0–S4, bootstrap, interactions, cost ablation, QA summary, artifact, `/v1/features/unit`, `/v1/predict`, `/v1/artifacts` | Zeeshan | R2-Z3 | `CT5-T06`, `T10`–`T13`, `T15`, `T17` green; handoffs H14, H15 |
| R4-M2 | Tabs 4–6 and QA rating tooling (blinding, rater conflicts) | Namrata | R4-Z4, R2-S4 | `CT4-T15`, `CT5-T14` (stub) green |
| R4-A2 | Lock headline m (W13) on EXP-1 and a pilot probe subset, using the pre-registered rule; EXP-9 applies the same rule unchanged to EXP-5 | Zeeshan (Namrata) | R3-Z4 | Recorded in `analysis_config` |
| R4-A3 | Measured compute budget for Weeks 17–23 | Sachin, Zeeshan | R3-Z1 | Budget per machine recorded |
| R4-A4 | **IC-3** (end W16): all worlds pass oracle tests; budget verified | All | above | **IC-3** |

### R5–R7 (checkpoint level)

| Phase | Weeks | Work | Lead owners | Exit gate (Confirmed) |
|---|---|---|---|---|
| R5 Data Collection | 17–23 | EXP-3, EXP-4, EXP-5, EXP-6, EXP-7, optional EXP-8; blind 240-episode QA (W20–22); `hp merge`, `hp validate`, `hp freeze` | Sachin (runs, merge, freeze), Namrata (probes, QA), Nikhil (oracle fixes), Zeeshan (monitoring analyses) | **IC-4** (end W23): `data-freeze-v1`; QA agreement ≥ 95%; pre-registration unchanged |
| R6 Analysis & Write-Up | 24–32 | Final statistics on frozen data (EXP-9, LOMO, bootstrap, sensitivity); final predictor artifact; Tab 5 dashboards; independent rerun; paper draft | Zeeshan, Namrata, Sachin (rerun), All (paper) | **Reproducibility Gate** (W31): independent rerun gives identical tables |
| R7 Demo & Handover | 33–40 | Tab 6 polish on `laptop_6gb`; unseen-GGUF rehearsals; documentation freeze; release tag | Namrata, All | **Final Defense** (W40): clean-clone demo passes twice in about 2 minutes |

---

## 6. Integration Checkpoints

| Checkpoint | Week | Components joined | Objective pass condition |
|---|---|---|---|
| IC-0 | End W2 | Supervisors + Python service + stub/mock + real `llama-server` | `hp services start` and `hp smoke` green on mock and real server; P5 keep/cut recorded; OpenAPI v0 committed |
| IC-1 | W3 / W4 | All contracts; prompts; world YAMLs | Contracts v1 frozen; prompts and world specs frozen; ArchUnit and drift tests green |
| W6 Core Gate | End W6 | `hp-mech` + `EpisodeRunner` + runner + storage + `ProbeEngine` on stub | All unit tests, `GoldenMalformed100Test`, mock proofs green |
| IC-2 | End W8 | Full chain on World 1 with a real model | EXP-1 from `hp generate` to `units.parquet` and the Panel; `prereg.md` hashed |
| IC-3 | End W16 | All six worlds; merge/freeze; full analysis on synthetic data; Tabs 4–6 | Every world passes `OracleValidityTest`; compute budget verified |
| IC-4 | End W23 | Collected, merged, frozen data | `data-freeze-v1`; QA ≥ 95%; `hp validate` clean incl. completeness |
| Reproducibility | W31 | Frozen data → analysis | Independent rerun reproduces identical tables and checksums |
| Final Defense | W40 | Whole system from a clean clone | Demo passes twice with an unseen GGUF |

**Rec. weekly integration:** one short integration session per week from W3; every merge to trunk runs CI; a failing contract test blocks merge.

---

## 7. Testing Strategy

| Layer | What | Where | Runs | Owner |
|---|---|---|---|---|
| Unit | Each class and function | JUnit 5, pytest | Every push | Component owner |
| Contract parity | Same fixtures accepted or rejected identically by Java and Python; golden hash vectors | `contracts/fixtures/`, `CT1-T*` | Every push | Sachin, Zeeshan |
| API contract | OpenAPI drift; DTO match; errors, auth, retries | `CT3-T01`–`T05`, `T10`, `T14` | Every push | Zeeshan, Sachin |
| Behavioural correctness | Loop rules, parser, schema equivalence, prompt parity, oracle validity, task numbering | `CT2-T*` | Every push | Nikhil |
| Data | Columns, keys, derived rows, cache identity, atomic writes, round trip | `CT4-T*`, `ParquetRoundTripTest` | Every push | Sachin, Namrata |
| Results | Units, labels, interactions, S4, QA summary, reproducibility | `CT5-T*` on synthetic data | Every push | Zeeshan |
| Mock-model proofs | Mock 1 and Mock 2 | `CT2-T12` | Every push from W6 | Nikhil, Sachin |
| Real-server | Attach, overflow, slots, timeout, `top_k`, P5, `GrammarLiveTest` | `CT3-T06`–`T09`, `T12`, `T13`, `CT2-T05` | At IC-0, W6, and on any lock or model change | Zeeshan |
| End-to-end | EXP-0, EXP-1 | `hp run` | IC-0, IC-2, before R5 | All |
| Human QA | 240 blind episodes | Tab 3 QA | W20–22 | Namrata; Zeeshan computes |

**Confirmed constraints:** CI on Ubuntu and Windows, under 60 s on CPU (spec §16.1); test doubles never enabled for collection (`REC_MOCK_IN_COLLECTION`).
**Rule for every contract:** a contract is accepted when every unblocked test passes on both CI platforms and every blocked test has later passed (CT-1 §15 and equivalents).

---

## 8. Task Ownership Matrix

| Phase | Zeeshan | Sachin | Nikhil | Namrata |
|---|---|---|---|---|
| R0 | Python skeleton, CT-1 parity, service core, mock, OpenAPI v0, Week-2 smoke, P5 test, candidate registry | Repo, CI, CT-1 Java, stub, client, supervisors, `hp services` | `smoke_toy`, prompt list, CT-2 records start | Panel shell, Tab 1, probe item draft |
| R1 | Hospital YAML; item review; confirmations | Smart-Home YAML; contract freeze admin | CT-2 records, prompts, parser flags, fault set, Files/Calendar YAMLs | Item definitions, Inventory/Ledger YAMLs |
| R2 | Score, jobs, LLMOps, analysis skeleton | Run service, runner, cache, storage, CLI | `hp-mech`, `TaskGenerator`, `StateOracle`, `FilesEnv`, `EpisodeRunner` | `PrefixExtractor`, `ProbeEngine`, event bus, Tab 2 |
| R3 | Benchmark, consistency method, power sim, prereg | Experiment files, EXP-1 runs | EXP-1 harness support | Tabs 3, 5; EXP-1 probes |
| R4 | Roster, Hospital world, BFCL pilot, full analysis, prediction API | Smart-Home world, merge/freeze, EXP-2 runs | Calendar world | Inventory, Ledger worlds; Tabs 4–6; QA tooling |
| R5 | Monitoring analyses, QA agreement | Collection runs, merge, freeze | Oracle fixes | Probe battery, QA workflow |
| R6 | Final statistics, artifact | Independent rerun | Paper | Final dashboards |
| R7 | Demo support | Release | Docs | Tab 6 demo |

---

## 9. Decision and Confirmation Schedule

### 9.1 Derived rules to confirm in R1 (by W3)

| Contract | Rules | Confirmer(s) |
|---|---|---|
| CT-2 §12 | D1–D5 (step-limit order, overflow scoring, atomic tool calls, constraint kind per model, oracle once) | Nikhil |
| CT-3 §6 | 6.1–6.8 (`request_id` placement, retries, model check, no queueing, score input, batch caching, job states, `supports_system_role`) | Sachin, Zeeshan, Namrata, Nikhil |
| CT-4 §6 | 6.1–6.7 (one prefix per task, item values, record points incl. `steps_on_gold_prefix`, storage behaviour, cache rules, `lineage`/`param_b`, run-manifest recording) | Namrata, Nikhil, Sachin, Zeeshan |
| CT-5 §7 | 7.1–7.10 (interaction formula, τ cells, QA agreement, S3 name, cost columns, artifact ID, run triggers, gate exit codes, demo isolation, job-stream resume) | Zeeshan, Sachin, Namrata |

**All of these rules were confirmed on 2027-01-02 by Zeeshan**, for every confirmer named.

### 9.2 Open items and their deadlines (decided 2027-01-02)

All decided on 2027-01-02 by Zeeshan. The tasks still have to carry them out.

| Item | Closed by task | Week | Blocks if late | Decision |
|---|---|---|---|---|
| CT-1 OD-5, CT3-OP-2, CT3-OP-3, CT3-OP-4 | R0-Z6, R0-Z7 | W2 | Lock fixtures, attach, overflow test, P5 decision | No extra lock fields; prompt tokens only; ε = 0, one at a time |
| CT-1 OD-6, CT2-OP-7 | R1-N2 | W4 | Prompt freeze, every hash | Seven components, CT-1 §8.2. Texts to be written |
| CT2-OP-3 (S4 structure) | R1-A3 | W4 | S4 YAMLs | 10 templates × 5, tiers 3/4/3, 6 to 8 tools |
| CT4-OP-2, CT5-OP-1 (item scoring, P5 feature) | R1-M1 | W4 | `ProbeEngine` values | CT-4 §4.1, provisional until compared with spec §11; `f_p5_logprob_gap` |
| CT4-OP-3 (score caching) | R0-Z7 / R2-S3 | W5 | P5 cache behaviour | Not cached |
| CT-1 OD-4, CT3-OP-1, CT2-OP-2 | R3-Z1 | W6 | **Any collection run** | Rules fixed. **Values need the W6 benchmark** |
| CT-1 OD-3, CT4-OP-5, CT3-OP-7 | R3-Z2 | W8 | Multi-machine merge | One machine per model, otherwise a consistency record, CT-4 §4.5 |
| CT-1 OD-7, CT5-OP-4 | R3-S1 | W7 | `hp run`, gates | CT-1 §10.4 |
| CT-1 OD-2, CT5-OP-5 | R4-Z1 | W9 | τ, roster validation | Provisional 6 + 2, CT-1 §11.1. Final in W9 |
| CT5-OP-2 (S4 aggregation, soundness) | R4-Z4 | W16 | S4 evaluation | Mean over four core worlds; S4 descriptive |
| CT5-OP-3 (exit code for paused/cancelled) | R2-S5 | W6 | CLI behaviour | Exit code 6 |
| CT5-OP-6 (Tab 6 artifact) | R6 | W30 | Demo | M1 or M2 per mechanism at m = 20, CT-5 §5.2 |
| CT-1 OD-10 (interaction formula, pending 7.1) | R1-A1 | W3 | `interactions.parquet` | `interactions.parquet`, CT-5 7.1 |

---

## 10. Risks and Blockers

| ID | Risk | Effect | Mitigation | Owner |
|---|---|---|---|---|
| K1 | Nikhil carries `hp-mech`, `EpisodeRunner`, oracle, generator, two worlds and prompts in W3–6 | W6 gate and IC-2 slip | **Approved:** Namrata writes `PromptParityTest` and the `GoldenMalformed100Test` cases; Sachin writes the fake runner (H9); `CalendarEnv` stays in R4. Nikhil keeps ownership and review | Zeeshan |
| K2 | R1 and R2 overlap (W3–4): building against contracts not yet frozen | Rework | Build against the drafted contracts; freeze at W3; change requests after that | All |
| K3 | Week-2 smoke shows the locked build cannot expose settings, or `top_k = 0` is not "disabled" | Attach or sampling definition changes | Fall back to launch-flag verification (CT-3 §3.2 step 5); raise a CT-1 change request for sampling | Zeeshan |
| K4 | `P5ScoringTest` fails | P5 cut | Planned path: remove `/v1/score`, expected counts without P5 (CT-3 §3.3, CT-4 §4.5) | Zeeshan |
| K5 | `max_tokens` not set by W6 | No collection can start | Benchmark is the top R3 task; nothing in R5 starts without it | Zeeshan |
| K6 | A model fails `GrammarLiveTest` with both `json_schema` and GBNF | That model has no Decoding B | Replace with a reserve at roster lock (W9) | Zeeshan |
| K7 | A world fails oracle validity or QA agreement below 95% | Runs regenerated | Oracle tests at each world's first build; QA scheduled W20–22 leaves one week before freeze | World owners, Namrata |
| K8 | Cross-machine consistency method not ready | Shards from laptop and Colab cannot merge | Collect each model on one machine until R3-Z2 closes | Sachin |
| K9 | The spec locks headline m at W13, but EXP-5 data is collected in W17–23 | m chosen without the data it depends on | **Decided:** lock at W13 on EXP-1 and a pilot probe subset with a pre-registered rule; EXP-9 applies the rule unchanged to EXP-5 | Zeeshan |
| K10 | Compute budget insufficient for R5 | Data freeze late | Measured budget at IC-3 (R4-A3); apply cut list §11 in order | Zeeshan, Sachin |
| K11 | `ARCHITECTURE.md` still shows superseded items | Wrong implementation | Implement CT-1 §16.4; Rec.: update `ARCHITECTURE.md` in R1 | Zeeshan |

**Note on K9.** Resolved by Zeeshan on 20 December 2026 (see the K9 row). The rule is recorded in `prereg.md`.

---

## 11. Corrected Scope-Reduction Cut List

The spec's list (§16.3) with CT-1 D-2 applied. Cut strictly in this order, only under compute or schedule pressure.

1. Optional BFCL (EXP-8).
2. S4 rollouts reduced. (The spec's "S4 probe pool halved" does not apply: no S4 probe pool exists, CT-1 §16.4.)
3. P5 and P5-dependent features.
4. EXP-6 reduced to 1 replicate (1,200 episodes).
5. Reserve model calibration.
6. Live Tab 6 demo replaced by a recorded run.

**Never cut:** the 72 core units, P1–P4 and P6, oracle QA, pre-registration, contract and round-trip tests, the SHA-256 data freeze.

---

## 12. Deliverables

| By | Working components | Documents |
|---|---|---|
| IC-0 (W2) | Skeleton, CI, CT-1 types in both languages, Python service core, stubs, supervisors, `hp services`, `hp smoke` | OpenAPI v0, `llama_cpp.lock`, Week-2 smoke record, P5 decision |
| IC-1 (W3–4) | CT-2 records | Contracts v1 (frozen), `prompts.yaml`, six world YAMLs, probe item definitions, parser flags, fault set |
| W6 | `hp-mech`, `EpisodeRunner`, `FilesEnv`, runner, cache, storage, CLI core, `ProbeEngine`, event bus, Tabs 1–2, jobs, LLMOps, analysis skeleton | Benchmark record, `max_tokens`, ready profiles |
| IC-2 (W8) | End-to-end World 1 | Experiment files, consistency method, `prereg.md` (hashed), power simulation |
| IC-3 (W16) | All worlds, merge/freeze, full analysis on synthetic data, prediction API, Tabs 3–6, QA tooling | Locked roster, τ, headline m, compute budget |
| IC-4 (W23) | Collected data | `data/freeze/MANIFEST.json`, tag `data-freeze-v1`, QA summary |
| W31 | Final analysis and artifact | Reproducibility record, paper draft |
| W40 | Demo-ready release | Release tag, documentation freeze |

---

## 13. Definition of Done (every task)

1. The behaviour matches the cited contract section; nothing outside it was invented.
2. The listed acceptance tests pass on Ubuntu and Windows CI.
3. A second member reviewed it (mandatory for `contracts/`, `hp-mech`, `hp-worlds`), or it was merged under the no-reviewer rule of CT-1 §16.2.
4. Any derived rule or open item the task closes is recorded in the contract by change request.
5. The individual plan of the owner is updated.

# Implementation Plan: Sachin Pakrashi

**Project:** Harness-Probe (28_CS_4G_17) · **Baseline:** 1.0 · **Plan date:** 19 December 2026
**Role:** Java backend, orchestration, storage, infrastructure · **Derived from:** `IMPLEMENTATION_MASTER_PLAN.md` (tasks R0-S*, R2-S*, R3-S1, R4-S*, and shared tasks)

---

## 0. How to Use This Plan

- **Interfaces** come only from CT-1 to CT-5. Section references are given as `CT-n §x`. Do not add fields, codes or endpoints. If something is missing, raise a change request.
- **Sequencing and ownership** come from the master plan. Task IDs (`R0-S3` and so on) are the master plan's.
- **Confirmed** means stated by the register, a contract, the specification or `ARCHITECTURE.md`. **Rec.** means a recommendation of this plan: you may rename, split or change it, and you record the change here.
- **Status of the contracts:** drafted, frozen at IC-1 (W3). Derived rules you must confirm are in §9.

**Decisions that shape this plan (approved 19 Dec 2026)**

| # | Decision |
|---|---|
| P-1 | CT-1 error-code names win. CT-4 now uses `REC_PK_DUPLICATE`, `CMP_REUSE_INELIGIBLE` and the existing `REC_S4_PROBE` |
| P-2 | You provide a `RunService` API used by both the CLI and the Panel, and a read-only query API on `ParquetStorageService` for Tabs 3–5. Namrata writes all web controllers, views and `RunEventBus`. You write no UI code; she writes no SQL against the stores |
| P-3 | `InferenceClient` is the only Java client of `hp-python`: health, status, attach, detach, generate, score, jobs and the job event stream. `ProbeEngine` (Namrata) and the Tab 5 proxy use it |
| P-4 | Classes named in the documents are confirmed. Helpers are described by responsibility and marked Rec. No field lists beyond the contracts |

---

## 1. Scope

### 1.1 Yours

| Area | Components | Master plan tasks |
|---|---|---|
| Build and CI | Repository, Maven parent, module skeleton, Enforcer, ArchUnit, CI | R0-S1, R0-S2 |
| Shared Java types | CT-1 types, canonical JSON, hashes, config loaders; OpenAPI DTOs; `hp-contracts` module | R0-S3 |
| Inference plumbing | `ScriptedInferenceStub`, `InferenceClient`, `PythonServiceSupervisor`, `LlamaServerManager` | R0-S4 to R0-S6 |
| Orchestration | `RunService`, `RolloutBatchRunner` | R2-S1, R2-S2 |
| Storage | `CacheService`, `ParquetStorageService` (write, export, manifest, query API) | R2-S3, R2-S4 |
| CLI | All Picocli commands, exit codes | R0-S6, R2-S5, R4-S2 |
| Data integrity | `hp validate`, `hp merge`, `hp freeze` | R2-S5, R4-S2 |
| Configuration | `configs/experiments/EXP-0..9.yaml` | R3-S1 |
| World | `OodSmartHomeEnv` and `configs/worlds/ood_smarthome.yaml` | R1-A3, R4-S1 |
| Operations | Week-2 and Week-6 support, EXP-1 and EXP-2 runs, compute budget, R5 collection, merge, freeze, Week-31 independent rerun | R0-Z6, R3-Z1, R3-A1, R4-A1, R4-A3, R5, R6 |
| Reviews | CT-2 records (Nikhil), `hp_inference` (Zeeshan), `OodHospitalEnv`, Panel backend (Namrata) | — |

### 1.2 Not yours (do not build)

| Item | Owner | Your touchpoint |
|---|---|---|
| `hp-mech`, `EpisodeRunner`, `TaskGenerator`, `StateOracle`, worlds 1–2 | Nikhil | `RolloutBatchRunner` calls `EpisodeRunner` |
| `ProbeEngine`, `PrefixExtractor`, `CostRatioTracker`, worlds 3–4 | Namrata | She calls `InferenceClient`, `CacheService`, `ParquetStorageService` |
| Panel controllers, Tabs 1–6, `RunEventBus`, QA UI | Namrata | She calls `RunService` and the query API, and subscribes to your run events |
| Python service, LLMOps, analysis, predictors | Zeeshan | You call it through `InferenceClient`; you hand it Parquet |
| Statistics of any kind | Zeeshan | Java never recomputes them (CT-1 §14) |

---

## 2. Module and Package Map

Packages and classes in plain text are **Confirmed** (`ARCHITECTURE.md` §6.1). Placements marked Rec. are yours to decide.

| Module | Package | Your classes | Notes |
|---|---|---|---|
| `hp-contracts` | `edu.hp.contracts` | CT-1 enums, identifiers, provenance; OpenAPI-mirrored DTOs; module build | `Task`, `GoldStep`, `ToolDef`, `ParamDef`, `ToolObs`, `OracleResult`, `MechanismConfig`, `SandboxEnv`: content by Nikhil, you review. `EpisodeLogRecord`, `ProbeRecord`, `UnitRow`: Rec. you write them from CT-4 §4.1–4.2 and CT-5 §5.1 column tables; Nikhil, Namrata and Zeeshan review their own |
| `hp-worlds` | `edu.hp.bench.ood` | `OodSmartHomeEnv` | |
| `hp-engine` | `edu.hp.client` | `InferenceClient`, `ScriptedInferenceStub` | Rec. placement |
| `hp-engine` | `edu.hp.runtime` | `PythonServiceSupervisor`, `LlamaServerManager` | Rec. placement |
| `hp-engine` | `edu.hp.rollout` | `RolloutBatchRunner`; `RunService` (Rec. placement) | `EpisodeRunner` is Nikhil's, same package |
| `hp-engine` | `edu.hp.cache` | `CacheService` | |
| `hp-engine` | `edu.hp.store` | `ParquetStorageService` | |
| `hp-app` | `edu.hp.cli` | Picocli commands | `edu.hp.web` is Namrata's |

Layering (Confirmed, enforced by ArchUnit): `hp-app → hp-engine → (hp-mech, hp-worlds) → hp-contracts`. No Spring in `hp-mech` or `hp-worlds`.

---

## 3. Components

Each component lists: purpose · location · implementation steps in order · inputs and outputs · contracts · dependencies · errors and edge cases · tests · acceptance.

### C1. Repository, Build and CI (R0-S1, R0-S2) · Weeks 1–2

**Purpose.** Give the team a buildable repository on day 3 and a CI that fails on contract drift.

**Location.** Repository root, `pom.xml`, five module `pom.xml` files, CI workflow, `.gitignore`.

**Steps**
1. Agree the layout in master plan §2.1 with the team (R0-A1).
2. Maven parent with `dependencyManagement` pinning the versions in `ARCHITECTURE.md` §2; Enforcer rules for version pins and the GPL ban.
3. Five modules with the dependency directions above; empty packages per §2.
4. ArchUnit tests: layering; no Spring in `hp-mech`, `hp-worlds`; no Java client of port 8081 (half of `CT3-T14`).
5. CI on Ubuntu and Windows: `mvn verify` (JUnit, Enforcer, ArchUnit), Python jobs added with Zeeshan (pytest, ruff, mypy), OpenAPI drift job (`CT3-T01`).
6. `.gitignore`: `data/`, `configs/local.yaml` (Confirmed git-ignored), build outputs. Rec.: `bin/` binaries tracked by checksum only, not committed.
7. Rec.: Spring Boot default logging (Logback) configured once in `hp-app` (see §6).

**Edge cases.** Windows path handling in tests; CI must not need a GPU or network models.

**Tests and acceptance.** `mvn verify` green on both platforms; CI wall time under 60 s on CPU (Confirmed, spec §16.1); an intentional upward dependency fails ArchUnit.

### C2. CT-1 Types, Canonical JSON, Hashes, Config Loaders (R0-S3) · Weeks 1–2

**Purpose.** One Java definition of every shared identifier, enum, provenance field and config file. Everyone else depends on it (handoff H1).

**Location.** `hp-contracts` (`edu.hp.contracts`); fixtures in `contracts/fixtures/ct1/`.

**Steps**
1. Enums exactly as CT-1 §5, including `failure_reason` with the five values (CT-2 §9) and the probe `config_id` rule table.
2. Identifiers and formats (CT-1 §4.1): `run_id`, `analysis_id`, `task_id`, `prefix_id`, `episode_id`, `unit_id`, `model_id`, `exp_id`. Generators for `run_id` and `analysis_id`. Validators raise `REC_ID_INVALID`. Never parse an ID to drive behaviour (opaque-ID rule).
3. Canonical JSON writer (CT-1 §7.3): sorted keys by code point, no whitespace, decimal fields as six-digit strings, minimal escapes. Rec.: a single helper used by every hash.
4. Hashes: `episode_id` (CT-1 §4.1), `comparability_key` (CT-1 §7.2), `prompts_sha256` (CT-1 §8.3). Hash = lowercase hex SHA-256.
5. Shared golden vectors with Zeeshan (H2). Commit them under `contracts/fixtures/ct1/`.
6. Provenance record with the 15 columns (CT-1 §6.1). Rec.: a factory that fills all 15 from the active runtime profile, lock, `local.yaml` and the attach result, so no caller builds provenance by hand.
7. `task_seed` function (CT-1 §4.5).
8. Config loaders for `models.yaml`, `gpu_profiles.yaml`, `llama_cpp.lock`, `prompts.yaml`, `sampling.yaml`, `local.yaml`, `experiments/*.yaml` with the CT-1 §13 codes. Reject unknown fields and enum values (CT-1 §14). Report all failures in one pass. Never default or coerce.
9. `MechanismConfig` table (CT-1 §8.1) with `REC_CONFIG_ID_INVALID`. (Record content: Nikhil.)

**Inputs/outputs.** YAML files in, immutable records out.

**Edge cases**
- `max_tokens: null` loads, but blocks any collection run (`CFG_SAMPLING_UNCONFIRMED`).
- A `pending_benchmark` or `collection_allowed: false` profile loads but cannot be selected for collection (`CFG_PROFILE_PENDING`, `CFG_PROFILE_NOT_COLLECTABLE`).
- `candidate` models allowed only before roster lock; roster validation runs on demand (CT-1 §11.1).
- No `gpu_profile` anywhere.
- `smoke_toy` valid only with EXP-0; `bfcl_mt` only with EXP-8 and `split = s4`.

**Tests.** `CT1-T01`, `T02`, `T03`, `T08`, `T10`, `T13`, `T14`, `T15`, `T16` (Java side), plus parity runs with Zeeshan's pytest suite on the same fixtures.
**Acceptance.** Golden vectors identical in Java and Python; every invalid fixture fails with its expected code.

### C3. OpenAPI DTOs (R0-S3, after R0-Z5) · Week 2

**Purpose.** Java mirror of `contracts/openapi/inference.yaml`.

**Steps.** Generate or hand-write DTOs from the committed file (Rec.: generation, so drift is mechanical). Add the DTO-versus-schema test.

**Tests.** `CT3-T01` (DTO part). **Acceptance.** Any field, type or required-flag difference fails CI.

### C4. `ScriptedInferenceStub` (R0-S4) · Week 2

**Purpose.** Lets Nikhil, Namrata and you build and test without a model (H3). Required for mock proofs (`CT2-T12`).

**Steps**
1. Same Java interface as the real client for generate and score (so callers swap it by configuration).
2. Scripts: per request, return a given `text`, `finish_reason`, token counts and `server_fingerprint`.
3. Fault injection: `BUSY`, `SERVER_UNREACHABLE`, `TIMEOUT`, `CONTEXT_OVERFLOW`, `CONSTRAINT_REJECTED`, `finish_reason = error`.
4. Deterministic selection by request content, so Mock 1 can fault "the 20 lowest-hash tasks per unit" (spec §16.1).
5. Rec.: a batch mode that serves `generate_batch` items, for Namrata until H10.
6. Records it produces carry `execution_mode = mock` (CT-1 §6.2).

**Acceptance.** Used by `CT3-T05`, `CT2-T01`, `CT2-T12`, `CT4-T06`, `CT5-T02`, `CT5-T03`. Never selectable for a collection run.

### C5. `InferenceClient` (R0-S5, extended in R2) · Weeks 2–5

**Purpose.** The only Java client of `hp-python` (P-3).

**Steps**
1. Transport: HTTP/1.1 JSON to `127.0.0.1:9100`; headers `Authorization: Bearer <HP_API_TOKEN>`, `X-HP-Contract: 1`; `request_id` UUID in the body for POST and the query for GET (CT-3 §3.1, derived rule 6.1).
2. Endpoints in order of need: health, status, attach, detach (W2) → generate (W2) → score, jobs submit/status/result/cancel (W5) → job event stream consumer (W5).
3. Error envelope parsing into typed errors carrying `code`, `retryable`, `details`.
4. Retry policy (CT-3 §3.1): retry only `BUSY`, `SERVER_UNREACHABLE`, `TIMEOUT` and a 200 with `finish_reason = error` (C3-D-3); waits 1 s, 4 s, 16 s; same `request_id`; four attempts at most. Never retry the others.
5. On exhaustion, raise an infrastructure failure that `RunService` turns into `FAILED_INFRA` (CT-2 §8.6, CT-5 §5.3).
6. `CONTEXT_OVERFLOW` is returned to the caller as a distinct outcome so `EpisodeRunner` can end the episode as `context_overflow` (CT-2 §8.6). It is not an infrastructure failure.
7. Job event stream: consume `text/event-stream`, deliver events in order, forward `Last-Event-ID` on reconnect (CT-5 derived 7.10).

**Edge cases**
- Duplicate job creation on a retried submit is possible; callers must not assume exactly-once (CT-3 §3.4).
- In-flight calls during a Python restart get `SERVER_UNREACHABLE` and follow the retry policy.
- Never log the token (CT-3 §3.1).
- `max_tokens = null` is rejected by Python with `BAD_REQUEST`; do not send it.

**Tests.** `CT3-T02` (client side), `CT3-T05`; job tests against `MockLlamaServer`-backed service in integration.
**Acceptance.** Retry timings and counts exact; non-retryable codes never retried; exhaustion yields `FAILED_INFRA` and no episode row.

### C6. `PythonServiceSupervisor` (R0-S6) · Week 2

**Purpose.** Launch, monitor and restart `hp-python`.

**Steps**
1. Generate a fresh `HP_API_TOKEN` per Java launch (Confirmed); pass it by environment only.
2. Launch `python -m hp_inference --port 9100 --data-dir <path>` in the locked `uv` environment.
3. Poll `GET /v1/health` every 5 s; three consecutive misses → restart, then ask `LlamaServerManager` to re-attach.
4. Stop cleanly on `hp services stop` and on Java exit.

**Edge cases.** Port 9100 already in use; Python missing from the `uv` environment (exit code 3); restart while a run is `RUNNING` (calls fail as `SERVER_UNREACHABLE` until re-attach).
**Tests.** `CT3-T11` with mock processes. **Acceptance.** Kill Python during a stub run: it restarts and re-attaches; the run continues or fails per the retry policy.

### C7. `LlamaServerManager` (R0-S6) · Week 2

**Purpose.** Run exactly one `llama-server` with the selected runtime profile.

**Steps**
1. Compare `bin/<platform>/llama-server --version` with `llama_cpp.lock`; refuse on mismatch (`LOCK_MISMATCH`, exit 2).
2. Stop any running instance before loading a different model.
3. Launch on `127.0.0.1:8081` with flags from the typed runtime-profile fields only (CT-1 §12.2): slots, `ctx_per_slot`, cache types, flash attention, GPU layers, model path from `models_dir` + `gguf_file`.
4. Call `POST /v1/runtime/attach` with the expected model hash, release tag, version string and launch settings (CT-3 §3.2). Store the returned `server_fingerprint` for provenance and the cache key.
5. On process exit: restart up to 3 times with exponential backoff; exhaustion pauses the run and marks it `FAILED_INFRA`.
6. Detach and stop on model change or shutdown.

**Edge cases**
- `ATTACH_MISMATCH` (409): never retried; report the listed fields; exit code 2 (configuration mismatch).
- A restart with the same setup must give the same fingerprint (C3-D-1), so cached work is reused.
- Java never sends HTTP to 8081 (ArchUnit + network test, `CT3-T14`).

**Tests.** `CT3-T06`, `CT3-T11` (with Zeeshan on a real server for T06).
**Acceptance.** `hp services start` brings up both processes on `cpu_smoke`; changing any launch setting changes the fingerprint.

### C8. `RunService` (R2-S1) · Weeks 3–5

**Purpose.** Own runs: states, commands, transitions, events source, persistence, restart handling (CT-5 §5.3).

**Steps**
1. Run record in `data/hp_control.db` with at least the CT-5 §5.3 fields (`run_id`, `exp_id`, state, times, `execution_mode`, `--no-cache`, `git_commit`, profiles, last error). Table layout: yours (Rec.).
2. States and transitions exactly as the CT-5 §5.3 table; refuse others with `RUN_TRANSITION_INVALID` and no change.
3. Commands `start`, `pause`, `resume`, `cancel` with the effects in CT-5 §5.3 (pause lets in-flight work finish; cancel discards in-flight work).
4. Start checks: experiment file valid; `depends_on` satisfied; services ready; for collection runs: clean tree, collectable profile, confirmed sampling (CT-1 §13).
5. Work planning from the experiment file: the expected keys (CT-1 §4.3), minus keys already stored (CT-4 §4.3 resume rule) and minus reused rows (CT-4 C4-D-4).
6. Event source for `RunEventBus`: `snapshot` data, `state_changed`, `error`, `gate_result`, `progress`, `gauges` (CT-5 §5.3). Persist `state_changed`, `error`, `gate_result` with strictly increasing `event_id` per run. Namrata builds the SSE side (P-2).
7. Restart handling: on Java start, runs in `QUEUED` or `RUNNING` become `PAUSED` with an error event (CT-5 derived 7.7).
8. Internal defect (exception in world, oracle or mechanism code): pause, emit `INTERNAL_DEFECT` with experiment, task and component, discard the in-flight episode (C5-D-2).
9. Completion: when all expected work is stored, evaluate `pass_gates`, emit `gate_result` events, set `COMPLETED` (a failed gate still completes; exit code 5).
10. Trigger Parquet export at checkpoints, pause and completion (CT-4 §4.3).
11. Continuation after `FAILED_INFRA` or `CANCELLED` creates a new run with a new `run_id` (C5-D-1).

**Edge cases.** Pause during the last episode; cancel while `QUEUED`; resume after a crash with half an episode in flight (discarded, re-run); EXP-9 (`kind: analysis`) runs as an `analysis` job, not a rollout (CT-1 §10.1).
**Tests.** `CT5-T01`, `CT5-T02`, `CT5-T03`, `CT5-T16` (with C12).
**Acceptance.** Every allowed and refused transition tested; restart leaves no `RUNNING` runs; resume creates no duplicates.

### C9. `RolloutBatchRunner` (R2-S2) · Weeks 4–6

**Purpose.** Schedule episodes; contains no loop rules (CT-2 §3).

**Steps**
1. For each planned episode key: build the task (via Nikhil's `TaskGenerator`), a **fresh world instance**, the `MechanismConfig`, model, sampling and `replicate_id`; call `EpisodeRunner` (CT-2 §3).
2. Virtual threads; at most `slots` model calls in flight (Confirmed, `ARCHITECTURE.md` §11.3).
3. Pass the episode outcome to `ParquetStorageService` for an atomic write (episode + turns, CT-4 derived 6.4).
4. Report progress and gauges to `RunService`.
5. On an infrastructure failure from `InferenceClient`: stop dispatching, let `RunService` mark `FAILED_INFRA`; write no row for the failed episode.
6. Until Nikhil's `EpisodeRunner` exists (H9): Rec. a fake runner returning canned outcomes (master plan risk K1).

**Edge cases.** Never share a world instance between threads (`CT2-T11`); pause stops new dispatch only; seed per episode is `task_seed` (CT-1 §9).
**Tests.** `CT2-T11`, `CT3-T08` (stub), mock proofs `CT2-T12` with Nikhil.
**Acceptance.** Mock 1 gives Δparser = +0.400 ± 0.005; Mock 2 inside its 99% interval (spec §16.1).

### C10. `CacheService` (R2-S3) · Weeks 3–5

**Purpose.** Content-addressed response cache in SQLite, used only by Java (CT-4 §4.3).

**Steps**
1. Identity: SHA-256 of canonical JSON of `model_id`, model SHA-256, post-fold messages, constraint hash, sampling parameters, `replicate_id`, `server_fingerprint`. Constraint hash = SHA-256 of canonical JSON of the constraint object (derived 6.5).
2. Lookup before every generate call (rollouts) and before submitting `generate_batch` items (only misses are submitted; CT-3 derived 6.6).
3. Store the CT-3 §3.3 response (`text`, `finish_reason`, tokens, `timings`, `server_fingerprint`); never modify an entry; never cache `finish_reason = error`.
4. On a hit, return the original reply; callers record `from_cache = true` and original tokens (CT-4 C4-D-2).
5. `--no-cache`: skip lookup (whether to write is yours; record the choice).
6. `/v1/score` results are never cached (CT4-OP-3, decided 2027-01-02).
7. Identical requests across probe families are made once (register §2); the cache is the mechanism Namrata relies on for P1 reusing P3 `schema_B`.

**Edge cases.** Concurrent identical misses from two threads (Rec.: one request per identity in flight); replicate 0 and 1 never share entries.
**Tests.** `CT4-T05`, `CT4-T06`. **Acceptance.** Changing any one identity input changes the key; error replies never cached.

### C11. `ParquetStorageService` (R2-S4, query API in R3–R4) · Weeks 3–8

**Purpose.** Durable record in DuckDB, Parquet export with manifest, and read-only queries for the Panel (CT-4 §4.3, P-2).

**Steps**
1. DuckDB tables for `episodes`, `episode_turns`, `probes`, `qa_ratings` with exactly the CT-4 §4.1, §4.2, §4.4 columns (names and physical types: yours, C4-D-5).
2. Immediate atomic write: one episode with all its turns, or one probe item, per transaction. Identical duplicate key → no-op; different content → `REC_PK_DUPLICATE`.
3. Write-time checks: 15 provenance columns non-null (`REC_PROVENANCE_MISSING`), mandatory columns (`REC_COLUMN_NULL`), `config_id`/`state`/`mechanism` agreement (`REC_CONFIG_ID_INVALID`), no S4 probe (`REC_S4_PROBE`), derived rows with zero tokens and a source (CT-4 §4.1).
4. `lineage` and `param_b` written into `episodes` and `probes` from `models.yaml` (CT-1 D-4, CT-4 derived 6.6).
5. Export at checkpoint, pause, completion: whole files to a temporary directory, rows sorted by key, Zstd Parquet, `manifest.json` with SHA-256 and row counts and the CT-4 §4.5 information, then atomic rename. No partitioning.
6. QA ratings: written to SQLite as given (Namrata's UI calls you), exported as `qa_ratings.parquet`.
7. Query API (read-only) for Tabs 3–5: episode list with filters (model, world, config, `failure_reason`), transcript of one episode, probe results and token totals, `units.parquet` and other analysis tables. Rec.: agree method signatures with Namrata by W5.
8. Hide oracle verdict fields from the QA view queries (CT-4 §4.4).
9. Run manifest: record per-model constraint kind and `supports_system_role` at verification (CT-4 derived 6.7).

**Edge cases.** Crash mid-episode (no partial row); cancelled export (previous export intact); two exports of the same state give identical bytes; reused EXP-3 rows never copied (C4-D-4).
**Tests.** `CT4-T01`, `T02`, `T03`, `T07`, `T08`, `T10`, `T15` (query side); `ParquetRoundTripTest` with Zeeshan (R2-A1).
**Acceptance.** Python analysis runs with only Parquet present (`CT4-T09` passes on your exports).

### C12. CLI (R0-S6, R2-S5, R4-S2) · Weeks 2–16

**Purpose.** Picocli commands sharing `hp-engine` services (spec §14).

| Command | Week | Calls |
|---|---|---|
| `hp services start|stop|status` | 2 | Supervisors |
| `hp smoke --model <id> --gpu-profile <id>` | 2 | Supervisors, `model_smoke` job |
| `hp generate --all --verify-oracle` | 5 | Nikhil's `TaskGenerator` and oracle tests |
| `hp rollout`, `hp calibrate`, `hp probe`, `hp run EXP-<n>` | 5–6 | `RunService` |
| `hp analyze` | 6 | `analysis` job via `InferenceClient` |
| `hp validate` | 6 | C13 |
| `hp merge --from <dirs>`, `hp freeze` | 12–16 | C13 |
| `hp panel --port 9090` | 2 | Starts Namrata's Panel |

- Common flags `--dry-run`, `--no-cache`, `--data-dir` (Confirmed).
- `--gpu-profile` in the spec names a runtime profile (CT-1 D-8). Rec.: keep the flag name, resolve it as a runtime-profile ID.
- One controller process at a time: refuse to start if another `hp.jar` holds the data directory (Confirmed rule; mechanism Rec.: a lock file).
- Exit codes per CT-5 §5.3, precedence 2, 4, 3, 5, 6 (derived 7.8). A paused or cancelled run exits with 6 (CT5-OP-3, decided 2027-01-02).

**Tests.** `CT5-T16`. **Acceptance.** Each command returns the documented exit code class.

### C13. `hp validate`, `hp merge`, `hp freeze` (R2-S5, R4-S2) · Weeks 6–16

**Purpose.** Integrity of datasets (CT-4 §4.5).

**Steps**
1. `hp validate`: every check in the CT-4 §4.5 table, all failures in one pass, never repair; completeness against experiment files (expected counts with and without P5; reuse subtracted).
2. `hp merge`: checksums → one `comparability_key` per model → identical-row dedup or abort (`MRG_ROW_CONFLICT`) → `prompts_sha256` check → write to a new directory atomically. Refuse merging one model's shards from different `machine_id` values unless a passing record exists in `data/consistency/` with the same `comparability_key` (CT-4 §4.5, decided 2027-01-02).
3. `hp freeze`: only on a validated, complete merge; write `data/freeze/MANIFEST.json` with the CT-4 §4.5 fields and the field names of the export manifest (the analysis compares its checksums with `data/parquet/`); tag `data-freeze-v1`; set files read-only; reject EXP-0 rows (`REC_SMOKE_IN_COLLECTION`) and mock rows.

**Tests.** `CT4-T11`, `T12`, `T13`, `T14`. **Acceptance.** Merge deterministic; sources untouched; writes after freeze fail.

### C14. Experiment Files (R3-S1) · Week 7

**Purpose.** `configs/experiments/EXP-0..9.yaml` per CT-1 §10, including the gate registry and `depends_on` of CT-1 §10.4 (CT-1 OD-7 and CT5-OP-4, decided 2027-01-02).

**Steps.** Author from spec §15 and CT-1 §10.2; EXP-1 uses `task_subset: first_n_by_task_index, n: 30`; EXP-6 declares reuse of EXP-3 replicate 0; EXP-9 `kind: analysis`; gates G1 and IC gates named with parameters; review with Zeeshan.
**Acceptance.** All files load; unknown gate or unsatisfied dependency stops `hp run` with `CFG_REFERENCE_UNRESOLVED`; `CT1-T04` green.

### C15. `OodSmartHomeEnv` (R1-A3, R4-S1) · YAML W4, implementation W9–16

**Purpose.** S4 external world (CT-2 §4.1). Reviewer: Zeeshan.

**Steps**
1. Author `configs/worlds/ood_smarthome.yaml` with the CT-2 §4.2 information (state schema, tools, error codes, templates with tiers, goals, protected records, gold trajectories). 10 templates × 5 instances: 3 of tier 1, 4 of tier 2, 3 of tier 3, and 6 to 8 tools (CT2-OP-3, decided 2027-01-02).
2. Implement against `SandboxEnv` (CT-2 §5.1): deterministic, in-memory; model mistakes return error observations, never exceptions (CT-2 §5.2); atomic tool calls (derived D3).
3. 50 tasks, all `split = s4`, seeds per CT-1 §4.5 (`world_index = 5`).

**Tests.** `CT2-T07` (Gold-Pass, Random-Fail, determinism, side effects), `CT2-T09`, `CT2-T11`.
**Acceptance.** Passes `hp generate --all --verify-oracle`. No probe rows ever exist for this world.

### C16. Operations

| When | Work | With |
|---|---|---|
| W2 | Real-server smoke: launch flags, attach, lock (R0-Z6) | Zeeshan |
| W6 | Benchmark support: VRAM, latency, slot and context values for pending profiles (R3-Z1) | Zeeshan |
| W8 | Run EXP-1 (R3-A1) | All |
| W9–12 | Run EXP-2; G1 (R4-A1) | Zeeshan analyses |
| W16 | Measured compute budget per machine (R4-A3) | Zeeshan |
| W17–23 | Run EXP-3, 4, 5 (with Namrata), 6, 7, optional 8; merge, validate, freeze (R5) | All |
| W24–31 | Independent rerun from a clean clone and the frozen archive (R6) | Zeeshan |

---

## 4. Implementation Sequence

`●` independent · `◐` needs another member first · `◆` integration point

| Week | Work | Waits on |
|---|---|---|
| 1 | ● C1 skeleton, CI; ● C2 enums, IDs, canonical JSON, hashes | — |
| 2 | ● C2 config loaders; ◐ golden vectors (Zeeshan); ● C4 stub; ◐ C3 DTOs and C5 client (OpenAPI v0, Zeeshan); ● C6, C7 supervisors; ● C12 `services`, `smoke`; ◆ **IC-0** (`hp smoke` on mock and real server) | OpenAPI v0, Python service core, `smoke_toy` (Nikhil) |
| 3 | ◐ review CT-2 records (Nikhil); ● C8 run states and persistence; ● C10 cache; ● C11 DuckDB tables and atomic writes; ◆ **IC-1** contract freeze | — |
| 4 | ● C8 commands, events source; ● C11 export and manifest; ◐ C15 YAML (S4 structure decision) | CT2-OP-3 |
| 5 | ◐ C5 score, jobs, event stream (Zeeshan's jobs API); ◐ C9 with fake runner, then real `EpisodeRunner`; ◐ C11 query API signatures with Namrata; ● C12 `rollout`, `run`, `generate` | H9, H10 |
| 6 | ● C13 `validate`; ◐ `ParquetRoundTripTest` (Zeeshan); ◐ mock proofs (Nikhil); ◆ **W6 Core Gate**; ◐ benchmark support | — |
| 7 | ● C14 experiment files | Zeeshan review |
| 8 | ◆ **IC-2** EXP-1 end to end | All |
| 9–16 | ◐ EXP-2 runs (roster W9); ● C15 implementation; ◐ C13 `merge` (consistency method W8), `freeze`; ● C11 remaining query API; compute budget; ◆ **IC-3** | Roster, consistency method |
| 17–23 | Collection, merge, freeze; ◆ **IC-4** | `max_tokens` (W6) |
| 24–31 | Independent rerun; ◆ **Reproducibility Gate** | Frozen data |

---

## 5. Handoffs

| # | Direction | What | Week |
|---|---|---|---|
| H1 | You → all Java | CT-1 types, hashes | 2 |
| H2 | You ↔ Zeeshan | Golden vectors | 2 |
| H3 | You → Nikhil, Namrata | `ScriptedInferenceStub` | 2 |
| H4 | Zeeshan → you | OpenAPI v0 | 2 |
| H5 | Nikhil → you | CT-2 records (you review) | 3 |
| H9 | Nikhil → you | `EpisodeRunner` | 5 |
| H10 | Zeeshan → you, Namrata | Jobs API and score | 5 |
| H11 | You → Namrata | Run events and `RunService` API | 5 |
| H12 | You → Zeeshan | Parquet exports per CT-4; until then Zeeshan's synthetic generator in `contracts/fixtures/ct4/`, whose schema checks your exports must also pass | 6 |
| H13 | Zeeshan → you | `max_tokens`, ready profiles, per-model constraint kind | 6 |
| — | You → Namrata | `ParquetStorageService` query API | signatures W5, full W16 |

---

## 6. Logging and Error-Handling Conventions

| Rule | Status |
|---|---|
| `request_id` appears in every log line about a Python call | Confirmed (CT-3 §3.1) |
| The bearer token is never logged, written to config, or exported | Confirmed (CT-3 §3.1) |
| Validation reports all failures with file or row key and code; never repairs | Confirmed (CT-1 §13) |
| Model mistakes are outcomes, never exceptions | Confirmed (CT-2 §10) |
| Infrastructure failure → `FAILED_INFRA`, never a `failure_reason` | Confirmed (CT-2 §8.6) |
| Logback via Spring Boot; `run_id` and `request_id` in the logging context; one log file per process under `data/` | Rec. |
| Error codes surfaced to CLI users with their exit-code class | Confirmed (CT-5 §5.3) |

---

## 7. Test Checklist (yours or shared)

| Contract | Tests |
|---|---|
| CT-1 | `T01`–`T04`, `T08`, `T10`, `T11`, `T13`–`T16` (Java side; parity with Zeeshan) |
| CT-2 | `T07`, `T09`, `T11` for Smart-Home; `T11`, `T12` shared with Nikhil |
| CT-3 | `T01`, `T02`, `T05`, `T06`, `T08`, `T11`, `T14` (Java side) |
| CT-4 | `T01`, `T02`, `T05`, `T06`, `T07`, `T08`, `T10`–`T14` |
| CT-5 | `T01`, `T02`, `T03`, `T16`; `T04` source side with Namrata |
| Other | `ParquetRoundTripTest` (with Zeeshan), ArchUnit, Enforcer |

---

## 8. Deliverables and Acceptance

| By | Deliverable | Accepted when |
|---|---|---|
| IC-0 (W2) | Skeleton, CI, CT-1 types, stub, client (runtime + generate), supervisors, `hp services`, `hp smoke` | `hp smoke` green on mock and real server; CI under 60 s on both platforms |
| IC-1 (W3) | Contracts v1 frozen with your confirmations | §9.1 rules confirmed |
| W6 | `RunService`, `RolloutBatchRunner`, cache, DuckDB, export, CLI core, `hp validate` | Tests in §7 for these components green; mock proofs green |
| IC-2 (W8) | Experiment files; EXP-1 executed | 120 episodes and 60 prefixes stored; `hp validate` clean |
| IC-3 (W16) | `OodSmartHomeEnv`, `hp merge`, `hp freeze`, full query API, compute budget | Oracle tests green; merge and freeze tests green |
| IC-4 (W23) | Merged, frozen dataset | `data-freeze-v1`; validation and completeness clean |
| W31 | Independent rerun | Identical tables and checksums |

---

## 9. Decisions and Open Items You Own or Track

### 9.1 Derived rules to confirm by W3 (all confirmed 2027-01-02 by Zeeshan)

| Rule | Contract |
|---|---|
| `request_id` in body (POST) and query (GET) | CT-3 6.1 |
| Retry count and same `request_id`; no exactly-once job creation | CT-3 6.2 |
| Java limits in-flight calls to slots; Python never queues | CT-3 6.4 |
| Java checks the cache before batch submission | CT-3 6.6 |
| Atomic episode writes, whole-file exports, no partitioning | CT-4 6.4 |
| Constraint hash, no caching of error replies, no explicit invalidation | CT-4 6.5 |
| `lineage` and `param_b` in both exports | CT-4 6.6 |
| Constraint kind and `supports_system_role` in the run manifest | CT-4 6.7 |
| Run triggers, pause semantics, restart to `PAUSED` | CT-5 7.7 |
| Failed gate keeps `COMPLETED`; exit precedence 2, 4, 3, 5, 6 | CT-5 7.8 |
| Demo rows kept out of collected data | CT-5 7.9 |
| Job-stream resume via `Last-Event-ID` | CT-5 7.10 |

### 9.2 Open items (all decided 2027-01-02 by Zeeshan)

The decisions are in [DECISIONS.md](../DECISIONS.md). Also new for the launcher: every `llama-server` start uses the fixed arguments of CT-1 §12.4.

| Item | Your role | Due |
|---|---|---|
| CT-1 OD-5, CT3-OP-2 (lock fields, readable launch settings) | Support Zeeshan; implement lock fields | W2 |
| CT2-OP-3 (S4 structure) | Co-owner with Zeeshan | W4 |
| CT4-OP-3 (score caching) | Owner | W5 |
| CT5-OP-3 (paused/cancelled exit code) | Owner | W6 |
| CT-1 OD-7, CT5-OP-4 (gates, `depends_on`) | Owner | W7 |
| CT-1 OD-3, CT4-OP-5 (cross-machine consistency) | Implement the merge check once Zeeshan defines the method | W8 |

---

## 10. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| R0 load: four teammates wait on your W1–2 output | Everyone starts late | Order: skeleton → CT-1 types → stub → client → supervisors. Ship each the day it compiles |
| `EpisodeRunner` late (H9) | Runner and mock proofs slip | Fake runner from W4 |
| Week-2 smoke changes the attach or lock design | Rework in C7 | Keep launch-setting verification behind one method; fall back to launch-flag comparison (CT-3 §3.2 step 5) |
| DuckDB and SQLite file locking on Windows | CI failures | Run storage tests on both platforms from W3 |
| Panel and CLI contention | Corrupted state | One-controller lock (C12) |
| Cross-machine merge method not ready | Shards cannot merge | Plan collection so each model runs on one machine until W8 |
| Compute budget short in R5 | Freeze late | Measure at IC-3; apply the master plan cut list in order |

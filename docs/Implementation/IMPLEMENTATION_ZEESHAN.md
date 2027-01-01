# Implementation Plan: Mohammad Zeeshan

**Project:** Harness-Probe (28_CS_4G_17) · **Baseline:** 1.0 · **Plan date:** 20 December 2026
**Role:** Python service, inference, LLMOps, statistical analysis, predictors; project approver · **Derived from:** `IMPLEMENTATION_MASTER_PLAN.md` (tasks R0-Z*, R2-Z*, R3-Z*, R4-Z*, shared tasks)

---

## 0. How to Use This Plan

- **Interfaces** come only from CT-1 to CT-5 (`CT-n §x`). Statistics and outputs are CT-5 §5.1–5.2; the API is CT-3. Do not add fields, codes, metrics or endpoints; raise a change request.
- **Sequencing and ownership** come from the master plan; task IDs are the master plan's.
- **Confirmed** = stated by the register, a contract, the specification or `ARCHITECTURE.md`. **Rec.** = recommendation of this plan, yours to change; record the change here or in `prereg.md`.
- **No result is assumed.** Targets such as ρ ≤ 0.20, ≥ 80% power or QA ≥ 95% are acceptance criteria, not achieved values.

**Decisions that shape this plan (approved 20 Dec 2026)**

| # | Decision |
|---|---|
| Z-1 | Probe **item** values are computed in Java by Namrata's `ProbeEngine` (register §2, CT-4 §4.1). You co-author the item scoring equations with her by W4 and do all aggregation (Q, features, ρ). Your only feature code path outside the analysis is `/v1/features/unit`, which must agree with the analysis (`CT5-T13`) |
| Z-2 | Statistical method details are fixed in `docs/prereg.md` before IC-2 (W8) and do not change afterwards. §4.A13 lists them with Rec. defaults |
| Z-3 | Headline m is locked at W13 on EXP-1 and a pilot probe subset, using a pre-registered rule; EXP-9 applies the same rule unchanged to EXP-5 (master plan K9) |
| Z-4 | You own the synthetic data generator in `contracts/fixtures/ct4/`: CT-4-exact Parquet plus known-answer files. Sachin's exports must pass the same schema checks |

---

## 1. Scope

### 1.1 Yours

| Area | Components | Master plan tasks |
|---|---|---|
| Python foundation | `uv` project, packages, CT-1 types and canonical JSON parity | R0-Z1, R0-Z2 |
| Service | `hp_inference`: auth, errors, runtime control, generate, score, jobs, event stream; OpenAPI v0 and drift | R0-Z3, R0-Z5, R2-Z1 |
| Inference integration | `llama_client.py`; `MockLlamaServer` | R0-Z3, R0-Z4 |
| Measurements | Week-2 smoke and lock; `P5ScoringTest`; Week-6 benchmark incl. `GrammarLiveTest`; cross-machine consistency method | R0-Z6, R0-Z7, R3-Z1, R3-Z2 |
| LLMOps and configuration | `hp_llmops`; `models.yaml` (candidates, roster lock), `gpu_profiles.yaml` values, `llama_cpp.lock`, `sampling.yaml` `max_tokens` | R0-Z8, R2-Z2, R4-Z1 |
| Analysis | `hp_analysis`: loading and invariants, effects and τ, features and ρ, baselines, predictors, splits, bootstrap, S4, interactions, cost ablation, QA summary, manifests, figures | R2-Z3, R4-Z4 |
| Predictor serving | Predictor artifact; `/v1/features/unit`, `/v1/predict`, `/v1/artifacts` | R4-Z4 |
| Design documents | `power_sim.py`; `docs/prereg.md` | R3-Z3, R3-Z4 |
| Test data | Synthetic generator and known answers (Z-4) | H12 |
| World | `OodHospitalEnv` (Java) and `configs/worlds/ood_hospital.yaml` | R1-A3, R4-Z2 |
| Optional | `hp_bfcl` and the W12 pilot | R4-Z3 |
| Later | τ lock (EXP-2), m lock (W13), compute budget, final statistics, final artifact, reproducibility gate | R4-A1–A3, R6 |
| Approvals and reviews | Cross-component decisions; reviews of CT-1 §4–7, `ParquetStorageService`, `OodSmartHomeEnv`, probe item definitions, `ProbeEngine` | — |

### 1.2 Not yours

| Item | Owner | Touchpoint |
|---|---|---|
| Java client, supervisors, run control, cache, storage, Parquet export, CLI | Sachin | You serve his `InferenceClient`; you read his exports |
| `hp-mech`, worlds framework, `EpisodeRunner` | Nikhil | Your Hospital world uses his framework; your service receives his post-fold messages unchanged |
| Item scoring, `ProbeEngine`, Panel, Tab 6 UI | Namrata | She sends item rows to `/v1/features/unit`; Tabs read your tables |
| Response caching | Sachin (Java) | Python caches nothing (CT-3 §1) |

---

## 2. Package Map

Confirmed names: the four packages, `llama_client.py`, `vram.py`, `power_sim.py`, `MockLlamaServer`, `P5ScoringTest`. Module files below them are **Rec.**

```
python/src/
├── hp_inference/
│   ├── app (FastAPI factory, auth and contract-header middleware, error handlers)
│   ├── models (Pydantic v2, mirrors inference.yaml; CT-1 enums and types)
│   ├── canonical (CT-1 §7.3 canonical JSON and hashes)
│   ├── routers: runtime, generate, score, jobs, predict
│   ├── jobs (runner, state machine, event log, SSE)
│   └── llama_client.py
├── hp_llmops/ (gguf reader, sha verifier, vram.py, system-role checker, smoke runner)
├── hp_analysis/
│   ├── io (manifest check, Parquet load, invariant checks)
│   ├── effects (Δ, τ, labels, reliability, regret)
│   ├── features (Q, f_p, ρ, cost ablation)
│   ├── models (baselines B0–B5, M1–M3)
│   ├── evaluate (splits S0–S4, bootstrap, LOMO, tables)
│   ├── interactions, qa
│   ├── outputs (atomic writer, analysis manifest, artifact writer)
│   ├── figures (matplotlib, Plotly)
│   ├── power_sim.py
│   └── __main__ (subprocess entry for the analysis job)
└── hp_bfcl/ (optional)
tests/ (pytest; MockLlamaServer lives here)
contracts/fixtures/ct4/ (synthetic generator, known answers)
```

---

## 3. End-to-End Flow

| Step | What happens | Contract |
|---|---|---|
| 1 | Java launches the service with `HP_API_TOKEN`; health polls every 5 s | CT-3 §3.2 |
| 2 | Java starts `llama-server`, calls attach; you verify and return `server_fingerprint` | CT-3 §3.2, C3-D-1 |
| 3 | `EpisodeRunner` calls `/v1/generate` per turn (via Java cache); you forward once to `llama-server` and return raw text, `finish_reason`, tokens, timings, fingerprint | CT-3 §3.3 |
| 4 | `ProbeEngine` submits `generate_batch` jobs and `/v1/score` | CT-3 §3.3–3.4 |
| 5 | Java stores rows and exports Parquet with a manifest | CT-4 §4.3 |
| 6 | Java submits an `analysis` job; your subprocess verifies checksums and invariants | CT-5 §5.1 |
| 7 | Analysis writes `data/analysis/<analysis_id>/` and `data/artifacts/<artifact_id>/` atomically | CT-5 §5.1–5.2 |
| 8 | Tab 6 sends item rows to `/v1/features/unit`, then features to `/v1/predict` | CT-5 §5.2 |

---

## 4. Components

### Part A: Service and Inference

#### A1. Python Foundation and CT-1 Parity (R0-Z1, R0-Z2) · Weeks 1–2

**Steps.** `uv` project with pinned dependencies (`ARCHITECTURE.md` §2); four package skeletons; pytest, ruff, mypy in CI (with Sachin); CT-1 enums as `Literal` types in strict Pydantic mode; canonical JSON and hashes per CT-1 §7.3; load Sachin's golden vectors from `contracts/fixtures/ct1/`.
**Edge cases.** Decimal fields as six-digit strings; no float in hashed objects; non-ASCII strings unescaped.
**Tests.** `CT1-T01`, `T10`, `T14`, `T15` (Python side). **Acceptance.** Byte-identical hashes with Java on every vector.

#### A2. Service Core (R0-Z3) · Weeks 1–2

**Steps**
1. Middleware: bearer token from `HP_API_TOKEN` → `UNAUTHORIZED`; `X-HP-Contract` → `CONTRACT_MISMATCH`; on every endpoint incl. health (CT-3 §3.1).
2. `request_id`: body for POST, query for GET (derived 6.1); echo in every response and log line; never log the token.
3. Error envelope and the 11 codes with fixed `retryable` values (CT-3 §3.1).
4. `GET /v1/health`, `GET /v1/runtime/status` (CT-3 §3.2).
5. `POST /v1/runtime/attach`: poll `llama-server` readiness until ready or timeout (`SERVER_UNREACHABLE`); read server properties and model SHA-256; compare with expected values; `ATTACH_MISMATCH` lists differing fields; compute fingerprint from the C3-D-1 object.
6. `POST /v1/runtime/detach`: idempotent; afterwards generate and score return `SERVER_UNREACHABLE`.
7. CLI entry `python -m hp_inference --port 9100 --data-dir <path>`.

**Tests.** `CT3-T02`, `CT3-T06` (real server, W2). **Acceptance.** Restart with the same setup gives the same fingerprint.

#### A3. `llama_client.py` and `/v1/generate` (R0-Z3) · Weeks 1–2

**Steps**
1. `httpx` client to `127.0.0.1:8081`; one upstream request per generate call; no retries, no caching.
2. Validate request: `model_id` equals the attached model (`ATTACH_MISMATCH`, derived 6.3); exactly one of schema or grammar under `constraint` (`BAD_REQUEST`); `max_tokens` not null (`BAD_REQUEST`).
3. Pass messages unchanged; sampling sent as received (`top_k = 0` as `0`); constraint passed as given.
4. Map results: `stop`/`length`; partial reply with upstream error → `finish_reason = error`; no reply → `SERVER_UNREACHABLE`; rejected grammar → `CONSTRAINT_REJECTED`; prompt over `ctx_per_slot` → `CONTEXT_OVERFLOW`; timeout → close the upstream connection, then `TIMEOUT`; no free slot → `BUSY` immediately, never queue (derived 6.2–6.4).
5. Response: `text`, `finish_reason`, `prompt_tokens`, `completion_tokens`, `timings`, `server_fingerprint`, optional `cached_prompt_tokens`.

**Tests.** `CT3-T03`, `T04`, `T07`, `T08`, `T09`. **Acceptance.** Text returned byte-identical to the upstream reply.

#### A4. `MockLlamaServer` (R0-Z4) · Week 1

**Purpose.** CPU-only test double for the service (Confirmed, never used for collection).
**Steps.** Minimal HTTP server imitating the upstream operations used in CT-3 §3.5 (chat completion, properties, tokenize, log-probabilities, slots); scripted replies and faults (slow, unreachable, grammar rejected, overflow, partial stream).
**Acceptance.** All service tests run in CI under 60 s without a GPU.

#### A5. OpenAPI and Drift (R0-Z5) · Week 2, frozen W3

**Steps.** Commit `contracts/openapi/inference.yaml` (OpenAPI 3.1) as v0 at IC-0; generate FastAPI's schema in CI and fail on any difference; Sachin mirrors DTOs. Add the CT-5 §5.2 endpoints as P3 stubs only when implemented (compatible addition, CT-3 §4.3).
**Tests.** `CT3-T01`.

#### A6. Week-2 Real-Server Smoke (R0-Z6) · Week 2

**Steps (with Sachin's supervisors on `laptop_6gb`)**
1. Pick and pin a `llama.cpp` release; write `llama_cpp.lock` (`release_tag`, `version_string`, extra fields → closes CT-1 OD-5).
2. Record exact upstream paths and the `json_schema` / GBNF parameter mapping (CT-3 §3.5).
3. Confirm `top_k = 0` disables top-k and same seed gives the same reply (`CT3-T13`).
4. Record which launch settings are readable for attach (closes CT3-OP-2).
5. Determine whether the context limit counts prompt only or prompt plus `max_tokens` (closes CT3-OP-3: prompt only).

**Acceptance.** Results written to a smoke record (Rec.: `docs/week2_smoke.md`); IC-0 passes.

#### A7. `/v1/score` and `P5ScoringTest` (R0-Z7) · Week 2

**Steps.** Request: messages up to the answer start, `target_text` (canonical gold call from Nikhil's renderer, N-2), optional seed. Tokenise `target_text` with the loaded model; request unconstrained per-token log-probabilities; return `tokens` (`token_id`, `token`, `logprob`), `logprob_kind = unconstrained`, `prompt_tokens`, fingerprint. A missing log-probability is `INTERNAL_ERROR`, never null.
**`P5ScoringTest`.** Run the five spec checks T1–T5 on a ≤ 1 B model; set ε for T3 (closes CT3-OP-4).
**Cut path.** If it fails: remove the path from `inference.yaml`; requests return `NOT_FOUND`; record the decision (CT-3 §3.3). Score results are not cached (CT4-OP-3, decided 2027-01-02). P5 is kept provisionally: T2 and T4 still have to be run.
**Tests.** `CT3-T12`.

#### A8. Jobs and Event Stream (R2-Z1) · Weeks 3–5

**Steps**
1. `POST /v1/jobs`, `GET /v1/jobs/{id}`, `/events`, `/result`, `/cancel` (CT-3 §3.4).
2. States `queued → running → succeeded | failed | cancelled`, forward only (derived 6.7).
3. Event log per job: sequence number, timestamp, type (state, progress, log), payload; SSE; honour `Last-Event-ID` while the job record exists (CT-5 derived 7.10).
4. `generate_batch`: items per CT-4 (sent by `ProbeEngine`); never more requests in flight than slots; failed items reported in the result; server unreachable → job `failed` with the same code. No caching.
5. `analysis`: launch `hp_analysis` in a separate subprocess with seed `20261102`; reads only `data/parquet/`; one at a time; cancel kills the subprocess and leaves no output (atomic rename).
6. `model_verify`: SHA-256 against registry, GGUF metadata, `supports_system_role`, VRAM estimate, readiness smoke (CT-3 §3.4). `model_smoke`: pass/fail with checks. `bfcl_pilot`: see A12 in Part D.
7. `/result` on an unfinished job → `BAD_REQUEST`; cancel on a finished job → no effect.

**Tests.** `CT3-T10`, `CT3-T11` (service side). **Handoff.** H10 to Namrata and Sachin by W5.

#### A9. `hp_llmops` (R2-Z2) · Weeks 3–5

**Steps.** GGUF header reader (`n_layers`, `n_kv_heads`, `head_dim`, `n_ctx_train`, chat template); SHA-256 verifier (`MODEL_HASH_MISMATCH`); system-role checker from the chat template; `vram.py` estimate (Rec.: model file size + KV cache = 2 × layers × KV heads × head dim × `ctx_per_slot` × slots × bytes of the cache type, + measured overhead; calibrated against Week-6 measurements); readiness smoke runner.
**Acceptance.** Estimates within the tolerance you record after the W6 benchmark.

### Part B: Configuration and Measurement

#### B1. Registry, Profiles, Sampling, Week-6 Benchmark (R0-Z8, R3-Z1, R4-Z1)

| Week | Work | Closes |
|---|---|---|
| 2 | Candidate `models.yaml` (role `candidate`, SHA-256, lineage, `param_b`) | — |
| 6 | Benchmark per candidate on each machine: VRAM, latency, throughput; `slots` and `ctx_per_slot` for `pending_benchmark` profiles; one `max_tokens` fitting the smallest collection profile; timeouts; `GrammarLiveTest` (1,000 samples, T = 0.8, 100% valid with normal stop) with `json_schema`, then GBNF fallback | CT-1 OD-4, CT3-OP-1, CT2-OP-2 |
| 9 | Lock 6 primary + 2 reserve, ≥ 4 lineages; models failing `GrammarLiveTest` both ways become reserves or are dropped | CT-1 OD-2, CT5-OP-5 |

**Acceptance.** `CT1-T09`, `T11`, `T13` green with real values; `CT2-T05` per model; constraint kind and `supports_system_role` recorded in the run manifest (CT-4 derived 6.7).

#### B2. Cross-Machine Consistency Method (R3-Z2) · by Week 8

**Purpose.** Required before merging one model's shards from different machines (CT-1 §7.1, OD-3; CT4-OP-5).
**Method (decided 2027-01-02, CT-4 §4.5).** Collect each model on one machine. If that is not possible, run the 80 EXP-2 tasks on both machines; the pair passes with at least 90% equal task outcomes and success rates within 0.05. The record goes to `data/consistency/` for `hp merge`.
**Acceptance.** Method and record format written; Sachin's merge check implemented against it.

### Part C: Analysis

#### C1. Synthetic Data Generator (Z-4) · Weeks 3–5

**Steps.** Generate `episodes.parquet` and `probes.parquet` with the exact CT-4 columns (incl. provenance, derived and reused probe rows, H0 rows with `mechanism = null`) and a manifest; parameters for planted Δ, noise, interaction and item values; answer files with the expected Δ, labels, regret, interaction and features; a schema checker shared with Sachin's export tests.
**Acceptance.** `CT4-T01` fixtures load; Sachin's exports pass the same checker (W6).

#### C2. Loading, Invariants, Manifest, Atomic Writer (R2-Z3) · Weeks 3–6

**Steps**
1. Verify every file's SHA-256 against `data/parquet/manifest.json`.
2. Re-verify: unique keys; one `comparability_key` and one `param_b` per `model_id`; no mock rows; one `prompts_sha256` (CT-5 §5.1) → `ANL_INPUT_INVALID`.
3. Read `param_b` and `lineage` only from Parquet (CT-1 D-4).
4. Never read `episode_turns.parquet` (CT-4 §4.3).
5. Unfrozen input allowed (`dataset_frozen: false`); incomplete units excluded and listed (`excluded_units`, `partial: true`); a frozen dataset has no exclusions.
6. Write everything to a temporary directory and rename to `data/analysis/<analysis_id>/`; `analysis_manifest.json` with the CT-5 §5.1 fields incl. output checksums.
7. Main analysis without a locked τ → `ANL_TAU_NOT_LOCKED`.

**Tests.** `CT4-T09`, `CT5-T08`, `CT5-T09`, `CT5-T17`.

#### C3. Effects, τ, Labels, Regret (R2-Z3) · Weeks 4–6

**Rules (Confirmed, CT-5 §5.1)**
- `s_a`, `s_b` over the paired `eval` tasks (replicate 0), paired by `task_id`; `delta = s_b − s_a`.
- τ = max(0.05, P90 |Δrepeat|) from the two EXP-2 `H0` replicates in the primary roster's 24 cells (derived 7.2); sensitivity τ = 0.05 and 0.10.
- `w`, `sign`; 95% interval from 10,000 paired-task bootstrap draws; `label_reliable`.
- `regret(u, c) = max(s_a, s_b − τ) − (s_c − τ · 1[c = B])`.
- Results on all units and on reliable units.

**Tests.** `CT5-T07` against known answers (C1). Output feeds `units.parquet` (`CT5-T06`).

#### C4. Features, ρ, Cost Ablation (R4-Z4) · Weeks 9–14

**Steps**
1. Q(p, s, u) from item values: `H0` rows → A; B rows whose `mechanism` equals the unit's → B. Q = plain mean of the item values (CT-4 §4.1, decided 2027-01-02).
2. `f_p(u) = Q(p,B,u) − Q(p,A,u)`; names `f_p1_exact_gap`, `f_p2_repair_gap`, `f_p3_schema_gap`, `f_p4_suppress_gap`, `f_p6_fix_gap`, `f_p5_logprob_gap`; `null` where a family does not apply (mechanism table, CT-5 §5.1).
3. ρ(u, F, m): each distinct request needed by F counted once at original cost; a derived row adds its source row's tokens only if that source is not already in F (CT-4 C4-D-2); denominator = rollout tokens of both arms.
4. `cost_ablation.parquet` for m ∈ {10, 20, 30, 45, 60}; `probe_tokens`, `rollout_tokens` in `units.parquet` at headline m with the full feature set (derived 7.5).
5. Prefix subsetting for a given m (decided 2027-01-02: the SHA-256 order and the table in CT-4 §4.1; copy into `prereg.md`).

**Tests.** Known-answer features; `CT5-T13` (parity with `/v1/features/unit`).

#### C5. Baselines, Predictors, Splits, Bootstrap (R4-Z4) · Weeks 10–16

**Confirmed definitions (CT-5 §5.1).** B0 always A; B1 always B; B2 training majority; B3 training mean Δ; B4 `param_b`; B5 P1 only. M1 thresholded rule; M2 per-mechanism L2 logistic and ridge, ≤ 3 features; M3 joint L2 logistic and ridge across 72 units. S0 random 4-fold; S1 leave-one-world-out; S2 leave-one-model-out (primary); S3 leave-one-lineage-out (derived 7.4); S4 external. Primary inference: 10,000-draw two-stage bootstrap (models, then tasks within model) plus the exact 6-model LOMO distribution. Fixed seed throughout.

**Pre-registration items (Z-2; Rec. defaults, fixed by W8)**

| Item | Default (accepted 2027-01-02) |
|---|---|
| M1 threshold and feature | Chosen inside training folds only, maximizing training-fold mean negative regret |
| M2 feature choice (≤ 3) | From the mechanism's applicable features; chosen inside training folds |
| Regularization strength | Inner cross-validation within training folds |
| Regressor decision | Choose B when estimated Δ > τ |
| Classifier decision | Choose B when predicted probability of `w = 1` > 0.5 |
| B4 rule | Thresholded `param_b`, threshold chosen in training folds |
| S0 folds | Random assignment of units with the fixed seed |
| Bootstrap with splits | Refit inside each bootstrap replicate on the resampled training units |
| Primary hypothesis for `power_sim.py` | Best probe predictor's mean regret under S2 versus the best baseline |

**Outputs.** `predictions.parquet`, `evaluations.parquet` with keys and columns of CT-5 §5.1.
**Tests.** `CT5-T07`, `CT5-T17` on synthetic data with planted signal and with no signal (sanity: no-signal data must not beat baselines beyond chance).

#### C6. S4 Validation (R4-Z4) · Weeks 12–16

**Rules (C5-D-4).** S4 units from EXP-7 with Δ, labels and locked τ; no S4 probe rows; baselines B0–B4 (B2, B3 trained on core units); predictors trained on core units of the other models, applied with that model's core-world features aggregated over the four core worlds. No S4 outcome used for training, calibration or selection.
**Decided 2027-01-02 (CT5-OP-2).** Plain mean over the four core worlds. S4 results are descriptive only (CT-5 §5.1).
**Tests.** `CT5-T11`.

#### C7. Interactions and QA Summary (R4-Z4) · Weeks 12–16

- `interactions.parquet`: `interaction = delta_inter − delta_parser − delta_decoding`, paired-task bootstrap interval (derived 7.1; confirm by W3). Test `CT5-T10`.
- `qa_summary.json`: agreement of each rater with the oracle, κ (rater–oracle, rater–rater), acceptance `pass` if each rater ≥ 0.95 (derived 7.3). Test `CT5-T15`.

#### C8. Predictor Artifact and Serving Endpoints (R4-Z4) · Weeks 13–16

**Steps**
1. Artifact at `data/artifacts/<artifact_id>/predictor_artifact.json`, `artifact_id = pr-<yyyymmdd>-<hhmmss>-<6hex>` (derived 7.6), fields per CT-5 §5.2, training units core only, written atomically, never modified.
2. `GET /v1/artifacts`: list per CT-5 §5.2.
3. `POST /v1/features/unit`: item rows of one unit and mechanism → features, items used per family, `probe_tokens`. Same code as C4 (one implementation, two callers).
4. `POST /v1/predict`: features by name + `probe_tokens` → decision, predicted value, ρ = `probe_tokens ÷ reference_rollout_tokens`, artifact used. Errors: `NOT_FOUND`, `BAD_REQUEST` (missing features, `feature_order` mismatch, unsupported `contract_version`). No side effect.
5. Which artifact Tab 6 serves: M1 or M2 per mechanism at m = 20, whichever has the lower mean regret under S2 (CT5-OP-6, decided 2027-01-02).

**Tests.** `CT5-T12`, `CT5-T13`; drift check after adding the endpoints.

#### C9. `power_sim.py` and `prereg.md` (R3-Z3, R3-Z4) · Weeks 5–8

**Steps.** Simulate unit-level Δ and features under assumptions from the literature range and, once available, EXP-1; evaluate the primary hypothesis (C5) under S2 with the planned bootstrap; report power for 6 and 8 models. If < 80%: fall back to 8 models or exploratory framing (Confirmed, spec §13). Output: `data/analysis/<analysis_id>/` with `power.parquet` and `power_summary.json` (CT5-OP-7, decided 2027-01-02), written atomically.
`prereg.md`: hypotheses, the C5 table, S4 aggregation, headline-m rule (Z-3), consistency threshold (B2), τ procedure, exclusion rules; hash committed at IC-2.

### Part D: Hospital World and Optional BFCL

#### D1. `OodHospitalEnv` (R1-A3, R4-Z2) · YAML W4, code W9–16

**Steps.** Use the S4 structure of CT-2 §4.4: 10 templates × 5 instances (CT2-OP-3, decided 2027-01-02); author `configs/worlds/ood_hospital.yaml` (CT-2 §4.2 information); implement on Nikhil's framework (Java, `hp-worlds`, `edu.hp.bench.ood`): deterministic, error observations for model mistakes, atomic calls; 50 tasks, `split = s4`, `world_index = 4`. Reviewer: Sachin.
**Tests.** `CT2-T07`, `T09`, `T11`. **Acceptance.** Passes `hp generate --all --verify-oracle` before IC-3.

#### D2. `hp_bfcl` and Pilot (R4-Z3, optional) · Weeks 10–12

**Steps.** `POST /v1/bfcl/reset|step|state|evaluate` as a remote `SandboxEnv` (CT-3 §3.6; shapes yours, fixed when EXP-8 is scheduled); `slice_id = bfcl_mt`, `split = s4`; 20-task pilot at W12; continue to EXP-8 only if the pilot reaches ≥ 10% (spec §15). First item on the cut list: build it only after Parts A–C are on schedule.

---

## 5. Implementation Sequence

`●` independent · `◐` needs another member first · `◆` integration point

| Week | Work | Waits on |
|---|---|---|
| 1 | ● A1, A4, A2 skeleton, A3 against the mock | — |
| 2 | ◐ A1 parity (golden vectors); ● A5 OpenAPI v0; ◐ A6 smoke and lock, A7 P5 test (Sachin's supervisors, GPU); ● B1 candidates; ◆ **IC-0** | H1, R0-S6 |
| 3 | ◆ **IC-1** contracts; ● A8 jobs start; ● C1 generator; ◐ item equations with Namrata | — |
| 4 | ● A9; ● C2; ◐ D1 YAML (S4 structure); ◆ **IC-1** content | CT2-OP-3 |
| 5 | ● A8 complete (H10); ● C3; ● C9 `power_sim.py` start | — |
| 6 | ◐ B1 benchmark and `GrammarLiveTest` (Sachin); ◐ `ParquetRoundTripTest` (Sachin's exports, H12); ◆ **W6 Core Gate** | R2-S4 |
| 7–8 | ● B2 consistency method; ● C9 `prereg.md` (incl. Z-2 items); ◐ EXP-1 analysis; ◆ **IC-2** | EXP-1 data |
| 9 | ◐ B1 roster lock | — |
| 9–12 | ◐ EXP-2 analysis, τ lock; ● C4, C5; ● D1 code; ○ D2 pilot (optional) | EXP-2 data |
| 13 | ◐ headline-m lock on EXP-1 + pilot probes (Z-3) | Pilot probe data (Namrata) |
| 13–16 | ● C6, C7, C8; ◐ compute budget (Sachin); ◆ **IC-3** | — |
| 17–23 | Monitoring analyses on unfrozen data; QA summary; ◆ **IC-4** | Collection |
| 24–31 | Final statistics on frozen data (EXP-9, LOMO, bootstrap, sensitivity); final artifact; ◆ **Reproducibility Gate** (Sachin reruns) | Freeze |

---

## 6. Handoffs

| # | Direction | What | Week |
|---|---|---|---|
| H1, H2 | Sachin ↔ you | CT-1 types; golden vectors | 2 |
| H4 | You → Sachin | OpenAPI v0 | 2 |
| — | You → Nikhil | Upstream facts from the smoke (constraint mapping, overflow behaviour) | 2 |
| — | Namrata ↔ you | Item scoring equations, `metric_name`, P5 value | 4 |
| H10 | You → Namrata, Sachin | Jobs API, score | 5 |
| H12 | Sachin → you | Real Parquet exports (synthetic from you until then) | 6 |
| H13 | You → all | `max_tokens`, profiles, constraint kind, `supports_system_role` | 6 |
| H14 | You → Namrata | Analysis tables | W8 shell, W16 full |
| H15 | You → Namrata | Prediction API and a fixture artifact | 16 |

---

## 7. Test Checklist

| Contract | Tests |
|---|---|
| CT-1 | `T01`, `T05` (S4 exclusion in training), `T06`, `T07`, `T08`, `T10`, `T14`, `T15` (Python side) |
| CT-2 | `T05` (`GrammarLiveTest`); `T07`, `T09`, `T11` for Hospital |
| CT-3 | `T01`–`T04`, `T06`–`T13` (service side) |
| CT-4 | `T01` fixtures, `T09` |
| CT-5 | `T06`–`T13`, `T15`, `T17` |
| Other | `ParquetRoundTripTest` (with Sachin), ruff, mypy |

---

## 8. Deliverables and Acceptance

| By | Deliverable | Accepted when |
|---|---|---|
| IC-0 (W2) | Service core, mock, OpenAPI v0, lock file, smoke record, P5 decision, candidate registry | `hp smoke` green on mock and real server; parity vectors identical |
| IC-1 (W3–4) | Contract confirmations; item equations; Hospital YAML | Reviewed and frozen |
| W6 | Jobs, score, LLMOps, analysis skeleton, synthetic generator, benchmark results | `CT3-T*` service tests green; `max_tokens` set; constraint kind per model recorded |
| IC-2 (W8) | Consistency method, `power_sim.py`, hashed `prereg.md`, EXP-1 analysis | `units.parquet` produced from real EXP-1 data |
| IC-3 (W16) | Roster, τ, headline m, full analysis on synthetic data, artifact, prediction API, Hospital world | `CT5-T06`–`T13`, `T15`, `T17` green; Hospital oracle tests green |
| W31 | Final analysis on frozen data, final artifact | Independent rerun reproduces identical tables and checksums |

---

## 9. Decisions and Open Items You Own or Track

### 9.1 Derived rules to confirm by W3 (all confirmed 2027-01-02)

| Rule | Contract |
|---|---|
| Retry count and abort after timeout; model check; partial-reply mapping; score input; job states; `supports_system_role` | CT-3 6.2, 6.3, 6.5, 6.7, 6.8 |
| `steps_on_gold_prefix`; `lineage`/`param_b` in both exports | CT-4 6.3, 6.6 |
| Interaction formula; τ cells; QA agreement; S3 name; cost columns; artifact ID; job-stream resume | CT-5 7.1–7.6, 7.10 |

### 9.2 Open items (all decided 2027-01-02)

The decisions are in [DECISIONS.md](../DECISIONS.md). The dates below are when a measured value is due, where one is needed.

| Item | Due |
|---|---|
| CT-1 OD-5, CT3-OP-2, CT3-OP-3, CT3-OP-4 | W2 |
| CT2-OP-3 (with Sachin), CT4-OP-2 and CT5-OP-1 (with Namrata) | W4 |
| CT4-OP-3 (with Sachin) | W5 |
| CT-1 OD-4, CT3-OP-1, CT2-OP-2 | W6 |
| CT-1 OD-3, CT4-OP-5, CT3-OP-7, CT5-OP-7; Z-2 items in `prereg.md` | W8 |
| CT-1 OD-2, CT5-OP-5 | W9 |
| CT5-OP-2 | W16 (method fixed in `prereg.md` by W8) |
| CT5-OP-6 | R6 |

---

## 10. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| No GPU access in W2 | IC-0 and the P5 decision slip | Secure `laptop_6gb` access before W2; run the smoke checklist in one session |
| `P5ScoringTest` fails | P5 cut | Planned cut path (A7); features and counts without P5 |
| Benchmark late or `max_tokens` too small for long episodes | No collection; or many `length` failures | Benchmark first in R3; include worst-case Tier-3 two-turn prompts in the measurement |
| Under-powered design | Weak conclusions | `power_sim.py` before W8; pre-registered fallback |
| Analysis code computes features differently from the endpoint | Demo disagrees with paper | One shared implementation (C4, C8); `CT5-T13` |
| Your load across A, B, C and D | Analysis late | Order: A (W1–5) → B1 (W6) → C (W6–16); D2 only if on schedule; D1 code in R4 |
| Approving your own decisions | Unreviewed statistics | Namrata reviews analysis outputs (register §5.1); Sachin's independent rerun at W31 |

# CT-5: Results and Panel Interfaces

**Project:** Harness-Probe (28_CS_4G_17) · **Baseline:** 1.0 · **Document date:** 18 December 2026
**Contract:** CT-5 (Priority P2; §5.2 P3) · **Contract major version:** 1 (`X-HP-Contract: 1`) · **Depends on:** CT-1, CT-3, CT-4
**Document status:** Decisions C5-D-1 to C5-D-5 are **frozen**. The derived rules in §7 were confirmed, and the items in §8 decided, on 2027-01-02.

---

## Who this document is for

This contract defines run control (states, commands, events), the outputs of statistical analysis, the predictor artifact and its API, and the structures the Panel reads. It defines **information, behaviour, keys, column sets and responsibilities**. It does not redefine identifiers, enums or provenance (CT-1), execution behaviour (CT-2), HTTP rules and error codes (CT-3), or record content, storage and Parquet export of episodes and probes (CT-4).

| Reader | What to use it for |
|---|---|
| **Zeeshan** (maintainer §5.1, §5.2; `hp_analysis`, `hp_inference`) | §5.1, §5.2, §6 |
| **Sachin** (maintainer §5.3 commands and states; `RunService`, `PythonServiceSupervisor`) | §5.3, §6 |
| **Namrata** (maintainer §5.3 events and `RunEventBus`; reviewer §5.1, §5.2; Tabs 1 to 6) | §5.3, §3, and the consumption rules in §5.1 and §5.2 |
| **Nikhil** | CT2-OP-6 closure (§5.3) |

**Status labels:** *Frozen* (confirmed), *Derived* (follows from the Master Specification, `ARCHITECTURE.md`, CT-1 to CT-4; confirmed 2027-01-02; §7), *Implementer-defined* (the owner decides; the stated test proves it), *OPEN* (no item has this status since 2027-01-02; §8).

---

## 0. Decision Summary

| ID | Frozen decision | Section |
|---|---|---|
| C5-D-1 | `FAILED_INFRA` is a final state of that `run_id`. After the problem is fixed, a **new run** (new `run_id`) continues the same experiment. It skips every key already stored (CT-4) and runs only the absent ones. | §5.3 |
| C5-D-2 | An unexpected defect in world, oracle or mechanism code adds **no new run state**. The run moves to `PAUSED`, an error event with code `INTERNAL_DEFECT` is emitted, and the in-flight episode is discarded. Nothing is scored as a model failure. Closes CT2-OP-6 and CT4-OP-6. | §5.3 |
| C5-D-3 | Every event of a run has an increasing integer `event_id`. State-change and error events are persisted and replayed after a reconnect, starting after `Last-Event-ID`. Gauge and progress events are not replayed. A reconnecting client receives a fresh `snapshot` first. | §5.3 |
| C5-D-4 | Validation of the predictor on S4 uses no S4 probe feature. S4 reports ground-truth Δ and labels per S4 unit. It evaluates baselines B0 to B4, and the trained predictors using each model's **core-world** probe features only. S4 outcomes never train, calibrate or select anything. Closes CT-1 OD-9. | §5.1 |
| C5-D-5 | The column sets, keys and meanings of the analysis tables and the predictor artifact are fixed here. Physical Parquet types, JSON field order and the exact JSON schemas of the §5.2 endpoints (in `inference.yaml`) are implementer-defined. | §5.1, §5.2 |

**Closed items from other contracts:** CT-1 OD-9 (C5-D-4), CT2-OP-6 and CT4-OP-6 (C5-D-2). Closed by derivation (§7): CT-1 OD-10 (interaction representation), CT4-OP-4 (QA agreement definition), CT3-OP-5 (resuming a dropped job stream).

---

## 1. Purpose and Scope

| In scope | Section |
|---|---|
| Analysis outputs: `units.parquet`, other tables, `analysis_manifest.json`, QA summary, availability and partial results | §5.1 |
| Predictor artifact, `POST /v1/features/unit`, `POST /v1/predict`, `GET /v1/artifacts`, the Tab 6 flow | §5.2 |
| Run states, commands, transitions, resume, events, SSE, CLI exit codes | §5.3 |

| Out of scope (referenced only) | Owner |
|---|---|
| Identifiers, enums, provenance, `comparability_key`, experiment files, sampling | CT-1 |
| Episode loop, failure reasons | CT-2 |
| HTTP headers, errors, retries, jobs API, job SSE | CT-3 |
| Episode, probe, turn and QA records, storage, cache, merge, freeze | CT-4 |

---

## 2. Ownership

| Section | Maintainer | Reviewer | Reason |
|---|---|---|---|
| §5.1 Analysis results | Zeeshan | Namrata | Zeeshan produces results. Namrata displays them |
| §5.2 Predictor and prediction API | Zeeshan | Namrata | Zeeshan owns predictors. Namrata owns Tab 6 |
| §5.3 Run control and events | Sachin (commands, states) and Namrata (event bus, SSE) | Each reviews the other's side | Sachin owns run orchestration. Namrata owns `RunEventBus` |

Zeeshan approves cross-component decisions.

---

## 3. Responsibilities: Java, Python and the Panel

| Concern | Java | Python | Panel (Tabs 1 to 6) |
|---|---|---|---|
| Run state, commands, events | Owns (`RunService`, `RunEventBus`) | Not involved | Displays, sends commands |
| Collected data | Writes and exports (CT-4) | Reads Parquet only | Reads exports through DuckDB JDBC |
| Statistics, features, ρ, predictors | Never recomputes | Owns, in `hp_analysis` | Displays |
| Analysis job | Submits it, proxies its event stream (CT-3 §3.4) | Runs it in a subprocess | Tab 5 triggers and shows it |
| Predictions (Tab 6) | Runs the probes, calls the endpoints | Computes features and predictions | Displays |

- Python never reads Java's databases and never calls Java (CT-1, CT-3).
- The Panel reads files, not Python endpoints, except the Tab 6 calls of §5.2.
- Mechanism state (`A`/`B`) is a property of data rows (CT-1 §5). Run state is a property of a run (§5.3). They are never mixed: no column, field or event uses one for the other.

---

## 4. Common Rules

| Rule | Detail |
|---|---|
| Conventions | `snake_case`, timestamps ISO-8601 UTC with millisecond precision (CT-1 §3) |
| Identifiers | `run_id`, `analysis_id` and the other identifiers are those of CT-1 §4. `artifact_id` is defined in §5.2 |
| Hashes | CT-1 §7.3 |
| Atomic outputs | Every output directory and file is written to a temporary location and renamed atomically. A failed or cancelled producer leaves no partial output |
| Versioning | `contract_version` (CT-1 §16.1) is recorded in every manifest and artifact. Adding an optional column or field is compatible. Removing or renaming a column, changing a type, key or meaning is breaking (CT-1 §16.3) |
| Consumers | Readers ignore unknown optional columns and fields and reject a manifest whose `contract_version` is higher than they support |

---

## 5. Contract Sections

### 5.1 Analysis Results

#### Location and availability

- Each analysis writes to `data/analysis/<analysis_id>/` (CT-1 D-3). The directory is built in a temporary directory and renamed on success. **A directory that exists is complete.** A failed or cancelled analysis leaves no directory.
- The directory contains `analysis_manifest.json`, the tables below, figures and Plotly dashboards.
- Predictor artifacts are not stored here (§5.2).
- Nothing in this directory is written by Java. Java and the Panel read it.

#### Allowed inputs, and incomplete or unfrozen data

- An analysis reads only Parquet (CT-4). At start it re-verifies the invariants it depends on: unique keys, one `comparability_key` and one `param_b` per `model_id`, no mock rows, matching `prompts_sha256` (CT-1 §13, CT-4 §4.3). A violation stops it with `ANL_INPUT_INVALID`.
- **How an analysis knows its data is frozen (decided 2027-01-02).** Besides `data/parquet/`, it reads one more file: `data/freeze/MANIFEST.json` (CT-4 §4.5). The data is frozen when that file exists and lists, for every Parquet file the analysis reads, the same SHA-256. In any other case it is unfrozen.
- **Unfrozen data** is allowed. The manifest records `dataset_frozen: false`. Only analyses with `dataset_frozen: true` may feed reported results (CT-1 §4.2).
- **Incomplete data** is allowed only on unfrozen data. A unit whose paired tasks are not all present in both arms, or whose probe features cannot be computed, is **excluded**, not estimated. It is listed in the manifest under `excluded_units` with `unit_id` and a reason. An analysis with exclusions records `partial: true`.
- An analysis with `dataset_frozen: true` has no exclusions, because a frozen dataset is complete (CT-4 §4.5).
- Evaluations are computed on the units that remain. The number of units used is recorded.

#### `analysis_manifest.json`

CT-1 §4.2 gives the minimum. The complete content is:

| Field | Meaning |
|---|---|
| `analysis_id`, `source_run_ids`, `dataset_location`, `dataset_frozen`, `input_checksums`, `analysis_config`, `analysis_code_version`, `created_at` | As in CT-1 §4.2. `analysis_config` includes the seed `20261102`, the bootstrap draws, the splits, the feature sets, the headline `m` used for `units.parquet`, and τ |
| `contract_version` | CT-1 §16.1 |
| `tau` | The noise floor used, and the `analysis_id` of the calibration analysis that locked it |
| `partial`, `excluded_units` | Above |
| `outputs` | Every file in the directory with its SHA-256 and row count |
| `p5_available` | Whether P5 data and the P5 feature are present |

#### Noise floor, effects and labels (Master Specification §13, frozen)

- For a unit `u`, `s_a` and `s_b` are the success rates of the `H0` arm and the B arm over the paired `eval` tasks (replicate 0). `delta = s_b − s_a`. Pairing is by `task_id` (CT-1 §4.3).
- τ = max(0.05, P90 of |Δrepeat|), where Δrepeat compares the two fresh `H0` replicates of EXP-2 in each calibration cell. Sensitivity analyses use τ = 0.05 and τ = 0.10.
- `w = 1` if `delta > τ`, else `0`. `sign` is `help` if `delta > τ`, `neutral` if `|delta| ≤ τ`, and `hurt` if `delta < −τ`.
- `ci_low` and `ci_high` are the 95% interval of `delta` from 10,000 paired-task bootstrap draws. `label_reliable = true` if that interval lies wholly on one side of τ.
- Results are reported on all units and on reliable units.
- **Decision regret:** `regret(u, c) = max(s_a, s_b − τ) − (s_c − τ · 1[c = B])`, where `c` is the chosen configuration. Switching to B costs τ. The best choice has regret 0.
- Which calibration cells form τ is fixed in §7 (7.2). The roster is provisional until the Week-9 lock (CT-1 §11.1).

#### `units.parquet` (key: `model_id`, `slice_id`, `mechanism`)

One row per unit, 72 rows on the core worlds. `UnitRow` (Java) is one row of this table, with the same columns and no others.

| Column | Type | Nullable | Meaning |
|---|---|---|---|
| `model_id`, `slice_id`, `mechanism` | per CT-1 | No | The key. `mechanism` is `schema`, `parser` or `decoding` only |
| `unit_id` | string | No | CT-1 §4.1 |
| `lineage` | enum | No | CT-1 §5 |
| `param_b` | number | No | Read from Parquet (CT-1 D-4) |
| `n_tasks` | integer | No | Paired tasks used (50 when complete) |
| `s_a`, `s_b`, `delta`, `ci_low`, `ci_high` | number | No | Above |
| `tau` | number | No | The τ used |
| `w` | integer | No | 0 or 1 |
| `sign` | enum `help`, `neutral`, `hurt` | No | |
| `label_reliable` | boolean | No | |
| `f_p1_exact_gap`, `f_p2_repair_gap`, `f_p3_schema_gap`, `f_p4_suppress_gap`, `f_p6_fix_gap` | number | Yes | Unit features `f_p(u) = Q(p,B,u) − Q(p,A,u)`. `null` when the family does not apply to the mechanism |
| `f_p5_logprob_gap` | number | Yes | P5 feature: the difference of the mean log-probability per token (CT-4 §4.1). `null` if P5 is cut or its rows are absent |
| `probe_tokens`, `rollout_tokens` | integer | No | Tokens for ρ at the headline `m`, with all features of the mechanism (below) |
| Provenance | CT-1 §6.1 as applicable to analysis | | Not repeated. The manifest carries the provenance of the inputs |

**Features per mechanism** (from CT-1 §5, the families that compare that mechanism's configurations):

| `mechanism` | Applicable families | Features |
|---|---|---|
| `schema` | P1, P3, P5 | `f_p1_exact_gap`, `f_p3_schema_gap`, `f_p5_logprob_gap` |
| `parser` | P1, P2 | `f_p1_exact_gap`, `f_p2_repair_gap` |
| `decoding` | P1, P4, P6 | `f_p1_exact_gap`, `f_p4_suppress_gap`, `f_p6_fix_gap` |

- Q(p, s, u) is built from the item values of CT-4 §4.1: `H0` rows give state A, and the B rows with `mechanism` equal to the unit's give state B. Q is the plain mean of the item values (CT-4 §4.1, "Probe item definitions").
- **ρ.** `ρ(u, F, m) = (probe tokens of feature set F at m prefixes) ÷ (rollout tokens of both arms of u)`. Each distinct request needed by F is counted once, at original cost; a derived row adds its source row's tokens only when that source is not already counted in F (CT-4 C4-D-2). Rows of P1 to P4 with the same prefix and configuration are one request (CT-4 §4.1). `rollout_tokens` sums `prompt_tokens + completion_tokens` over the unit's `H0` and B episodes.
- **Headline m (decided 2027-01-02).** The largest m in {10, 20, 30, 45, 60} whose mean ρ over the units, with each mechanism's full feature set, is at most 0.20. If none qualifies, m = 10 and the `cost_ratio` gate fails. Until it is locked, m = 60.

#### Other tables

Column sets are fixed. Keys are in the first column of each row.

| Table | Key | Columns (all required unless noted) | Purpose |
|---|---|---|---|
| `interactions.parquet` | `model_id`, `slice_id` | `s_a`, `s_parser`, `s_decoding`, `s_inter`, `delta_parser`, `delta_decoding`, `delta_inter`, `interaction`, `ci_low`, `ci_high`, `n_tasks`, `tau` | Interaction of the parser and decoding switches from EXP-3 and EXP-4 (CT-1 OD-10, derived §7). `interaction = delta_inter − delta_parser − delta_decoding`. `delta_inter = s_inter − s_a`. The interval is a paired-task bootstrap of `interaction`. Not part of `units.parquet` |
| `predictions.parquet` | `split`, `method`, `unit_id`, `tau_variant` | `held_out` (what was left out), `chosen` (`A` or `B`), `regret`, `label_reliable`, `unit_set` | One row per held-out unit and method. Also used for S4 (C5-D-4) |
| `evaluations.parquet` | `split`, `method`, `unit_set`, `tau_variant` | `n_units`, `mean_regret`, `ci_low`, `ci_high`, and for S2 the exact leave-one-model-out distribution as a separate list column | The comparison of predictors with baselines |
| `cost_ablation.parquet` | `unit_id`, `feature_set`, `m` | `probe_tokens`, `rollout_tokens`, `rho` | The ρ-versus-`m` curves for m ∈ {10, 20, 30, 45, 60} and the headline `m` at which ρ ≤ 0.20 |
| `qa_summary.json` | One file | See "Human QA summary" | Result of the blind QA |

- `split` is one of `S0`, `S1`, `S2`, `S3`, `S4`. `method` is one of `B0` to `B5`, `M1`, `M2`, `M3` (as applicable to the split). `unit_set` is `all` or `reliable`. `tau_variant` is `locked`, `0.05` or `0.10`.
- The Panel reads these tables for Tabs 4 and 5. Plots and dashboards are derived from them.

#### Baselines, predictors and splits (Master Specification §13, frozen)

| Baselines | Definition |
|---|---|
| B0 / B1 | Always A / always B |
| B2 | Training majority label |
| B3 | Training mean Δ |
| B4 | Model size `param_b` |
| B5 | 1-step replay using P1 only |

| Predictors | Definition |
|---|---|
| M1 | Thresholded rule on mechanism probe features |
| M2 | Per-mechanism L2 logistic and L2 ridge regression, at most 3 features |
| M3 | Joint L2 logistic and L2 ridge across all 72 units |

| Split | Meaning |
|---|---|
| S0 | Random 4-fold |
| S1 | Leave-one-world-out |
| S2 | Leave-one-model-out. **Primary** |
| S3 | Leave-one-lineage-out. The Master Specification says "family"; CT-1 D-10 reserves `family` for probe family (derived, §7) |
| S4 | External worlds (C5-D-4) |

- Primary inference is a 10,000-draw two-stage bootstrap (resample models, then tasks within each model), shown alongside the exact 6-model leave-one-model-out distribution.
- All random choices use the fixed seed.
- A pre-Week-8 power simulation (`power_sim.py`) aims for at least 80% power. If under-powered, the fallback is 8 models or an exploratory framing (Master Specification §13). It writes `data/analysis/<analysis_id>/` by the same atomic rule: `power.parquet`, `power_summary.json` and the manifest, with `kind: power` in `analysis_config` (decided 2027-01-02).

#### S4 validation without probe features (C5-D-4)

- S4 units are (`model_id`, S4 `slice_id`, `mechanism`) over EXP-7, 6 models × 2 worlds × 3 mechanisms. Each has ground-truth `delta`, `w`, `sign` and `label_reliable`, with the same rules and the locked τ.
- No S4 probe row exists. S4 rows have no `f_*` features.
- **Baselines B0 to B4** are evaluated on S4 units. B2 and B3 use only core units for training.
- **Predictors** are evaluated on S4 units using, for the model and mechanism of the unit, the **core-world** probe features of that model aggregated over the four core worlds. The predictor is the one trained on core units of the **other** models (as in S2). No S4 outcome is used for training, calibration or selection.
- Rows for S4 appear in `predictions.parquet` and `evaluations.parquet` with `split = S4`.
- **Aggregation (decided 2027-01-02).** Each feature is the plain mean of the four core-world features of that model and mechanism.
- **How to read S4.** The features are the same for both S4 worlds, so there are only 18 different inputs, from 6 models. S4 results are descriptive: intervals resample models, and no hypothesis is tested.

#### Human QA summary (`qa_summary.json`)

Computed by Python from `qa_ratings.parquet` and `episodes.parquet` (CT-4 §4.4), for the 240 audited episodes.

| Information | Meaning |
|---|---|
| `n_episodes`, `n_raters`, counts per model and world | The sample |
| Agreement of each rater with the oracle verdict | Share of audited episodes where the rater's `verdict` equals the oracle's `success` |
| Cohen's κ | Each rater against the oracle, and between the two raters |
| Rater-to-rater agreement | |
| `acceptance` | `pass` if each rater's agreement with the oracle is at least 0.95, otherwise `fail` |

A `fail` result means the oracle must be fixed and the affected runs regenerated (Master Specification §9). `hp analyze` with a failing QA summary exits with code 5 (§5.3). Definition is derived (§7).

### 5.2 Predictor Artifact and Prediction API

#### Predictor artifact

- Stored at `data/artifacts/<artifact_id>/predictor_artifact.json`, written atomically. An existing artifact is never modified.
- `artifact_id` has the form `pr-<yyyymmdd>-<hhmmss>-<6 hex>`, built like `run_id` (CT-1 §4.2). This format is derived (§7).

| Field | Meaning |
|---|---|
| `artifact_id`, `version` | Identifier and artifact schema version |
| `mechanism` | `schema`, `parser` or `decoding`. `null` for the joint model M3 |
| `model_type` | The predictor kind (M1 rule, M2 logistic or ridge, M3 joint logistic or ridge). Values are implementer-defined |
| `rule` or `coefficients` | The thresholded rule, or the coefficients and intercept |
| `feature_order` | The ordered list of feature names. Prediction rejects input that does not match |
| `scaler` | Means and standard deviations for each feature, where used |
| `training_units` | The `unit_id` list used for training. Core units only (C5-D-4) |
| `m` | The number of prefixes the features were computed at |
| `reference_rollout_tokens` | Reference total rollout tokens of both arms, used to compute ρ for a new model |
| `tau` | The τ used for training labels |
| `analysis_id` | The analysis that produced it |
| `git_commit`, `contract_version`, `created_at` | Reproducibility |

`analysis_id`, `tau`, `contract_version` and `created_at` are added by this contract to the list in the Master Specification.

#### Endpoints (defined in `inference.yaml`; headers, errors and retries per CT-3 §3.1)

| Endpoint | Request information | Response information |
|---|---|---|
| `GET /v1/artifacts` | None | The available artifacts with `artifact_id`, `mechanism`, `model_type`, `version`, `m`, `created_at`, `analysis_id` |
| `POST /v1/features/unit` | `mechanism`; the probe item rows of one unit for that mechanism: the `H0` rows and the B rows, with the CT-4 §4.1 columns needed; the feature set and `m` | The features by name, the number of items used per family, and `probe_tokens` (once per distinct call) |
| `POST /v1/predict` | `artifact_id`; the features, in any order, by name; `probe_tokens` | The decision (`A` or `B`), the predicted value (probability for classifiers, estimated Δ for regressors), ρ (`probe_tokens ÷ reference_rollout_tokens`), and the artifact used |

- Features are computed by Python only. Java never reimplements them (CT-1, CT-2).
- Errors use the CT-3 codes: `NOT_FOUND` for an unknown artifact, `BAD_REQUEST` for missing features, a mismatch with `feature_order`, or an artifact whose `contract_version` is not supported (with a reason in `details`).
- `/v1/predict` has no side effect.

#### Tab 6 flow (2-minute live pre-screener)

**Which artifact (decided 2027-01-02).** One per mechanism, trained on all core units with features at m = 20. It is M1 or M2, whichever has the lower mean regret under S2 with the locked τ on all units, and M1 on a tie.

1. The user loads an unseen GGUF. Java runs `model_verify` (CT-3 §3.4).
2. `ProbeEngine` runs a seeded 20-prefix subset on World 1: 7 early, 8 middle and 5 completion, through the same `hp-mech` classes (CT-2 §6.7).
3. Java sends the probe item rows of each mechanism to `POST /v1/features/unit`, then the features to `POST /v1/predict`.
4. The Panel shows the recommended switch for each mechanism and ρ.

The demo rows are **not collected data**. They are kept outside `data/parquet/` and `data/freeze/`, and never enter `hp merge` or `hp freeze` (derived, §7). The cache may serve them.

### 5.3 Run Control and Events

#### Run states

`CREATED → QUEUED → RUNNING (⇄ PAUSED) → COMPLETED | FAILED_INFRA | CANCELLED`

- One run executes one experiment (`exp_id`). Every command that produces rows creates a run (derived, §7).
- `COMPLETED`, `FAILED_INFRA` and `CANCELLED` are final. A final run never changes state.
- Run state is stored in `data/hp_control.db` (SQLite), with at least: `run_id`, `exp_id`, state, creation, start and end times, `execution_mode`, the `--no-cache` setting, `git_commit`, the runtime and hardware profile, and the last error. Layout is implementer-defined (Sachin).

| From | To | Trigger |
|---|---|---|
| (none) | `CREATED` | The run is created |
| `CREATED` | `QUEUED` | A start command is accepted |
| `QUEUED` | `RUNNING` | The `depends_on` experiments are satisfied and the services are ready (derived, §7). A start is refused when a dependency is not satisfied and has no queued or running run (CT-1 §10.1) |
| `RUNNING` | `PAUSED` | A pause command, or an internal defect (C5-D-2) |
| `PAUSED` | `RUNNING` | A resume command |
| `RUNNING` | `COMPLETED` | All expected work is stored |
| `RUNNING` | `FAILED_INFRA` | Infrastructure retries are exhausted (CT-3 §3.1, §3.2) (C5-D-1) |
| `CREATED`, `QUEUED`, `RUNNING`, `PAUSED` | `CANCELLED` | A cancel command |

A command not allowed in the current state is refused with `RUN_TRANSITION_INVALID` and changes nothing.

#### Commands

| Command | Allowed in | Effect |
|---|---|---|
| `start` | `CREATED` | Queue the run. `--no-cache` is set at start and fixed for the run |
| `pause` | `RUNNING` | Stop starting new work. Work in flight finishes, then the state becomes `PAUSED` (derived) |
| `resume` | `PAUSED` | Continue |
| `cancel` | Any non-final state | Stop dispatching. In-flight work is discarded. Completed rows remain. No partial row is written (CT-4) |

#### Resume and continuation

- **Resume** (`PAUSED` to `RUNNING`) continues the same run.
- **Continuation after a final state** (`FAILED_INFRA` or `CANCELLED`) starts a new run for the same experiment with a new `run_id`. It skips every key present (CT-4 §4.3) and runs the absent ones. One experiment can span several runs. Analyses may use rows from many runs (CT-1 §4.2).
- **Java process restart.** Runs found in `QUEUED` or `RUNNING` after a restart are set to `PAUSED`, with an error event naming the restart. They can be resumed (derived, §7).
- **Infrastructure failure.** `FAILED_INFRA` is never recorded as a model failure and no episode row exists for the failed work (CT-2 §8.6, CT-4).
- **Internal defect (C5-D-2).** The run moves to `PAUSED`, an `error` event with code `INTERNAL_DEFECT` is emitted with the experiment, task and component, and the in-flight episode is discarded. Nothing is scored. After the defect is fixed, `resume` continues. A defect that recurs after the fix pauses the run again.

#### Gates and completion

- When a run completes, its experiment's `pass_gates` are evaluated (CT-1 §10.1). Each gate result is recorded with the run and sent as a `gate_result` event. A run whose work is complete but a gate fails is still `COMPLETED`. The failure appears in the exit code (below) and the gate result (derived, §7).
- Gate names, parameters and dependency edges are in CT-1 §10.4. CT-5 defines how results are reported, not their content.

#### Events

An event stream per run, served by Java to the Panel as Server-Sent Events by `RunEventBus`. The URL is implementer-defined (Namrata).

**Envelope.** Every event carries `event_id`, `run_id`, `type`, `timestamp` and `payload`.

| `type` | Payload information | Persisted and replayed |
|---|---|---|
| `snapshot` | The current run state, progress, last error, latest gauges and the latest `event_id` | No |
| `state_changed` | `from`, `to`, and the reason (command, defect, infra, restart) | **Yes** |
| `error` | The `code`, `message`, `retryable` and `details`, as for CT-3 §3.1, plus `INTERNAL_DEFECT` | **Yes** |
| `gate_result` | `gate_id`, pass or fail, and the measured values | **Yes** |
| `progress` | Work completed, failed and expected, per experiment and per configuration or probe family | No |
| `gauges` | Busy and total slots, tokens per second, cache hit rate, and ETA in seconds (nullable when unknown) | No |

**Rules (C5-D-3)**

- `event_id` is a positive integer, strictly increasing within a run, and unique within it. Events are delivered in `event_id` order.
- Persisted events are stored in SQLite with the run. Their `event_id` values may have gaps where non-persisted events were.
- A client reconnecting with `Last-Event-ID` first receives a `snapshot`, then every persisted event with a greater `event_id`, then live events. A client connecting without `Last-Event-ID` receives a `snapshot` and then live events.
- Gauges and progress are never replayed. The `snapshot` replaces them.
- The stream ends after a final `state_changed` event. A client may still reconnect and replay.
- `progress` and `gauges` may be sent at a limited rate. The rate is implementer-defined.

**Job events (Tab 5).** For `analysis`, `model_verify`, `model_smoke`, `generate_batch` and `bfcl_pilot` jobs, Tab 5 and Tab 1 show the job's own event stream from CT-3 §3.4. Java proxies it. It carries the job's identifier, not a `run_id`, and uses the job's event identifiers. Resumption is derived (§7).

#### CLI exit codes

| Code | Meaning | Examples |
|---|---|---|
| 0 | OK | The command finished and every gate and acceptance check passed |
| 1 | Usage | Unknown flag, `RUN_TRANSITION_INVALID` |
| 2 | Configuration or lock | `CFG_*` codes, `LOCK_MISMATCH` |
| 3 | Infrastructure | The run ended `FAILED_INFRA`, a service is unreachable |
| 4 | Validation | `REC_*`, `CMP_*`, `MRG_*`, `WRL_ALLOCATION_INVALID`, `WRL_TASK_OVERLAP`, `WRL_NONDETERMINISTIC`, `ANL_*` |
| 5 | Acceptance fail | A gate fails, `WRL_ORACLE_TEST_FAILED`, `GrammarLiveTest` or `P5ScoringTest` fails, a QA summary of `fail` |
| 6 | Incomplete | The run ended `PAUSED` or `CANCELLED`, so its work is not finished (decided 2027-01-02) |

- A command exits with the code of the first failing category in the order 2, 4, 3, 5, 6, and 0 if none applies (derived, §7).
- A run that an internal defect paused also exits with 6.

---

## 6. Validation and Acceptance Tests

**New codes** (with the reporting rules of CT-1 §13): `RUN_TRANSITION_INVALID` (exit 1), `ANL_INPUT_INVALID` (exit 4), `ANL_TAU_NOT_LOCKED` (exit 4, a main analysis ran before a locked τ exists), `ANL_ARTIFACT_INCOMPATIBLE` (exit 4, an artifact the analysis or `/v1/predict` cannot use). `INTERNAL_DEFECT` is an event code, not an exit code.

| Test | Verifies | Blocked by |
|---|---|---|
| `CT5-T01 RunTransitionTest` | Every allowed and refused transition in §5.3. `RUN_TRANSITION_INVALID` changes nothing. Final states never change | None |
| `CT5-T02 ResumeTest` | A pause then resume continues. After `FAILED_INFRA` or `CANCELLED`, a new run skips stored keys and creates no duplicates. A restart sets `QUEUED` and `RUNNING` runs to `PAUSED` | Stub |
| `CT5-T03 DefectPauseTest` | An injected defect pauses the run, emits `INTERNAL_DEFECT`, discards the in-flight episode and scores nothing | Stub |
| `CT5-T04 EventOrderTest` | `event_id` strictly increases. Persisted events replay after `Last-Event-ID`. Gauges are not replayed. A `snapshot` comes first. The stream ends after a final state | None |
| `CT5-T05 StateVersusMechanismTest` | No column or event uses run state for mechanism state, or the reverse | None |
| `CT5-T06 UnitsTableTest` | `units.parquet` has exactly the columns in §5.1, 72 rows on a complete core fixture, features `null` where not applicable. `UnitRow` matches the columns | Synthetic data |
| `CT5-T07 EffectAndLabelTest` | Δ, labels, `label_reliable` and regret on fixtures with known answers, using the fixed seed | Synthetic data |
| `CT5-T08 OutputAvailabilityTest` | An analysis directory exists only when complete. A cancelled analysis leaves none. A frozen analysis has no exclusions. An unfrozen one lists exclusions and sets `partial` | Synthetic data |
| `CT5-T09 ManifestTest` | The manifest has the fields in §5.1. Every output checksum matches | None |
| `CT5-T10 InteractionTest` | `interactions.parquet` matches a hand-computed fixture | Synthetic data |
| `CT5-T11 S4ValidationTest` | S4 rows use no S4 probe row and no S4 outcome in training. Core-feature transfer works. Baselines B0 to B4 are present | Synthetic data |
| `CT5-T12 ArtifactTest` | Artifact fields, atomic write, immutability. `/v1/predict` rejects a `feature_order` mismatch and an incompatible artifact | None |
| `CT5-T13 FeatureParityTest` | `/v1/features/unit` gives the same features as the analysis for the same rows | Synthetic data |
| `CT5-T14 LiveDemoTest` | The Tab 6 flow works end to end and its rows never appear in `data/parquet/` or `data/freeze/` | Real model, EXP-0 |
| `CT5-T15 QaSummaryTest` | Agreement and κ match a hand-computed fixture. Acceptance is `fail` below 0.95 for either rater | Synthetic data |
| `CT5-T16 ExitCodeTest` | Each exit-code class and the precedence rule | None |
| `CT5-T17 ReproducibilityTest` | The same inputs and seed give identical tables and checksums | Synthetic data |

CT-5 is accepted when every unblocked test passes on Ubuntu and Windows CI, and every blocked test has been unblocked and passes.

---

## 7. Derived Rules (confirmed 2027-01-02)

Zeeshan confirmed all of them, for every owner named. 7.7 and 7.8 are clarified by the decisions in §5.3.

| ID | Rule | Basis | Confirms |
|---|---|---|---|
| 7.1 | **Interaction (closes CT-1 OD-10).** `inter_PB_DB` is represented in `interactions.parquet`, not in `units.parquet`. `interaction = delta_inter − delta_parser − delta_decoding`. | `mechanism` has three values (CT-1 §5). The Master Specification measures "non-additive interaction" without a formula | Zeeshan |
| 7.2 | **Calibration cells.** τ uses the cells (model, world) of the primary roster only, 24 for 6 models and 4 worlds, from the two `H0` replicates of EXP-2. Candidate models outside the roster are excluded. | The Master Specification says 24 cells but EXP-2 runs "candidate SLMs" | Zeeshan |
| 7.3 | **QA agreement (closes CT4-OP-4).** Acceptance is each rater's agreement with the oracle verdict at least 0.95. κ is reported rater against oracle and rater against rater. | The Master Specification: raters judge the episode blind, and the oracle is being validated | Zeeshan |
| 7.4 | **S3 name.** S3 is leave-one-lineage-out. | CT-1 D-10 reserves `family` for probe family | Zeeshan |
| 7.5 | **Units cost columns.** `probe_tokens` and `rollout_tokens` in `units.parquet` use the headline `m` and the mechanism's full feature set. Other `m` values and subsets are in `cost_ablation.parquet`. | The spec lists one pair of columns, but ρ depends on F and m | Zeeshan |
| 7.6 | **Artifact ID.** `pr-<yyyymmdd>-<hhmmss>-<6 hex>`. | CT-1 leaves the artifact folder name as `<id>` | Zeeshan |
| 7.7 | **Runs.** One run executes one experiment. A pause lets work in flight finish. `QUEUED` means waiting for `depends_on` and ready services. On restart, `QUEUED` and `RUNNING` become `PAUSED`. | The spec lists states without triggers | Sachin |
| 7.8 | **Gates and exit codes.** A failed gate leaves the run `COMPLETED` and produces exit code 5. A command exits with the first failing category in the order 2, 4, 3, 5, 6. | Run state describes execution, exit code acceptance | Sachin |
| 7.9 | **Demo isolation.** Tab 6 probe rows are not collected data and are stored apart from the datasets. | Demo probes use an unseen model and a seeded subset, not the frozen design | Namrata, Sachin |
| 7.10 | **Job stream resumption (closes CT3-OP-5).** Python keeps all events of a job while the job record exists and honours `Last-Event-ID`. Java forwards the browser's value. | The same rule as run events | Zeeshan, Sachin |

---

## 8. Open Items (decided 2027-01-02)

Decided by Zeeshan, for every owner, without a teammate's review. Reasons are in [DECISIONS.md](../DECISIONS.md).

| ID | Open item | Blocks | Owner (with) | Decision (2027-01-02, Zeeshan) |
|---|---|---|---|---|
| CT5-OP-1 | Name of the P5 feature, and whether P5's value is a log-probability difference | `units.parquet` P5 column | Zeeshan (Namrata) | **Decided.** `f_p5_logprob_gap`, a difference of mean log-probabilities per token |
| CT5-OP-2 | Exact aggregation of core-world features for S4 units, and confirmation that the statistics are sound | S4 evaluation | Zeeshan | **Decided.** Mean over the four core worlds; S4 is descriptive (§5.1) |
| CT5-OP-3 | Exit code of a command that ends with `PAUSED` or `CANCELLED` | CLI behaviour | Sachin (Zeeshan) | **Decided.** Exit code 6, "Incomplete" (§5.3) |
| CT5-OP-4 | Gate registry, parameters and `depends_on` edges (CT-1 OD-7) | `gate_result` content | Sachin (Zeeshan) | **Decided.** CT-1 §10.4 |
| CT5-OP-5 | Primary model roster (CT-1 OD-2), which fixes τ's cells | The locked τ | Zeeshan (Sachin) | Provisional roster in CT-1 §11.1. Final at the Week-9 lock |
| CT5-OP-6 | Which predictor artifacts Tab 6 serves | Tab 6 | Zeeshan (Namrata) | **Decided.** One M1 or M2 artifact per mechanism at m = 20 (§5.2) |
| CT5-OP-7 | Output location and format of `power_sim.py` | Week-8 power check | Zeeshan | **Decided.** `data/analysis/<analysis_id>/`, §5.1 |


---

## 9. Change Control

Changes follow CT-1 §16. In addition:

- Changing a frozen decision (C5-D-1 to C5-D-5) requires a written change request, review by a second team member and approval by Zeeshan.
- Changing a table's columns or keys after a frozen analysis has been reported is a **breaking** change.
- Closing an open item (§8) or confirming a derived rule (§7) is a compatible change.

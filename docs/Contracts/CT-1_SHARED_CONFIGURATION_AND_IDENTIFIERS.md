# CT-1: Shared Configuration & Identifiers

**Project:** Harness-Probe (28_CS_4G_17) · **Baseline:** 1.0 · **Document date:** 18 December 2026
**Contract:** CT-1 (Priority P1) · **Contract major version:** 1 (`X-HP-Contract: 1`)
**Document status:** Decisions D-1 to D-25 are **frozen**. The items in Section 17 were decided on 2027-01-02; those marked "rule fixed" still wait for a measured value.

---

## Who this document is for

This is the developer-facing contract for every shared ID, enum, provenance field and configuration file in Harness-Probe. Read it before writing or consuming any record, config file or hash.

| Reader | What to use it for |
|---|---|
| **Sachin** (Java backend, `hp-contracts`, storage, CLI) | Identifier and provenance types (§4–§6), experiment files (§10), validation and error codes (§13). Primary maintainer of §4–§6 and §10. |
| **Nikhil** (harness, worlds) | `MechanismConfig`, prompt configuration and `prompts_sha256` (§8). Primary maintainer of §8. |
| **Zeeshan** (Python, LLMOps, analysis) | Model registry (§11), runtime configuration (§12), `analysis_id` (D-3), Python-side validation (§13, §14). Primary maintainer of §11 and §12. |
| **Namrata** (probes, Panel, QA) | `config_id` on probe records (D-9), `prompts_sha256` and runtime fields shown in Tabs 1, 3, 4. Reviewer of §8. |
| **Authors of CT-2 to CT-5** | Shared definitions to reference, not redefine. |
| **CI maintainers** | Acceptance tests (§15) and fixture parity rules (§14). |

**How to read the status labels**

- **Frozen:** may change only through the change control in §16.
- **OPEN:** not frozen. No item has this status since 2027-01-02. §17 lists the former open items with their decisions.

**Before data collection:** do not start collecting data until `max_tokens` has its Week-6 value (OD-4), because `max_tokens` is part of `comparability_key`. Collect all rows of one model on one machine. Merge one model across machines only with a passing consistency record (OD-3, CT-4 §4.5).

---
## 0. Decision Summary

| ID | Frozen decision | Section |
|---|---|---|
| D-1 | EXP-3 produces replicate 0. EXP-6 reuses it and generates only replicates 1, 2 and 3, subject to reuse eligibility. | §4.3, §10 |
| D-2 | S4 worlds are external evaluation only. No S4 probe pool exists. S4 outcomes are never used to train, calibrate or select the predictor. | §4.4, §10 |
| D-3 | `run_id` and `analysis_id` are separate identifiers. | §4.2 |
| D-4 | `param_b` is exported to Parquet by Java. Python reads it from Parquet only. | §11 |
| D-5 | `prompts_sha256` is a mandatory provenance field on episode and probe records. | §6, §8 |
| D-6 | One canonical sampling configuration applies to all compared configurations. Exceptions must be explicit and documented. | §9 |
| D-7 | Functional comparability and performance comparability are separate. Hardware and runtime facts are recorded outside `comparability_key`. | §7 |
| D-8 | `execution_mode`, `hardware_profile` and `runtime_profile` are three distinct fields. | §12 |
| D-9 | Probe records carry a separate `config_id` column. `state` is preserved as the mechanism state `A`/`B` defined in the Master Specification. | §4.3, §5 |
| D-10 | `lineage` always means model lineage. `family` is reserved for probe families P1 to P6. | §4.1 |
| D-11 | S4 validation is not met by creating S4 probe features. CT-5 defines how S4 validation works without them. | §4.4 |
| D-12 | `slice_id` has exactly six core and S4 values, plus two reserved non-core values. | §5 |
| D-13 | `task_seed` indexing: fixed 0-based `world_index` per world (§4.5) and 0-based `task_index` per (world, split). | §4.5 |
| D-14 | Identifier formats for `run_id`, `analysis_id`, `task_id`, `prefix_id`, `episode_id`, `unit_id`, `model_id`. A resumed run keeps its `run_id`. | §4.1 |
| D-15 | `lineage` is a closed enum of five values. | §5 |
| D-16 | Model registry rules: one GGUF per `model_id`, nominal `param_b`, per-machine models directory, pre-lock `candidate` role. | §11 |
| D-17 | `comparability_key`: fixed input fields, one canonical JSON rule shared by every hash, SHA-256 lowercase hex output, one key per `model_id` per frozen dataset. | §7 |
| D-18 | Canonical sampling: temperature 0.0, `top_p` 1.0, `top_k` 0, `seed_policy` `task_seed`. `max_tokens` is one value for all profiles. | §9 |
| D-19 | Provenance has 15 columns. `gpu_profile` is removed; `hardware_profile` and `runtime_profile` replace it. Formats of `machine_id`, `git_commit`, `contract_version`, `llama_cpp_build`. | §6, §12 |
| D-20 | `cpu_smoke` is a runtime profile on hardware profile `cpu`. Only typed launch flags are allowed. Each runtime profile declares whether collection is allowed. | §12 |
| D-21 | Prompt configuration lives in `configs/prompts.yaml`. `prompts_sha256` covers every component present. `format_rules` is one text for all configurations. | §8 |
| D-22 | Experiment files declare `kind`. Gates are named, with parameters. EXP-1 uses the first 30 eval tasks by `task_index`. EXP-9 is an `analysis` kind experiment. | §10 |
| D-23 | `replicate_id` is 0 for probes, EXP-0, EXP-1, EXP-4, EXP-5, EXP-7 and EXP-8. | §4.3 |
| D-24 | Analyses on unfrozen data are allowed and are marked `dataset_frozen: false`. | §4.2 |
| D-25 | `failure_reason` is `null` on success and holds one primary reason otherwise. | §5 |

**Register blockers**

| Blocker | Status after this contract |
|---|---|
| B1 `slice_id` values and naming | **Resolved** by D-12 |
| B2 model-to-lineage mapping | Enum **resolved** by D-15. Each registered model has its lineage in `configs/models.yaml`. The roster is provisional until the Week-9 lock (OD-2) |
| B3 `comparability_key` inputs, serialization, hashing | **Resolved** by D-17. The cross-machine consistency method is **decided** (OD-3, CT-4 §4.5) |
| B4 probe configuration column | **Resolved** by D-9 and CT-4 C4-D-1 |
| B5 how analysis obtains `param_b` | **Resolved** by D-4. The Parquet carrier is specified in CT-4 §4.3 |
---

## 1. Purpose and Scope

**Purpose:** one meaning for every shared ID, enum and setting, identical in Java and Python.

**In scope (Register §1.1 to §1.5)**

| Register section | This document |
|---|---|
| 1.1 Identifiers, enums, provenance | §4, §5, §6, §7 |
| 1.2 Mechanism and prompt configuration | §8 |
| 1.3 Experiment definitions | §9, §10 |
| 1.4 Model registry | §11 |
| 1.5 Runtime configuration | §12 |

**Out of scope (defined elsewhere, referenced only)**

| Topic | Owner |
|---|---|
| World, task, tool, oracle schemas | CT-2 |
| HTTP APIs, error envelope, `server_fingerprint` contents, `finish_reason`, API error codes | CT-3 |
| Probe item scoring, record content, Parquet physical schemas, cache table layout, merge and freeze manifests, `family` and `prefix_kind` enums | CT-4 |
| Run states, run events, CLI exit-code semantics, `UnitRow`, analysis tables, predictor artifacts | CT-5 |

**Reference order:** Data Contract Register §2 decisions, then the Master Implementation Specification, then `ARCHITECTURE.md`. The frozen decisions in §0 are confirmed additions to this order. Where a frozen decision changes wording in an earlier document, it is listed in §16.4.

---

## 2. Ownership and Responsibilities

| Section | Maintainer | Reviewer | Contributors |
|---|---|---|---|
| §4–§7 (identifiers, enums, provenance, comparability) | Sachin | Zeeshan | Nikhil, Namrata |
| §8 (mechanism and prompt configuration) | Nikhil | Namrata | None |
| §9–§10 (sampling, experiment definitions) | Sachin | Zeeshan | Namrata |
| §11 (model registry) | Zeeshan | Sachin | None |
| §12 (runtime configuration) | Zeeshan | Sachin | Sachin (lock check, launch flags) |

- Zeeshan approves cross-component architectural decisions. Approval does not replace technical review.
- Any change to `contracts/`, `hp-mech` or `hp-worlds` requires review by a second team member. While no teammate can review, the rule in §16.2 applies.
- The Java reference implementation lives in `hp-contracts` (`edu.hp.contracts`). The Python implementation lives in `hp_inference` (Pydantic v2) and is consumed by `hp_llmops` and `hp_analysis`.

---

## 3. Conventions

| Convention | Rule | Status |
|---|---|---|
| JSON keys | `snake_case` | Frozen |
| Timestamps | ISO-8601 UTC with `Z` suffix and millisecond precision, e.g. `2026-12-18T09:30:15.123Z` | Frozen |
| Hashes | SHA-256, lowercase hexadecimal, 64 characters. One canonical JSON rule for every hash (§7.3). No prefix | Frozen |
| Enum and ID characters | Lowercase `[a-z0-9_-]`. Exceptions: state values `A`/`B`, config IDs (`H0`, `schema_B`, `parser_B`, `decoding_B`, `inter_PB_DB`) and `EXP-<n>` | Frozen |
| Enum matching | Exact, case-sensitive. Unknown values are rejected. No lenient or default mapping | Frozen |
| YAML files | Each file carries an integer `schema_version`. Files are rejected if it is missing or unsupported | Frozen |
| Nullability | A required field is never `null` and never absent. An optional field is `null` or absent only where its table says so | Frozen |
| Encoding | UTF-8, LF line endings | Frozen |

---
## 4. Identifiers (Register §1.1)

### 4.1 Identifier catalogue

| Identifier | Meaning | Format | Uniqueness scope | Required on | Status |
|---|---|---|---|---|---|
| `exp_id` | Experiment definition | `EXP-<n>`, integer `n` in 0 to 9 | Across all `configs/experiments/` files | Experiment files, episode rows | Frozen |
| `run_id` | One execution run | `run-<yyyymmdd>-<hhmmss>-<6 hex>`: UTC creation time plus 6 random lowercase hex characters | Across all runs | Episode and probe rows | Frozen |
| `analysis_id` | One analysis over a dataset (D-3) | `an-<yyyymmdd>-<hhmmss>-<6 hex>`, same rule as `run_id` | Across all analyses | Analysis manifest, analysis output paths | Frozen |
| `slice_id` | The experimental world a record belongs to | Enum, §5 | N/A | Episode, probe, unit rows | Frozen |
| `split` | Task split | Enum, §5 | N/A | Episode rows, task definitions | Frozen |
| `task_id` | One generated task | `<slice_id>-<split>-<task_index, 3 digits>`, e.g. `w1_files-eval-007` | Globally unique | Episode, probe rows | Frozen |
| `prefix_id` | One gold-trajectory prefix | `<task_id>-p<index, 2 digits>`, 0-based index of the prefix within its task | Globally unique | Probe rows | Frozen |
| `episode_id` | One episode record | Lowercase hex SHA-256 of the canonical JSON (§7.3) of the episode logical key (§4.3), as an object with keys `config_id`, `model_id`, `replicate_id`, `slice_id`, `split`, `task_id` | Across all episodes | Episode and turn rows | Frozen |
| `unit_id` | One experimental unit | `<model_id>-<slice_id>-<mechanism>` | One per (`model_id`, `slice_id`, `mechanism`) | Unit rows | Frozen |
| `config_id` | Harness configuration | Enum, §5 | N/A | Episode rows and probe rows (D-9) | Frozen |
| `replicate_id` | Repeat index of an observation | Non-negative integer | Part of the logical keys in §4.3 | Episode and probe rows | Frozen (rules in §4.3) |
| `model_id` | Registered model | `[a-z0-9_-]{1,64}`. Immutable once any data is collected under it | Across `configs/models.yaml` | Episode, probe, unit rows | Frozen |
| `lineage` | Model family | Enum, §5 | N/A | Registry, episode, unit rows | Frozen (mapping of models: OD-2) |
| `comparability_key` | Functional comparability hash | SHA-256 hex, §7 | N/A | Episode and probe rows | Frozen |

**Terminology (D-10, frozen).** `lineage` always means model lineage (Qwen, Llama, and so on). `family` always means **probe family** (P1 to P6). No column, field or enum may use `family` for model lineage, and none may use `lineage` for probe family.

**Opaque-ID rule (frozen).** Identifier formats exist for validation and traceability only. Code must not parse an identifier or derive behaviour from its shape; it must use the explicit columns (`slice_id`, `split`, `task_index`, and so on). `episode_id` is deterministic: the same logical key always yields the same value, which allows crash recovery without duplicate rows. A resumed run keeps its `run_id`.

### 4.2 `run_id` and `analysis_id` (D-3, D-24, frozen)

| Identifier | Identifies |
|---|---|
| `run_id` | One execution run |
| `analysis_id` | One analysis performed on a dataset |

- One analysis may consume rows from many runs. One run may contribute to many analyses. Neither identifier may stand in for the other.
- Analysis outputs are written to `data/analysis/<analysis_id>/`.
- Predictor artifacts remain under `data/artifacts/<id>/`.
- Analyses on unfrozen data (for example EXP-1 at Week 8, or synthetic data) are allowed. They record `dataset_frozen: false`. Only analyses with `dataset_frozen: true` may feed reported results.
- Every analysis writes `analysis_manifest.json` containing at least:

| Manifest field | Meaning |
|---|---|
| `analysis_id` | This analysis |
| `source_run_ids` | All `run_id` values present in the input data |
| `dataset_location` | Location of the dataset analysed |
| `dataset_frozen` | `true` if the dataset is the frozen dataset, otherwise `false` |
| `input_checksums` | SHA-256 of every input file |
| `analysis_config` | Full configuration used, including seed |
| `analysis_code_version` | Git commit of the analysis code |
| `created_at` | Creation time (§3) |

CT-5 §5.1 defines the complete manifest. This list is the minimum CT-1 requires.

### 4.3 Logical primary keys (frozen)

| Dataset | Logical primary key |
|---|---|
| Episodes | `model_id`, `slice_id`, `split`, `task_id`, `config_id`, `replicate_id` |
| Episode turns | `episode_id`, `turn_index` |
| Probes | `model_id`, `slice_id`, `task_id`, `prefix_id`, `family`, `config_id`, `replicate_id` |
| Units | `model_id`, `slice_id`, `mechanism` |

Notes:

- The probe key adds `config_id` (D-9). `state` keeps the meaning defined in the Master Specification: the mechanism state `A` or `B` (§5). It never carries execution status. `state` is not a component of the probe key; `config_id` determines it, and `mechanism` names the mechanism a B row represents (CT-4 C4-D-1).
- No two rows in a dataset may share a logical key. A merge that finds two rows with the same key and different content aborts (CT-4 §4.5).

**Replicate rules (D-1, D-23, frozen)**

| Experiment | `split` | `config_id` | `replicate_id` |
|---|---|---|---|
| EXP-2 calibration | `calib` | `H0` | 0 and 1 |
| EXP-3 main | `eval` | `H0`, `schema_B`, `parser_B`, `decoding_B` | 0 (baseline) |
| EXP-6 stability | `eval` | `H0` | 1, 2, 3 (new). Replicate 0 is reused from EXP-3 |
| EXP-0, EXP-1, EXP-4, EXP-5, EXP-7, EXP-8 | as defined by the experiment | as defined by the experiment | 0 |

- EXP-3 `H0` replicate 0 is the baseline observation. EXP-6 never writes replicate 0.
- Four `H0` replicates (0, 1, 2, 3) therefore exist per (`model_id`, `slice_id`, `task_id`). EXP-6 adds 3,600 new episodes (6 models × 4 worlds × 50 tasks × 3).
- **Reuse eligibility.** EXP-3 replicate 0 may be counted in EXP-6 only if all of these match between the EXP-3 row and the EXP-6 replicates: model identity and model SHA-256, `task_id`, `config_id`, sampling configuration (§9), `task_seed`, `prompts_sha256`, and `comparability_key`. If any differ, the EXP-3 row is a different observation and must not be reused. The EXP-6 definition then fails validation (`CMP_REUSE_INELIGIBLE`).
- Replicates never share cache entries, because `replicate_id` is part of the cache key.

### 4.4 S4 external worlds (D-2, frozen)

- The two S4 worlds are used for **external evaluation only**. All 50 tasks per S4 world use `split = s4`.
- **No S4 probe pool exists.** No probe record may carry an S4 `slice_id`.
- S4 outcomes are never used to train, calibrate or select the predictor. Predictor development and evaluation use the core worlds only.
- A future S4 probe dataset requires a separately allocated, explicitly named probe set and a CT-1 revision (§16). Evaluation tasks must never be reused silently as probe tasks.
- **S4 validation (D-11, frozen).** No S4 probe features are created to fit the existing validation design. How S4 validation works without probe features is defined by CT-5 §5.1 (C5-D-4): S4 reports ground-truth effects and evaluates baselines and the trained predictors using each model's core-world probe features only.

### 4.5 Task seeds (D-13, frozen)

`task_seed = base(split) + 100 × world_index + task_index`

| `split` | `base` |
|---|---|
| `calib` | 1000 |
| `probe` | 2000 |
| `eval` | 3000 |
| `s4` | 4000 |

| `slice_id` | `world_index` |
|---|---|
| `w1_files` | 0 |
| `w2_calendar` | 1 |
| `w3_inventory` | 2 |
| `w4_ledger` | 3 |
| `ood_hospital` | 4 |
| `ood_smarthome` | 5 |

- `world_index` is fixed per world, whatever the split. `task_index` is 0-based and restarts at 0 for each (`slice_id`, `split`). The order in which tasks are indexed is the deterministic generation order defined by CT-2 §4.4.
- `task_index` never exceeds 99, so seeds of different worlds and splits never collide.
- The task number in `task_id` equals `task_index`.
---
## 5. Enums and Allowed Values

| Enum | Allowed values | Status |
|---|---|---|
| `split` | `calib`, `probe`, `eval`, `s4` | Frozen |
| `state` (mechanism state) | `A`, `B`. Mechanism state only, never execution status | Frozen |
| `mechanism` | `schema`, `parser`, `decoding` | Frozen |
| `config_id` | `H0`, `schema_B`, `parser_B`, `decoding_B`, `inter_PB_DB` | Frozen |
| `execution_mode` | `mock`, `real_inference` | Frozen |
| `slice_id` | Core: `w1_files`, `w2_calendar`, `w3_inventory`, `w4_ledger`. S4: `ood_hospital`, `ood_smarthome`. Reserved: `smoke_toy`, `bfcl_mt` | Frozen (D-12) |
| `lineage` | `qwen`, `llama`, `gemma`, `smollm`, `phi` | Frozen (D-15) |
| `failure_reason` | `format_budget`, `step_limit`, `context_overflow`, `goal_unmet`, `side_effect` | Frozen values (definitions and precedence in CT-2 §9) |
| `hardware_profile`, `runtime_profile` | Defined in `configs/gpu_profiles.yaml` (§12) | Frozen as a mechanism |

**`slice_id` rules (frozen)**

- The six core and S4 values are the only worlds in collected data, except for the reserved values below.
- `smoke_toy` is the EXP-0 toy world. It is valid only with `exp_id = EXP-0`. EXP-0 rows are verification output and are rejected by `hp freeze` (`REC_SMOKE_IN_COLLECTION`).
- `bfcl_mt` identifies the optional EXP-8 BFCL tasks. It is valid only with `exp_id = EXP-8` and `split = s4`, and is subject to D-2.
- Adding a new `slice_id` value is a compatible change (§16.3) unless it enters predictor training, which is a breaking change.

**`lineage` rules (frozen)**

- `smollm` and `phi` are separate lineages.
- Adding a lineage value is a compatible change. It must happen before roster lock (Week 9).

**`failure_reason` rules (frozen)**

- Infrastructure failures (`FAILED_INFRA`) are never recorded as an episode `failure_reason` and are never scored as model failures.
- A successful episode carries `failure_reason = null`. No sentinel value exists (D-25).
- Each failed episode carries exactly one primary reason. Precedence among simultaneous causes is defined by CT-2 §9: abnormal endings first, then `goal_unmet`, then `side_effect`.

**Probe `config_id` values (from Register §2; CT-4 owns probe definitions)**

| Probe | Configurations compared | Mechanism changed |
|---|---|---|
| P1 | `H0`, `schema_B`, `parser_B`, `decoding_B` | All three |
| P2 | `H0`, `parser_B` | Parser |
| P3 | `H0`, `schema_B` | Schema |
| P4 | `H0`, `decoding_B` | Decoding |
| P5 (only if the Week-2 gate passes) | `H0`, `schema_B` | Schema |
| P6 | `H0`, `decoding_B` | Decoding |

`inter_PB_DB` is not used by probes. A probe record with any other `config_id` for its family fails validation (`REC_CONFIG_ID_INVALID`).
---
## 6. Provenance Requirements

### 6.1 Mandatory columns on every episode and probe record (D-5, D-8, D-19)

| Column | Type | Required | Nullable | Source and format |
|---|---|---|---|---|
| `llama_cpp_build` | string | Yes | No | `release_tag` in `configs/llama_cpp.lock` |
| `server_fingerprint` | string, opaque | Yes | No | Returned by `POST /v1/runtime/attach` (CT-3). Test doubles must supply a value |
| `comparability_key` | SHA-256 hex | Yes | No | Computed per §7 |
| `ctx_per_slot` | integer | Yes | No | Active runtime profile |
| `slots` | integer | Yes | No | Active runtime profile |
| `cache_type_k` | string | Yes | No | Active runtime profile |
| `cache_type_v` | string | Yes | No | Active runtime profile |
| `machine_id` | string | Yes | No | `[a-z0-9_-]{1,32}`, from the `machine_id` key of the git-ignored file `configs/local.yaml`. Unique per physical machine or Colab shard |
| `git_commit` | string | Yes | No | Full 40-character lowercase hex SHA at launch. A collection run requires a clean working tree (`CFG_DIRTY_TREE`) |
| `contract_version` | integer | Yes | No | Major version of the contract set, currently `1` |
| `created_at` | timestamp (UTC, ms) | Yes | No | Time the row was created |
| `prompts_sha256` | SHA-256 hex | Yes | No | §8.3 |
| `execution_mode` | enum | Yes | No | §5 |
| `hardware_profile` | string | Yes | No | ID in `configs/gpu_profiles.yaml` |
| `runtime_profile` | string | Yes | No | ID in `configs/gpu_profiles.yaml` |

These are 15 columns. The Master Specification lists a single `gpu_profile` column. It is replaced by `hardware_profile` and `runtime_profile` (D-8, D-19). No `gpu_profile` column exists in any record.

### 6.2 Rules (frozen)

- Provenance values are written by Java at row creation and are never edited afterwards.
- A row with a missing or `null` mandatory column is rejected at write time and at validation time (`REC_PROVENANCE_MISSING`).
- Records with different `prompts_sha256` values are not directly comparable. A comparison across different values requires an explicit, documented accounting for the change (`CMP_PROMPT_MISMATCH`).
- Records with `execution_mode = mock` must never appear in collected data. `hp validate` and `hp freeze` reject them (`REC_MOCK_IN_COLLECTION`).
- Records whose `runtime_profile` has `collection_allowed: false` must never appear in collected data (`REC_PROFILE_NOT_COLLECTABLE`).

**Illustrative provenance block** (values are examples)

```json
{
  "llama_cpp_build": "b0000",
  "server_fingerprint": "fp-example",
  "comparability_key": "3b1f6c0e9a7d4f52c8e1a06b7d93f4e2a15c8b60d7e9f31a42c5b8d0e6a79f13",
  "ctx_per_slot": 4096,
  "slots": 2,
  "cache_type_k": "q8_0",
  "cache_type_v": "q8_0",
  "machine_id": "machine-example-1",
  "git_commit": "0123456789abcdef0123456789abcdef01234567",
  "contract_version": 1,
  "created_at": "2026-12-18T09:30:15.123Z",
  "prompts_sha256": "7e04a9d15c2b8f36b19d0e47a3f8c21506d7e9b48a1c3f50d2e64b97c05a18fe",
  "execution_mode": "real_inference",
  "hardware_profile": "laptop_6gb",
  "runtime_profile": "laptop_6gb"
}
```
---
## 7. `comparability_key` (Register §1.1, blocker B3)

### 7.1 Principles (D-7, frozen)

| Comparability type | Meaning | Requirement |
|---|---|---|
| **Functional** | Results can be compared for task success and harness behaviour | Matching output-relevant settings, model identity, model SHA-256, harness prompts, and validated inference behaviour |
| **Performance** | Latency, throughput and hardware-dependent costs can be compared | Equivalent hardware and runtime conditions, or an explicit accounting for the differences |

- `comparability_key` is a deterministic hash of the settings that can affect model **outputs**. It supports **functional** comparability.
- Hardware and runtime **facts** (device, `machine_id`, `hardware_profile`, `runtime_profile`, latency, throughput) are recorded in provenance and are **not** inputs to `comparability_key`.
- Different machines are not assumed to produce identical outputs. Inference consistency must be validated before functional results from different machines are merged. The validation method (OD-3) is specified in CT-4 §4.5.
- Performance comparisons across machines are not made unless hardware and runtime conditions are equivalent or explicitly accounted for.
- Every configuration of a model that is paired for Δ = S_B − S_A must carry the same `comparability_key`.
- Data collected under different `comparability_key` definitions must not be merged. Once collection starts, the definition is frozen (§16).

### 7.2 Inputs (D-17, frozen)

`comparability_key` is computed from exactly this object:

| Input | Type | Source |
|---|---|---|
| `key_version` | integer, `1` | Constant. Incremented only by a breaking change (§16.3) |
| `model_sha256` | SHA-256 hex | Model registry. Identifies the model weights; `model_id` is not an input |
| `prompts_sha256` | SHA-256 hex | §8.3 |
| `sampling` | object | The canonical sampling configuration (§9), all fields except `schema_version`. Decimal fields use the encoding in §7.3 |
| `llama_cpp_build` | string | `release_tag` in `configs/llama_cpp.lock` |
| `ctx_per_slot` | integer | Runtime profile |
| `cache_type_k` | string | Runtime profile |
| `cache_type_v` | string | Runtime profile |
| `flash_attn` | boolean | Runtime profile |

| Excluded from the key | Reason |
|---|---|
| `config_id` | The key must be equal across the configurations paired for Δ |
| `slots`, `gpu_layers` | They are not meant to change what the model computes. Parallel requests can still change a reply slightly (measured, `docs/week2_smoke.md`); this is accepted and EXP-6 measures it. Cross-machine effects are covered by the validation in OD-3 |
| `machine_id`, `hardware_profile`, `runtime_profile`, device, latency, throughput | Hardware and runtime facts (D-7) |
| `server_fingerprint` | Recorded in provenance. Its contents are defined in CT-3 |
| `execution_mode`, `model_id`, `lineage`, timestamps, `git_commit`, `contract_version` | They do not change model output |

### 7.3 Canonical JSON and hashing (D-17, frozen)

One rule serves `comparability_key`, `prompts_sha256`, `episode_id` and every other hash defined in this contract.

1. Serialize the object as JSON in UTF-8 with no insignificant whitespace.
2. Sort object keys by Unicode code point at every level.
3. Integers are written as decimal integers with no leading zeros and no exponent.
4. Booleans are `true`/`false`. Absent optional values are written as `null`. The empty `extra` map is `{}`.
5. Decimal fields (`temperature`, `top_p`) are written as **strings** with exactly six digits after the decimal point, for example `"0.000000"` and `"1.000000"`. Values in `extra` are strings, integers or booleans only. No other floating-point number may appear in a hashed object.
6. Strings use the minimal JSON escapes. No `\u` escape is used for characters that can be written directly.
7. The hash is the SHA-256 of the serialized UTF-8 bytes, written as 64 lowercase hexadecimal characters, with no prefix.

Java and Python must produce identical output for identical input. Shared golden vectors prove it (§14, `CT1-T10`).

### 7.4 Scope of equality (D-17, frozen)

- In a frozen dataset, every `model_id` has exactly one `comparability_key` across all its episode and probe rows.
- `hp merge` aborts when two shards contain rows of the same `model_id` with different keys (`CMP_KEY_MISMATCH`).
- Rows of different models have different keys, because `model_sha256` differs. That is expected.
---

## 8. Mechanism and Prompt Configuration (Register §1.2)

### 8.1 `MechanismConfig`

| Field | Type | Required | Nullable | Allowed values |
|---|---|---|---|---|
| `config_id` | enum | Yes | No | §5 |
| `schema` | enum | Yes | No | `A`, `B` |
| `parser` | enum | Yes | No | `A`, `B` |
| `decoding` | enum | Yes | No | `A`, `B` |

The tuple order is Schema, Parser, Decoding. The `config_id` and the three states are in one-to-one correspondence. Any mismatch is a validation error (`REC_CONFIG_ID_INVALID`).

| `config_id` | `schema` | `parser` | `decoding` |
|---|---|---|---|
| `H0` | A | A | A |
| `schema_B` | B | A | A |
| `parser_B` | A | B | A |
| `decoding_B` | A | A | B |
| `inter_PB_DB` | A | B | B |

- Only the named switches change between configurations. Every other parameter (prompts, sampling, runtime, model) is identical.
- Rollouts and probes both obtain their `MechanismConfig` from this definition and use the same `hp-mech` layer.
- The behaviour behind each state (Schema A/B rendering, Parser A/B rules, Decoding A/B constraints) is defined in CT-2 §6.

```json
[
  {"config_id": "H0",          "schema": "A", "parser": "A", "decoding": "A"},
  {"config_id": "schema_B",    "schema": "B", "parser": "A", "decoding": "A"},
  {"config_id": "parser_B",    "schema": "A", "parser": "B", "decoding": "A"},
  {"config_id": "decoding_B",  "schema": "A", "parser": "A", "decoding": "B"},
  {"config_id": "inter_PB_DB", "schema": "A", "parser": "B", "decoding": "B"}
]
```

### 8.2 Prompt configuration (D-21, frozen)

The prompt configuration is the file `configs/prompts.yaml`. It holds every prompt text that can influence model output. It is authored and frozen by Nikhil before Week 4 (IC-1).

| Field | Type | Required | Notes |
|---|---|---|---|
| `schema_version` | integer | Yes | |
| `components` | map of string to string | Yes | Component name to exact text |

Mandatory components:

| Component | Notes |
|---|---|
| `system_prompt` | Exact system prompt text |
| `format_rules` | Text substituted for `{format_rules}`. One text for all configurations |
| `schema_b_syntax` | Schema B signature syntax definition |
| `parse_error_message` | Fixed message, identical in State A and State B |
| `role_fold_separator` | Separator used by `RoleFoldAdapter` |
| `tool_result_wrapper` | Text around a tool result sent as a user message. Contains `{observation}` once |
| `parse_error_wrapper` | Text around the parse-error notice sent as a user message. Contains `{message}` once, replaced by `parse_error_message` |

Any other template or constant that changes model input must also be a component. The seven components above are the complete list (OD-6, decided 2027-01-02). Task text is sent without a wrapper. The hash rule in §8.3 covers every component present, so adding a component never requires a change to the hash definition.

### 8.3 `prompts_sha256` (D-5, D-21, frozen)

- `prompts_sha256` is the SHA-256 of the canonical JSON (§7.3) of the object `{"components": {<name>: <text>, ...}}`, covering **every** component in `configs/prompts.yaml`.
- If any component changes, the hash changes. If nothing changes, the hash is identical in Java and Python.
- The hash is recorded on every episode and probe record (§6).
- Records produced under different hashes are not directly comparable (§6.2).

**Illustrative file** (text values are placeholders, not the authored prompts)

```yaml
schema_version: 1
components:
  system_prompt: "<authored text>"
  format_rules: "<authored text>"
  schema_b_syntax: "<authored text>"
  parse_error_message: "<authored text>"
  role_fold_separator: "\n\n---\n\n"
```
---
## 9. Sampling Configuration (D-6, D-18, Register §1.3)

The canonical sampling configuration is the file `configs/sampling.yaml`. One configuration applies to every configuration being compared.

| Field | Type | Required | Nullable | Frozen value |
|---|---|---|---|---|
| `schema_version` | integer | Yes | No | `1` |
| `temperature` | decimal | Yes | No | `0.0` |
| `top_p` | decimal | Yes | No | `1.0` |
| `top_k` | integer | Yes | No | `0` (disabled in `llama.cpp`; CT-3 §3.5 confirms the behaviour of the locked build) |
| `max_tokens` | integer | Yes | No | Set by the Week-6 benchmark with the OD-4 rule (§17) |
| `seed_policy` | string | Yes | No | `task_seed`: the model seed of an episode is its `task_seed` (§4.5), the same for every replicate |
| `extra` | map | No | Yes | `{}` |

Rules (frozen):

- All configurations compared in one unit use the **same** sampling configuration.
- `max_tokens` is one value for every runtime profile, so that the key stays equal across machines. The Week-6 benchmark chooses it, and it must fit the smallest collection profile.
- An experiment may declare an override only with an explicit `justification` string. The override is recorded in the run manifest.
- Temperature 0.0 matches the Master Specification's EXP-6 definition (replicates of `H0` at temperature 0). EXP-3 and EXP-6 therefore use the same configuration, as the reuse rule in §4.3 requires.
- A fixed seed does not guarantee identical outputs across different decoding mechanisms. At temperature 0, replicates differ only through runtime nondeterminism, which EXP-6 measures.
- A sampling configuration with a `null` required value cannot be used to start a collection run (`CFG_SAMPLING_UNCONFIRMED`). Until the Week-6 benchmark sets it (OD-4), `max_tokens` is `null` and no collection run may start.

```yaml
schema_version: 1
temperature: 0.0
top_p: 1.0
top_k: 0
max_tokens: null        # set by the Week-6 benchmark (OD-4)
seed_policy: task_seed
extra: {}
```
---
## 10. Experiment Definitions (Register §1.3, Priority P2)

Each experiment is a versioned file `configs/experiments/EXP-<n>.yaml`. Experiment files refer to worlds only by `slice_id` values.

### 10.1 Fields (D-22)

| Field | Type | Required | Notes |
|---|---|---|---|
| `schema_version` | integer | Yes | |
| `exp_id` | string | Yes | `EXP-<n>`, matches the file name |
| `kind` | enum | Yes | `smoke`, `rollout`, `probe` or `analysis` |
| `name` | string | Yes | |
| `models` | list of `model_id` | Yes | Each must exist in `configs/models.yaml` |
| `worlds` | list of `slice_id` | Yes | Core worlds only for probe experiments (D-2) |
| `splits` | list of `split` | Yes | May be empty for `analysis` |
| `tasks_per_slice` | integer | Yes | |
| `configurations` | list of `config_id` | Yes | May be empty for `analysis` |
| `replicates` | list of integer | Yes | May be empty for `analysis` |
| `task_subset` | object | No | `{rule: first_n_by_task_index, n: <integer>}`. Used by EXP-1 with `n: 30` on `eval` |
| `sampling_override` | object | No | Requires `justification` (§9) |
| `reuse` | list of reuse rules | No | Eligibility rule in §4.3 |
| `depends_on` | list of `exp_id` | Yes | Edges in §10.4 (OD-7) |
| `pass_gates` | list of `{gate_id, params}` | Yes | `gate_id` is a named gate known to `hp run`. Registry and parameter values in §10.4 (OD-7) |

- EXP-9 has `kind: analysis`. It runs as an `analysis` job (CT-3 §3.4), not as a rollout.
- A gate that is not in the registry, or an experiment whose `depends_on` is unsatisfied, stops `hp run` with `CFG_REFERENCE_UNRESOLVED`. If the dependency has a run that is already queued or running, the new run is accepted and waits in `QUEUED` (CT-5 §5.3).

### 10.2 Experiment registry (from the Master Specification)

| ID | Name | Scope | Gate or purpose |
|---|---|---|---|
| EXP-0 | Smoke & P5 Feasibility | 1 tiny GGUF (≤ 1B), toy world | Week-2 gate: lock, chat, grammar, `P5ScoringTest` |
| EXP-1 | World 1 MVP Slice | 1 SLM, `w1_files`, 30 eval tasks × 4 configs (120 episodes), 60 prefixes | IC-2, Week 8 |
| EXP-2 | Calibration & Noise Floor | Candidate SLMs, 4 core worlds, 20 calib tasks, `H0`, 2 replicates (960 episodes) | Gate G1: 10–85% success in at least 3 worlds, non-degenerate in the 4th. Locks τ |
| EXP-3 | Main Factorial Rollouts | 6 SLMs × 4 worlds × 50 eval tasks × 4 configs (4,800 episodes) | Ground-truth Δ for the 72 core units |
| EXP-4 | Parser × Decoding Interaction | 6 SLMs × 4 worlds × 50 eval tasks × `inter_PB_DB` (1,200 episodes) | Non-additive interaction |
| EXP-5 | Single-Turn Probe Battery | 6 SLMs × 4 core worlds × 60 prefixes × P1–P6 (12,960 calls; 10,800 if P5 is cut) | Predictor features |
| EXP-6 | Stability Study | 6 SLMs × 4 worlds × 50 eval tasks × `H0` replicates 1–3 (3,600 new episodes), reusing EXP-3 replicate 0 | Run-to-run and parallel-slot nondeterminism |
| EXP-7 | External S4 Core Worlds | 6 SLMs × 2 S4 worlds × 50 tasks × 4 configs (2,400 episodes) | External evaluation only (D-2) |
| EXP-8 | External S4 BFCL (optional) | 20-task Week-12 pilot, then 100 tasks × 6 SLMs × 4 configs if the pilot passes (up to 2,400 episodes) | Optional public-benchmark validation |
| EXP-9 | Cost & m-Ablation | Offline Python analysis of EXP-5 at m ∈ {10, 20, 30, 45, 60} | Locks headline m at ρ ≤ 0.20 |

### 10.3 Illustrative experiment files

Model IDs, world IDs and values are illustrative. The `depends_on` and `pass_gates` fields are required by the schema; their content is in §10.4 and is omitted here.

```yaml
schema_version: 1
exp_id: EXP-3
kind: rollout
name: Main Factorial Rollouts
models: [model_a, model_b, model_c, model_d, model_e, model_f]
worlds: [w1_files, w2_calendar, w3_inventory, w4_ledger]
splits: [eval]
tasks_per_slice: 50
configurations: [H0, schema_B, parser_B, decoding_B]
replicates: [0]
```

```yaml
schema_version: 1
exp_id: EXP-6
kind: rollout
name: Stability Study
models: [model_a, model_b, model_c, model_d, model_e, model_f]
worlds: [w1_files, w2_calendar, w3_inventory, w4_ledger]
splits: [eval]
tasks_per_slice: 50
configurations: [H0]
replicates: [1, 2, 3]
reuse:
  - from_exp_id: EXP-3
    config_id: H0
    replicate_id: 0
    require_equal:
      - model_id
      - model_sha256
      - task_id
      - config_id
      - sampling
      - task_seed
      - prompts_sha256
      - comparability_key
```

### 10.4 Dependencies and gates (OD-7, decided 2027-01-02)

| `exp_id` | `depends_on` | `pass_gates` |
|---|---|---|
| EXP-0 | none | `smoke_ok` |
| EXP-1 | EXP-0 | `rows_complete` |
| EXP-2 | EXP-1 | `rows_complete`, `success_band` (Gate G1) |
| EXP-3 | EXP-2 | `rows_complete` |
| EXP-4 | EXP-3 | `rows_complete` |
| EXP-5 | EXP-2 | `rows_complete` |
| EXP-6 | EXP-3 | `rows_complete` |
| EXP-7 | EXP-2 | `rows_complete` |
| EXP-8 (optional) | EXP-2 | `bfcl_pilot_ok` |
| EXP-9 | EXP-3, EXP-5 | `cost_ratio` |

A dependency is satisfied when it has a `COMPLETED` run and all its gates passed on the rows stored for it, over all its runs.

| `gate_id` | `params` | Passes when |
|---|---|---|
| `smoke_ok` | none | The lock, chat and grammar checks pass. The `P5ScoringTest` result is reported but does not fail the gate, because P5 may be cut |
| `rows_complete` | none | Every expected logical key is stored (CT-4 §4.5, completeness) |
| `success_band` | `min_rate: 0.10`, `max_rate: 0.85`, `min_worlds: 3`, `min_models: 6`, `min_lineages: 4` | At least `min_models` models from at least `min_lineages` lineages pass. A model passes when its `H0` success rate, over both replicates, is inside the band (ends included) in at least `min_worlds` core worlds, and is neither 0 nor 1 in the remaining one |
| `bfcl_pilot_ok` | `min_rate: 0.10`, `max_rate: 0.85` | All 20 pilot tasks are complete and the `H0` success rate is inside the band |
| `cost_ratio` | `max_rho: 0.20` | The headline m rule of CT-5 §5.1 finds an m with mean ρ at most `max_rho` |

The checkpoints IC-0 to IC-4 are judged by people. They are not gates in an experiment file.

---

## 11. Model Registry (Register §1.4)

`configs/models.yaml` is the authoritative model registry. It holds 6 primary and 2 reserve models across at least 4 lineages. Reserves replace failed primaries and never add units.

### 11.1 Fields (D-16, frozen)

| Field | Type | Required | Nullable | Notes |
|---|---|---|---|---|
| `schema_version` | integer | Yes | No | File level |
| `model_id` | string | Yes | No | Unique in the file. Format in §4.1 |
| `role` | enum | Yes | No | `primary`, `reserve` or `candidate`. `candidate` is allowed only before roster lock (Week 9) |
| `gguf_file` | string | Yes | No | File name of the GGUF, resolved against the `models_dir` key of `configs/local.yaml`. One GGUF per `model_id` |
| `sha256` | SHA-256 hex | Yes | No | Verified by `hp_llmops` on every machine |
| `lineage` | enum | Yes | No | §5 |
| `param_b` | number | Yes | No | Nominal model size in billions of parameters, taken from the model's published size |

- Properties read from the GGUF at verification (layer counts, head sizes, context length, chat template, system-role support) are not stored in the registry.
- **Provisional roster (OD-2, decided 2027-01-02).** Primary: `qwen3_4b_instruct_2507`, `llama3_2_1b`, `llama3_2_3b`, `gemma3_1b`, `gemma3_4b`, `phi4_mini`. Reserve, in order: `smollm2_1_7b`, `qwen2_5_1_5b`. The file keeps `role: candidate` until the lock. A primary that fails `GrammarLiveTest` with both constraint kinds, does not fit `laptop_6gb`, or fails Gate G1 is replaced by the next reserve.
- A model that writes a reasoning section by default cannot be on the roster while the locked build rejects `json_schema` with reasoning turned off (`docs/models_record.md`).
- Roster validation (applied at roster lock): exactly 6 `primary` and 2 `reserve` entries, no `candidate` entries, at least 4 distinct `lineage` values, unique `model_id`, unique `sha256`.

### 11.2 `param_b` delivery to Python (D-4, frozen)

- `configs/models.yaml` remains the single authoritative source. Java reads it.
- Java writes `param_b` (and `lineage`) into the relevant Parquet exports, keyed by `model_id`. CT-4 §4.3 specifies which exports carry them and their physical types.
- Python reads `param_b` **only** from Parquet. Python analysis never reads `configs/models.yaml`.
- `param_b` must have exactly one value per `model_id` across all exported data. Conflicting values fail validation (`REC_PARAM_B_CONFLICT`).

### 11.3 Illustrative registry

```yaml
# Illustrative placeholders. Not the real roster.
schema_version: 1
models:
  - model_id: model_a
    role: primary
    gguf_file: model_a.gguf
    sha256: "1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b"
    lineage: qwen
    param_b: 1.5
  - model_id: model_g
    role: reserve
    gguf_file: model_g.gguf
    sha256: "2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c"
    lineage: llama
    param_b: 3
```
---

## 12. Runtime Configuration (Register §1.5, D-8, D-20)

### 12.1 Three distinct concepts (frozen)

| Field | Identifies | Examples from the specification |
|---|---|---|
| `execution_mode` | Whether real inference or a mock is used | `mock`, `real_inference` |
| `hardware_profile` | The hardware available | `laptop_6gb`, `cloud_colab_16gb`, `lab_32gb` |
| `runtime_profile` | How inference is configured on that hardware | `laptop_6gb`, `laptop_6gb_single`, `cloud_colab_16gb` |

- `cpu_smoke` is a **runtime profile** on the hardware profile `cpu`. It is not a hardware profile and not an `execution_mode`.
- `mock` is never a hardware profile or a runtime profile.
- `execution_mode = mock` is never permitted for data collection (§6.2).

### 12.2 `configs/gpu_profiles.yaml`

| Field | Type | Required | Nullable | Notes |
|---|---|---|---|---|
| `schema_version` | integer | Yes | No | |
| `hardware_profiles[].id` | string | Yes | No | Unique |
| `hardware_profiles[].vram_gb` | number | Yes | Yes | `null` when not fixed (lab GPU) |
| `hardware_profiles[].ram_gb` | number | Yes | Yes | |
| `runtime_profiles[].id` | string | Yes | No | Unique |
| `runtime_profiles[].hardware_profile` | string | Yes | No | Must reference an existing hardware profile |
| `runtime_profiles[].slots` | integer | Yes | Yes | `null` while pending benchmark |
| `runtime_profiles[].ctx_per_slot` | integer | Yes | Yes | `null` while pending benchmark |
| `runtime_profiles[].cache_type_k` | string | Yes | No | |
| `runtime_profiles[].cache_type_v` | string | Yes | No | |
| `runtime_profiles[].flash_attn` | boolean | Yes | No | |
| `runtime_profiles[].gpu_layers` | integer or `all` | Yes | No | `0` for CPU-only |
| `runtime_profiles[].status` | enum | Yes | No | `ready` or `pending_benchmark` |
| `runtime_profiles[].collection_allowed` | boolean | Yes | No | `false` for `cpu_smoke` |

Rules (frozen):

- A runtime profile with `status: pending_benchmark` cannot be selected for data collection (`CFG_PROFILE_PENDING`).
- A runtime profile with `collection_allowed: false` cannot be selected for data collection (`CFG_PROFILE_NOT_COLLECTABLE`).
- `ctx_per_slot` and `slots` are the values the supervisors use to launch `llama-server`, and the values recorded in provenance.
- Only the typed fields above are allowed. Free-form launch arguments (`extra_args`) are not part of a profile. A new flag requires a schema change (§16).
- `gpu_profile` is not a field of any file or record.

```yaml
# Values taken from the Master Specification where stated; pending values are null.
schema_version: 1
hardware_profiles:
  - { id: laptop_6gb,        vram_gb: 6,    ram_gb: 16 }
  - { id: cloud_colab_16gb,  vram_gb: 16,   ram_gb: null }
  - { id: lab_32gb,          vram_gb: null, ram_gb: 32 }
  - { id: cpu,               vram_gb: 0,    ram_gb: null }
runtime_profiles:
  - id: laptop_6gb
    hardware_profile: laptop_6gb
    slots: 2
    ctx_per_slot: 4096
    cache_type_k: q8_0
    cache_type_v: q8_0
    flash_attn: true
    gpu_layers: all
    status: ready
    collection_allowed: true
  - id: laptop_6gb_single
    hardware_profile: laptop_6gb
    slots: 1
    ctx_per_slot: null          # pending Week-6 benchmark
    cache_type_k: q8_0
    cache_type_v: q8_0
    flash_attn: true
    gpu_layers: all
    status: pending_benchmark
    collection_allowed: true
  - id: cloud_colab_16gb
    hardware_profile: cloud_colab_16gb
    slots: 4
    ctx_per_slot: 4096
    cache_type_k: q8_0
    cache_type_v: q8_0
    flash_attn: true
    gpu_layers: all
    status: ready
    collection_allowed: true
  - id: lab_32gb
    hardware_profile: lab_32gb
    slots: null                 # pending Week-6 benchmark
    ctx_per_slot: null
    cache_type_k: q8_0
    cache_type_v: q8_0
    flash_attn: true
    gpu_layers: all
    status: pending_benchmark
    collection_allowed: true
  - id: cpu_smoke
    hardware_profile: cpu
    slots: 1
    ctx_per_slot: 2048
    cache_type_k: f16
    cache_type_v: f16
    flash_attn: false
    gpu_layers: 0
    status: ready
    collection_allowed: false
```

### 12.3 `configs/llama_cpp.lock`

The lock pins the exact `llama.cpp` release. `LlamaServerManager` compares `bin/<platform>/llama-server --version` with the lock and refuses to start on mismatch (`LOCK_MISMATCH`). The lock is written after the Week-2 smoke and P5 tests. The value recorded in `llama_cpp_build` is `release_tag`. No additional fields are needed (OD-5).

```yaml
# Complete structure (OD-5).
schema_version: 1
release_tag: "b0000"
version_string: "<expected output of llama-server --version>"
```

### 12.4 Fixed launch arguments (decided 2027-01-02)

`LlamaServerManager` adds these arguments to **every** launch, on every machine and profile. They are constants, not profile fields.

| Argument | Why |
|---|---|
| `--no-cache-prompt` | With the prompt cache on, a reply depends on earlier requests |
| `--min-p 0` | The server's own default is 0.05. Only `sampling.yaml` may control sampling |
| `--chat-template-kwargs {"date_string":"26 Jul 2024"}` | The Llama 3.2 template otherwise writes today's date into every prompt. The value is the template's own fallback. Templates that do not use it are unaffected |

- They are not part of `comparability_key` or `server_fingerprint`, and `llama-server` does not report them. The Java launcher test must check that they are present.
- Changing one after data collection has started is a breaking change (§16.3).

---

## 13. Validation and Error Handling

Validation runs at four points: configuration load, row write, `hp merge` / `hp freeze` / `hp validate`, and analysis start (Python re-verifies the invariants it depends on).

| Code | Raised when | Exit code |
|---|---|---|
| `CFG_SCHEMA_INVALID` | A config file violates its schema or `schema_version` is missing or unsupported | 2 |
| `CFG_UNKNOWN_ENUM` | An enum value is not in the allowed set | 2 |
| `CFG_DUPLICATE_ID` | A duplicate `model_id`, profile ID, `exp_id` or `sha256` | 2 |
| `CFG_REFERENCE_UNRESOLVED` | A referenced `model_id`, `slice_id`, profile or `exp_id` does not exist | 2 |
| `CFG_PROFILE_PENDING` | A `pending_benchmark` runtime profile is selected for collection | 2 |
| `CFG_SAMPLING_UNCONFIRMED` | A collection run starts with an unconfirmed sampling configuration | 2 |
| `CFG_PROFILE_NOT_COLLECTABLE` | A runtime profile with `collection_allowed: false` is selected for collection | 2 |
| `CFG_DIRTY_TREE` | A collection run starts with uncommitted changes | 2 |
| `LOCK_MISMATCH` | `llama-server --version` does not match `llama_cpp.lock` | 2 |
| `MODEL_HASH_MISMATCH` | A GGUF SHA-256 differs from the registry | 2 |
| `PROMPT_HASH_MISMATCH` | Recomputed `prompts_sha256` differs from the recorded one | 2 |
| `REC_PROVENANCE_MISSING` | A mandatory provenance column is missing or null | 4 |
| `REC_PK_DUPLICATE` | Two rows share a logical key (§4.3) | 4 |
| `REC_CONFIG_ID_INVALID` | `config_id` does not match its `MechanismConfig`, or is not allowed for the probe family | 4 |
| `REC_MOCK_IN_COLLECTION` | A row has `execution_mode = mock` in collected or frozen data | 4 |
| `REC_PROFILE_NOT_COLLECTABLE` | A row has a runtime profile with `collection_allowed: false` in collected or frozen data | 4 |
| `REC_SMOKE_IN_COLLECTION` | An EXP-0 row (or `slice_id = smoke_toy`) is in collected or frozen data | 4 |
| `REC_ID_INVALID` | An identifier does not match its format in §4.1, or `episode_id` does not match its logical key | 4 |
| `REC_PARAM_B_CONFLICT` | More than one `param_b` value for a `model_id` | 4 |
| `REC_S4_PROBE` | A probe record carries an S4 `slice_id` (D-2) | 4 |
| `CMP_KEY_MISMATCH` | Rows paired for Δ or merged as functionally comparable have different `comparability_key` values | 4 |
| `CMP_PROMPT_MISMATCH` | Compared rows have different `prompts_sha256` values | 4 |
| `CMP_SAMPLING_MISMATCH` | Compared configurations use different sampling configurations without a documented override | 4 |
| `CMP_REUSE_INELIGIBLE` | An EXP-6 reuse rule fails the eligibility check in §4.3 | 4 |

Rules:

- Exit codes follow the CLI convention (2 = Config/Lock, 4 = Validation).
- Validation reports all failures it finds in one pass, each with the file or row key and the code.
- Validation never silently repairs, defaults or coerces a value.
- API error codes (`BAD_REQUEST`, `TIMEOUT` and so on) are defined in CT-3, not here.

---

## 14. Cross-Language Consistency (Java and Python)

- Every enum in §5 has exactly one set of string values, used on the wire, in YAML, in JSON and in Parquet. Java enums in `edu.hp.contracts` and Python enums or `Literal` types in `hp_inference` must expose exactly these strings.
- Required, nullable and optional rules in this document apply identically in both languages. Pydantic models use strict mode for contract types, and Java records reject unknown fields and unknown enum values.
- Logical types: identifiers and enums are strings, `replicate_id`, `slots` and `ctx_per_slot` are integers, `created_at` is a UTC timestamp with millisecond precision, hashes are 64-character lowercase hex strings. CT-4 defines the physical Parquet types.
- Every hash defined in this contract (`prompts_sha256`, `comparability_key`) must be produced identically by Java and Python from the same input. Parity is proven with shared fixtures. Hash parity uses the canonical JSON rule in §7.3.
- The same fixture set under `contracts/fixtures/ct1/` (valid and invalid examples for every config file, enum and record rule above) is loaded by both the JUnit and pytest suites. A fixture accepted by one language and rejected by the other fails CI.
- Python never reads `configs/models.yaml` (D-4). Java never recomputes statistics.

---
## 15. Acceptance Tests

| Test | Verifies | Blocked by |
|---|---|---|
| `CT1-T01 EnumParityTest` | Java and Python expose identical values for every enum in §5 | None |
| `CT1-T02 MechanismConfigTest` | The five tuples in §8.1 round-trip, and any `config_id` / tuple mismatch is rejected | None |
| `CT1-T03 ProvenanceCompletenessTest` | Every episode and probe row has all 15 columns (§6.1), all non-null. No `gpu_profile` column exists | None |
| `CT1-T04 ReplicatePlanTest` | EXP-3 and EXP-6 plans yield no duplicate logical key. EXP-6 writes only replicates 1 to 3. Ineligible reuse is rejected | None |
| `CT1-T05 S4ExclusionTest` | No probe row has an S4 `slice_id`. S4 rows use `split = s4`. Predictor training inputs contain no S4 rows. No S4 probe-feature rows exist (D-11) | None |
| `CT1-T06 AnalysisIdTest` | `analysis_id` is distinct from `run_id`, outputs go to `data/analysis/<analysis_id>/`, and the manifest has the §4.2 fields | None |
| `CT1-T07 ParamBTest` | `param_b` is in the Parquet exports, has one value per `model_id`, and analysis succeeds with `models.yaml` absent | None |
| `CT1-T08 PromptsHashTest` | `prompts_sha256` changes when any component changes, is stable otherwise, covers a newly added component, and matches between Java and Python | None |
| `CT1-T09 SamplingConsistencyTest` | All configurations in a unit share one sampling configuration. An override without `justification` is rejected. A `null` `max_tokens` blocks a collection run | The Week-6 value of `max_tokens` |
| `CT1-T10 ComparabilityKeyGoldenTest` | Golden vectors give identical `comparability_key` in Java and Python. Changing only `slots`, `gpu_layers`, `machine_id` or profile IDs does not change the key. Changing any listed input does | None |
| `CT1-T11 ProfileSeparationTest` | `mock` and `collection_allowed: false` profiles are rejected in collected data. `pending_benchmark` profiles cannot be selected. Profile references resolve | None |
| `CT1-T12 ProbeConfigIdTest` | Every probe row has a `config_id` that is allowed for its family (§5) | None |
| `CT1-T13 ConfigFixtureTest` | Valid fixtures for `models.yaml`, `gpu_profiles.yaml`, `llama_cpp.lock`, `prompts.yaml`, `sampling.yaml` and experiment files load. Each invalid fixture fails with its expected code in §13 | None |
| `CT1-T14 TimestampTest` | `created_at` serializes as UTC with `Z` and millisecond precision in both languages | None |
| `CT1-T15 IdentifierFormatTest` | Every identifier matches §4.1. `episode_id` is reproduced from its logical key identically in Java and Python | None |
| `CT1-T16 TaskSeedTest` | `task_seed` matches §4.5 for every (world, split, task index), with no collisions | None |

CT-1 is accepted when every test not blocked passes on Ubuntu and Windows CI, and every blocked test has been unblocked and passes.
---

## 16. Versioning and Change Control

### 16.1 Versions

| Version | Meaning |
|---|---|
| `contract_version` | Major version of the contract set, currently `1`. Equals the value of the `X-HP-Contract` header |
| CT-1 document version | `1.0` at first approval. Minor bumps for compatible additions, major bumps for breaking changes |
| `schema_version` | Integer in each YAML file. Incremented when that file's structure changes |

### 16.2 Freeze

Contracts v1 are frozen at Week 3 (IC-1). Prompts are frozen before Week 4. After the freeze, every change to this document requires a written change request, review by a second team member, and approval by Zeeshan.

**While no teammate can review (decided 2027-01-02).** A change may be merged when Zeeshan approves it, every automatic check passes, and the change is listed in `docs/DECISIONS.md`. It is recorded as not reviewed. The same rule applies to `contracts/`, `hp-mech` and `hp-worlds`.

### 16.3 Change classes

| Change | Class | Effect |
|---|---|---|
| Adding an optional field or a new enum value used only by new data | Compatible | Minor version bump. Fixtures updated |
| Closing an open decision | Compatible | Minor version bump. The Section 17 entry records the decision |
| Changing a field's meaning, type or requirement, removing a value, or changing the definition of `comparability_key` or `prompts_sha256` | Breaking | Major bump. `contract_version` increments. Data collected under the old definition is not merged with data collected under the new one |
| Starting an S4 probe dataset | Breaking | Requires an explicit allocation and a CT-1 revision (§4.4) |

After data collection begins, the `comparability_key` and `prompts_sha256` definitions are never changed in place.

### 16.4 Supersession notes

| Earlier wording | Now |
|---|---|
| Analysis outputs in `data/analysis/<run_id>/` (Master Specification, `ARCHITECTURE.md`) | `data/analysis/<analysis_id>/` (D-3) |
| "All configurations for a given model MUST execute on the same hardware/comparability key" (Master Specification §8) | Functional pairing requires the same `comparability_key` plus validated inference consistency. Hardware identity is not part of the key (D-7). Performance comparisons still require equivalent hardware |
| "S4 probe pool halved" in the contingency cut list (Master Specification §16.3) | No S4 probe pool exists (D-2). The cut applies to S4 rollouts only |
| Provenance lists 12 columns including `gpu_profile` | 15 columns: `gpu_profile` is replaced by `hardware_profile` and `runtime_profile`, and `prompts_sha256` and `execution_mode` are added (D-5, D-8, D-19) |
| Probe identified by `state` alone (Master Specification §12) | Probe records also carry `config_id` (D-9). `state` keeps its A/B meaning |
| `cpu_smoke / mock` as one profile row (Master Specification §7) | `cpu_smoke` is a runtime profile on hardware `cpu`. `mock` is an `execution_mode` (D-8, D-20) |
---
## 17. Open Decisions (decided 2027-01-02)

All items below were decided on 2027-01-02 by Zeeshan, for every owner, without a teammate's review. Reasons are in [DECISIONS.md](../DECISIONS.md). "Rule fixed" means the value still comes from a measurement.

| ID | Decision needed | Blocks | Owner (with) | Decision (2027-01-02, Zeeshan) |
|---|---|---|---|---|
| OD-2 | Mapping of every registered model to its `lineage`, and the final roster | §11, family-level validation | Zeeshan (Sachin) | Provisional roster in §11.1. Final at the Week-9 lock |
| OD-3 | Method that validates inference consistency across machines before shards are merged | Merging shards from different machines | Zeeshan (Sachin) | **Decided.** One machine per model. Otherwise a passing consistency record, CT-4 §4.5 |
| OD-4 | `max_tokens` value in `configs/sampling.yaml` | Starting any collection run, `comparability_key` values | Zeeshan (Sachin) | **Rule fixed, value in Week 6.** 99th percentile of completion tokens over replies that ended with `stop`, × 1.25, rounded up to a multiple of 64, at most 512. The largest value over the candidates is used. Until then `null` |
| OD-5 | Additional fields of `configs/llama_cpp.lock` beyond `release_tag` and `version_string` | `CT1-T13` for those fields | Zeeshan (Sachin) | **Decided.** None needed |
| OD-6 | Complete list of prompt components in `configs/prompts.yaml` | Prompt freeze before Week 4 | Nikhil (Namrata) | **Decided.** The seven components in §8.2. The texts are still to be written (R1-N2) |
| OD-7 | Experiment `depends_on` edges, named gate registry and gate parameter values | Experiment files (§10.1) | Sachin (Zeeshan) | **Decided.** §10.4 |
| OD-10 | How the `inter_PB_DB` interaction appears in unit and analysis outputs, since `mechanism` has three values | CT-5 §5.1 | Zeeshan (Namrata) | **Decided.** `interactions.parquet` only, CT-5 derived rule 7.1 |

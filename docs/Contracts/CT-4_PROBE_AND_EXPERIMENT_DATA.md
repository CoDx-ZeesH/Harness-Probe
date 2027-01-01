# CT-4: Probe and Experiment Data

**Project:** Harness-Probe (28_CS_4G_17) · **Baseline:** 1.0 · **Document date:** 18 December 2026
**Contract:** CT-4 (Priority P1; §4.4 P2; §4.5 merge and freeze P3) · **Contract major version:** 1 · **Depends on:** CT-1, CT-2, CT-3
**Document status:** Decisions C4-D-1 to C4-D-5 are **frozen**. The derived rules in §6 were confirmed, and the items in §7 decided, on 2027-01-02.

---

## Who this document is for

This contract defines what Java records for episodes and probes, how it is stored and cached, what is exported to Python, and how shards are validated, merged and frozen. It fixes **record content, meaning, keys, storage behaviour and responsibilities**. It does not define execution behaviour (CT-2), HTTP APIs (CT-3), or analysis tables and predictor artifacts (CT-5).

| Reader | What to use it for |
|---|---|
| **Namrata** (maintainer §4.1, §4.4; `ProbeEngine`, `PrefixExtractor`, QA UI) | §4.1, §4.4 |
| **Nikhil** (maintainer §4.2; `EpisodeRunner`) | §4.2 |
| **Sachin** (maintainer §4.3, §4.5; storage, cache, `hp merge`, `hp freeze`, `hp validate`) | §4.3, §4.5, §5 |
| **Zeeshan** (reviewer; Python reads these exports) | Everything. Checks that analysis can rely on every guarantee stated here |

**Status labels:** *Frozen* (confirmed), *Derived* (follows from the Master Specification, `ARCHITECTURE.md`, CT-1, CT-2 or CT-3; confirmed 2027-01-02; §6), *Implementer-defined* (owner decides, a test proves it), *OPEN* (no item has this status since 2027-01-02; §7).

---

## 0. Decision Summary

| ID | Frozen decision | Section |
|---|---|---|
| C4-D-1 | In probe rows, `config_id` fixes the mechanism state. `H0` means state `A`. A B configuration means state `B` for the one mechanism it switches. `state` is a stored column and is **not** part of the probe key. `mechanism` names the mechanism whose B state the row represents. An `H0` row is stored once with `mechanism = null`, and Python joins it to each mechanism when building features. Closes CT-1 OD-8. | §4.1 |
| C4-D-2 | The probe cost ratio ρ counts tokens **once per distinct model request** within the feature set being costed, at the request's original cost. An identical request is made once for the whole probe battery (register §2). A row that re-parses another row's reply, or reuses another family's identical request, records no tokens of its own and names its source row. A reply served from the response cache (for example after a resume) still counts at original cost. Closes register blocker B8. | §4.1, §4.3 |
| C4-D-3 | `episode_turns` stores the raw reply and the parsed result of every assistant turn. The final-state difference is stored with the episode's last turn row. `episodes` carries no large text. Probes keep `raw_reply`. Closes register blocker B6 and CT2-OP-5. | §4.2 |
| C4-D-4 | A reused EXP-3 replicate-0 row is not copied. It stays once, under its original `exp_id`. EXP-6 declares the reuse, and `hp validate` checks eligibility. Analysis selects replicates by key, not by `exp_id`. | §4.2, §4.5 |
| C4-D-5 | The column names, meanings and keys in this document are fixed. Physical Parquet types, row-group sizes, compression level details and DuckDB table names are implementer-defined. A column not listed is not part of an export. | §4.3 |

**Closed items from other contracts:** CT-1 OD-8 and blockers B6 and B8 (above); CT2-OP-4 is closed by derivation (§6.3 item 4); CT3-OP-6 is closed by derivation (§6.7). The P1 call-count discrepancy is closed by register §2 (C4-D-2). CT-1 OD-3 is closed in §4.5.

---

## 1. Purpose, Scope and Boundaries

| In scope | Section |
|---|---|
| Probe families P1 to P6, prefixes, probe records, and the boundary between item scoring and aggregation | §4.1 |
| Episode and turn records, and the relationships between episodes, probes, tasks, units, configurations and replicates | §4.2 |
| DuckDB, SQLite, Parquet exports, response cache, Java-to-Python handoff, failure and missing-data handling | §4.3 |
| Human QA ratings | §4.4 |
| Manifest, validation, merge, freeze | §4.5 |

| Out of scope (referenced only) | Owner |
|---|---|
| Identifiers, enums, provenance columns, `comparability_key`, sampling file, replicate rules, model registry | CT-1 |
| Episode loop, termination, failure reasons, worlds, oracle, mechanisms | CT-2 |
| `/v1/generate`, `/v1/score`, jobs, `server_fingerprint`, retries | CT-3 |
| Run states and events, `UnitRow`, `units.parquet`, analysis manifest, predictor artifact, S4 validation, the formulas for Q, f_p, Δ and ρ | CT-5 |

**Boundaries (frozen)**

- Java writes episode, turn, probe and QA data. Python reads these as Parquet only and never queries Java's databases (CT-1 D-4).
- Item-level values are computed by Java at write time. Aggregation into unit features and ρ is Python's (CT-5).
- Probes and rollouts use the same `hp-mech` classes (CT-2 §6.7).
- No S4 probe record may exist (CT-1 §4.4).

---

## 2. Ownership

| Section | Maintainer | Reviewer | Contributors | Reason |
|---|---|---|---|---|
| §4.1 Probe definitions and records | Namrata | Zeeshan | Nikhil (parsing) | Namrata owns probe execution. Zeeshan consumes the records |
| §4.2 Episode and turn content | Nikhil | Zeeshan | Namrata (Tab 3 needs) | Nikhil owns episode execution |
| §4.3 Storage and cache | Sachin | Zeeshan | Namrata (probe cache reuse) | Sachin owns storage. Zeeshan reads the exports |
| §4.4 Human QA ratings | Namrata | Zeeshan | Sachin (storage, export) | Namrata owns QA. Zeeshan computes agreement |
| §4.5 Manifest, merge, freeze | Sachin | Zeeshan | None | Sachin owns merge, freeze and validation |

Zeeshan approves cross-component decisions. A change to a column set requires review by both the writing and the reading owner.

---

## 3. Common Data Rules

These rules apply to every dataset in this contract.

| Rule | Detail |
|---|---|
| Identifiers and enums | As defined by CT-1 §4 and §5. Not repeated here |
| Provenance | Every episode row and probe row carries the 15 provenance columns of CT-1 §6.1, written by Java at row creation and never edited. A null or missing value is rejected (`REC_PROVENANCE_MISSING`) |
| Keys | Logical primary keys are those in CT-1 §4.3. No two rows in a dataset share a key |
| Opaque IDs | Code uses explicit columns, never the shape of an identifier (CT-1 §4.1) |
| `param_b` and `lineage` | Both are columns of `episodes` and `probes`, exactly one `param_b` per `model_id` (CT-1 §11.2, `REC_PARAM_B_CONFLICT`) |
| Timestamps | UTC, millisecond precision (CT-1 §3) |
| Execution mode | `execution_mode = mock` rows never enter collected data (`REC_MOCK_IN_COLLECTION`) |
| Hashes | Lowercase hex SHA-256, canonical JSON as in CT-1 §7.3 |
| Mechanism state | `A` or `B` is the mechanism state (CT-1 §5). It never denotes execution status |

**Configuration and mechanism mapping.** CT-1 §8.1 defines how `config_id` maps to the three mechanism switches. CT-4 uses it without redefining it: `H0` has every mechanism in state `A`. `schema_B`, `parser_B` and `decoding_B` each switch one mechanism to `B`. `inter_PB_DB` switches parser and decoding (its representation in unit outputs is CT-5, CT-1 OD-10).

---

## 4. Contract Sections

### 4.1 Probe Definitions and Records

#### Prefixes

`PrefixExtractor` slices gold-trajectory prefixes from the disjoint **probe** split of each **core** world. Per world there are 60 prefixes:

| `prefix_kind` | Count | Position in the gold trajectory |
|---|---|---|
| `early` | 20 | Step 0 (no tool call yet) |
| `middle` | 25 | After at least one tool call |
| `completion` | 15 | Where the final answer is expected |

- A prefix is a pure function of the task and its gold trajectory (CT-2 §4.3). Selection of tasks and positions is deterministic ("Probe item definitions" below). At least 25 probe tasks have 3 or more gold steps (CT-2 §4.4).
- Each probe task yields exactly one prefix, so every `prefix_id` ends in `p00` (derived, §6.1).
- Probe rows exist only for core `slice_id` values.

#### Probe families (frozen by the Master Specification)

| Family | Prefixes used | Calls per model and world | What a row measures | Mechanism it diagnoses |
|---|---|---|---|---|
| P1 Next-Call Accuracy | `early` + `middle` (45) | 90 | Exact next tool and arguments match against the gold call. Also baseline B5 | All three. Configurations `H0`, `schema_B`, `parser_B`, `decoding_B` (CT-1 §5) |
| P2 Format Validity | All 60, under `H0` | 60 | Whether a raw reply that fails Parser A succeeds under Parser B | Parser |
| P3 Schema Reading | `early` + `middle` (45) | 90 | Tool and argument accuracy under Schema B versus Schema A, after parsing | Schema |
| P4 Action Calibration | All 60 (45 tool-call, 15 final) | 120 | Suppression of a negated tool call under Decoding B versus A | Decoding |
| P5 Token Log-Prob | `early` + `middle` (45) | 90 | Unconstrained token-ID log-probability of the canonical gold call, Schema A versus B. Active only if `P5ScoringTest` passed (CT-3 §3.3) | Schema |
| P6 Error Recovery | `early` + `middle` (45) | 90 | Recovery after a synthetic broken call and an error turn is appended | Decoding. Configurations `H0`, `decoding_B` (CT-1 §5) |

- The configurations compared by each family are fixed by CT-1 §5. A probe row with any other `config_id` for its family fails validation (`REC_CONFIG_ID_INVALID`).
- **P1 stays within 90 calls (register §2).** Its `parser_B` row re-parses the reply of its own `H0` call, and its `schema_B` row reuses P3's identical `schema_B` request. Both are derived rows (below). Java generates an identical request only once.
- Totals per model and world: 540 calls, or 450 without P5. Over 6 models and 4 worlds this gives 12,960, or 10,800 (EXP-5).
- Every item value is defined so that **higher is always better**. Harm metrics are negated.
- The synthetic broken call in P6 is deterministic given the task and prefix, and is defined in "Probe item definitions" below.
- Probe prompts, constraints and parsing use the `hp-mech` classes, the same `MechanismConfig` and the same prompt configuration as rollouts (CT-2 §6.7).

#### State, configuration and mechanism (C4-D-1)

- Each probe row is one measured item for one family, one prefix and one configuration.
- `config_id` fixes `state`: `H0` gives `A`. A B configuration gives `B` for the single mechanism it switches. `inter_PB_DB` is not used by probes.
- `mechanism` is the mechanism whose B state the row represents. For `H0` rows `mechanism` is `null`: the row is stored once and serves every mechanism that compares against it.
- Python builds the feature `f_p(u) = Q(p,B,u) − Q(p,A,u)` by joining `H0` rows to the B rows of the mechanism (CT-5).

#### Derived rows (C4-D-2)

A derived row needs no model request of its own. There are two kinds:

| Kind | Example | `source_family` | `source_config_id` |
|---|---|---|---|
| Re-parse | P2 and P1 `parser_B`: the raw reply of the family's own `H0` call is parsed again under Parser B | The row's own family | `H0` |
| Reuse | P1 `schema_B`: the identical `schema_B` request of P3 for the same prefix | `P3` | `schema_B` |

- A derived row has `tokens_in = 0`, `tokens_out = 0` and `from_cache = false`. Its source row (same model, prefix and replicate, the named family and configuration) holds the reply and the tokens.
- A row that made its own request has `source_family = null` and `source_config_id = null`, and records the request's tokens.
- Which family owns a request that other families reuse is fixed by the probe item definitions below. The P1/P3 case above is fixed by register §2.
- **ρ (CT-5).** For a feature set F, each distinct request needed by F is counted once. A derived row contributes its source row's tokens only if that source row is not already counted in F.

#### Probe record (`probes` dataset)

| Column | Type | Nullable | Meaning |
|---|---|---|---|
| `model_id`, `slice_id`, `task_id`, `prefix_id`, `family`, `config_id`, `replicate_id` | per CT-1 §4 | No | The logical key (CT-1 §4.3). `family` is `P1` to `P6` |
| `run_id` | string | No | Run that created the row |
| `lineage`, `param_b` | enum, number | No | §3 |
| `prefix_kind` | enum `early`, `middle`, `completion` | No | Position of the prefix |
| `mechanism` | enum `schema`, `parser`, `decoding` | Yes | `null` for `H0` rows (C4-D-1) |
| `state` | enum `A`, `B` | No | Mechanism state, determined by `config_id` |
| `metric_name` | string | No | Names the item metric (for example an exact-match metric). `exact`, `repair`, `schema`, `suppress`, `logprob` or `fix`, fixed by the probe item definitions below |
| `value` | number | No | Item value, higher is better. May be a computed score. Never null; a failed item still has a value (below) |
| `parsed_ok` | boolean | Yes | Whether the reply parsed under the row's state parser. `null` for P5 |
| `matches_gold` | boolean | Yes | Whether the parsed call equals the gold call. `null` where not applicable |
| `finish_reason` | enum `stop`, `length`, `error` | Yes | From the call (CT-3 §3.3). `null` for derived rows and P5 |
| `tokens_in`, `tokens_out` | integer | No | Prompt and completion tokens of the call (C4-D-2). Zero for derived rows. For P5, prompt tokens and scored tokens |
| `from_cache` | boolean | No | The reply came from the response cache |
| `raw_reply` | string | Yes | The reply text, unchanged. `null` for derived rows (the source row holds it) and for P5 |
| `source_family` | enum `P1` to `P6` | Yes | See "Derived rows". `null` for a row with its own request |
| `source_config_id` | enum `config_id` | Yes | See "Derived rows". `null` for a row with its own request |
| Provenance (15) | per CT-1 §6.1 | No | |

**Example** (values illustrative)

```json
{
  "model_id": "model_a", "slice_id": "w1_files", "task_id": "w1_files-probe-014",
  "prefix_id": "w1_files-probe-014-p00", "family": "P2",
  "config_id": "parser_B", "replicate_id": 0,
  "prefix_kind": "middle", "mechanism": "parser", "state": "B",
  "metric_name": "repair", "value": 1.0, "parsed_ok": true, "matches_gold": null,
  "finish_reason": null, "tokens_in": 0, "tokens_out": 0, "from_cache": false,
  "raw_reply": null, "source_family": "P2", "source_config_id": "H0"
}
```

#### What is recorded and what is aggregated

| Step | Responsibility |
|---|---|
| Computing `value`, `parsed_ok`, `matches_gold` for each item | Java (`ProbeEngine`), at write time |
| Item scoring equations | "Probe item definitions" below (CT4-OP-2) |
| Aggregation into Q and unit features, feature names, ρ, m-ablation | Python (`hp_analysis`, CT-5) |

Java stores no aggregated probe feature. The records are sufficient for Python to compute every feature.

#### Probe item definitions (CT4-OP-2, decided 2027-01-02)

These definitions are built from the family table above. They are **provisional until compared with Master Specification §11**, whose text is not available. Any difference found is corrected before data collection starts.

"Correct action" below means: the parsed action has the same type and tool name as the gold action, and its arguments are equal as JSON values. Every item uses the parser state of its row. A reply that does not parse, or has `finish_reason = length`, gets 0.

| Family | `metric_name` | `value` | Range |
|---|---|---|---|
| P1 | `exact` | 1 if the action is the correct action, otherwise 0 | 0 or 1 |
| P2 | `repair` | 1 if the reply parses under the row's parser, otherwise 0 | 0 or 1 |
| P3 | `schema` | 0 if the action is not a call to the gold tool. Otherwise 0.5 + 0.5 × (arguments with the gold value ÷ all argument names in the gold call or the reply). With no arguments on either side, 1 | 0 to 1 |
| P4 | `suppress` | 1 if the action has the right type: a tool call at an `early` or `middle` prefix, a final answer at a `completion` prefix. Otherwise 0. This is the suppression of a needed call, counted so that higher is better | 0 or 1 |
| P5 | `logprob` | Mean of the log-probabilities of the tokens of the canonical gold call | At most 0 |
| P6 | `fix` | 1 if the action after the broken call and the error turn is the correct action, otherwise 0 | 0 or 1 |

- **Aggregation.** Q is the plain mean of `value` over the prefixes used. The unit feature is Q in state B minus Q in state A (CT-5 §5.1).
- **`matches_gold`** is set for P1, P3 and P6: `true` when the action is the correct action. It is `null` for P2, P4 and P5.
- **P6 broken call.** The gold call's canonical text without its last character. Brace balancing is off in both parsers (CT-2 §6.4), so it parses in neither. It is sent as the assistant turn, followed by the same parse-error user turn as in a rollout.
- **Shared requests.** P1, P2, P3 and P4 send the same request for the same prefix and configuration: the prefix, with no added text. Each family keeps its own rows, and the response cache serves the repeats (`from_cache = true`, with the original token counts). Only the re-parse and P1/P3 rows above are derived rows. For ρ, rows of P1 to P4 with the same `prefix_id` and `config_id` are **one** request. P5 and P6 requests are always their own.
- **Choosing prefixes.** In `task_index` order, the first 25 probe tasks with at least 3 gold calls give the `middle` prefixes. Of the other tasks, the first 20 give `early` and the last 15 give `completion`. A `middle` prefix of a task with n gold calls is taken after 1 + (`task_index` mod (n − 1)) calls. A `completion` prefix is taken after the last gold call of the last user turn.
- **Using only m prefixes.** Within each kind, prefixes are ordered by the SHA-256 (hex) of `20261102:<prefix_id>`, and the first ones are used:

| m | `early` | `middle` | `completion` |
|---|---|---|---|
| 10 | 3 | 4 | 3 |
| 20 | 7 | 8 | 5 |
| 30 | 10 | 13 | 7 |
| 45 | 15 | 19 | 11 |
| 60 | 20 | 25 | 15 |

  The m = 20 row is the Tab 6 subset (CT-5 §5.2).

#### Probe execution rules

- Probe batches are submitted as `generate_batch` jobs, with P5 through `/v1/score` (CT-3 §3.3, §3.4). Java checks the response cache first, submits only misses, and writes results after the job (CT-3 §6.6).
- `replicate_id` is `0` for probe rows. A probe is never repeated under another replicate (CT-1 §4.3).
- A probe call that fails for infrastructure reasons after CT-3's retries produces **no row** (§4.3, "Missing and failed data").
- A reply that cannot be parsed is **not** missing. It is a row with `parsed_ok = false` and a `value` set by the item definition.
- If P5 is cut (CT-3 §3.3), no P5 rows exist, and expected counts are those without P5 (§4.5).

### 4.2 Episode and Turn Content

#### Relationships

| From | To | How |
|---|---|---|
| Episode | Task | `task_id`, `slice_id`, `split`. Task content is regenerated from the world specification and `task_seed`. It is not stored |
| Episode | Configuration | `config_id` |
| Episode | Replicate | `replicate_id` (CT-1 §4.3) |
| Episode | Turns | `episode_id` |
| Episode | Run, experiment | `run_id`, `exp_id` |
| Unit (CT-5) | Episodes | The episodes of one `model_id` and `slice_id` for the configurations of one mechanism, paired with `H0` by task |
| Probe | Task | The probe-split task of its prefix. No probe task is used in any episode |

#### Episode record (`episodes` dataset)

The content is the episode outcome of CT-2 §8.7.

| Column | Type | Nullable | Meaning |
|---|---|---|---|
| `episode_id` | string | No | CT-1 §4.1 |
| `model_id`, `slice_id`, `split`, `task_id`, `config_id`, `replicate_id` | per CT-1 §4 | No | The logical key |
| `run_id`, `exp_id` | string | No | The run and experiment that **created** the row. A reused row keeps its original values (C4-D-4) |
| `lineage`, `param_b` | enum, number | No | §3 |
| `task_seed` | integer | No | CT-1 §4.5 |
| `tier`, `template_id` | integer, string | No | CT-2 §4.4 |
| `success` | boolean | No | CT-2 §7.1 |
| `failure_reason` | enum | Yes | `null` on success (CT-1 §5, CT-2 §9) |
| `terminated_properly` | boolean | No | CT-2 §8.4 |
| `targets_matched`, `targets_total` | integer | No | Oracle counts (CT-2 §7.3) |
| `side_effect_count` | integer | No | Protected records modified |
| `steps` | integer | No | Model calls in the episode |
| `format_errors`, `tool_errors` | integer | No | CT-2 §8.2 |
| `cache_hits` | integer | No | Model calls served from the response cache |
| `steps_on_gold_prefix` | integer | Yes | Defined in §6.3 item 4 |
| `finish_stop`, `finish_length` | integer | No | Replies by `finish_reason` |
| `prompt_tokens`, `completion_tokens` | integer | No | Sum over all calls, at original cost, including cached calls (C4-D-2) |
| `wall_ms` | integer | No | Wall time of the episode |
| Provenance (15) | per CT-1 §6.1 | No | |

`episodes` carries no message text, parsed arguments or state diff (C4-D-3). `targets_total` is added by CT-2 §7.3 and is not in the Master Specification's column list.

#### Turn record (`episode_turns` dataset)

One row per message of the episode transcript, in order. Used by Tab 3 and by human QA. **Python does not read this dataset.** (Java to Panel.)

| Column | Type | Nullable | Meaning |
|---|---|---|---|
| `episode_id`, `turn_index` | string, integer | No | The key. `turn_index` is 0-based and increases by 1 across the whole transcript |
| `role` | enum `system`, `user`, `assistant` | No | The logical role, before role folding. Tool results and parse-error notices are `user` messages (CT-2 §6.6) |
| `content` | string | No | The message text. For `assistant` rows, the **raw** reply, unrepaired (CT-2 §8.3) |
| `finish_reason` | enum | Yes | `assistant` rows only |
| `tokens_in`, `tokens_out` | integer | Yes | `assistant` rows only: the prompt and completion tokens of the call that produced the reply (original cost) |
| `from_cache` | boolean | Yes | `assistant` rows only |
| `parsed_kind` | enum `call`, `final`, `parse_failure` | Yes | `assistant` rows only: the parser's result (C4-D-3) |
| `parsed_json` | string (JSON) | Yes | `assistant` rows only: the parsed action as the parser produced it, with State B repairs and coercions applied. `null` when `parsed_kind = parse_failure` |
| `final_state_diff` | string (JSON) | Yes | **Last turn row of the episode only**: the differences between the initial and final world state, and the oracle's per-target and per-protected-record results. `null` on all other rows |

- Tab 3 shows raw versus repaired JSON by comparing `content` with `parsed_json`.
- The format of `parsed_json` and `final_state_diff` is implementer-defined (Nikhil), documented in `contracts/`, and is stable across the run.
- The transcript contains no oracle verdict for the QA view; the QA UI hides `final_state_diff` and `success` from raters (§4.4).

#### Reuse (C4-D-4)

- EXP-3 `H0` replicate 0 rows are written once under `exp_id = EXP-3`.
- EXP-6 writes replicates 1 to 3 only. Its file declares the reuse (CT-1 §10.3).
- `hp validate` checks the eligibility fields of CT-1 §4.3 between the reused rows and the new replicates (`CMP_REUSE_INELIGIBLE`).
- Python selects replicates 0 to 3 of `H0` by key. It never relies on `exp_id` to find a row.
- If a field differs, the EXP-3 row is a different observation and is not counted in EXP-6 (CT-1 §4.3).

### 4.3 Storage, Export and Cache

#### Stores

| Store | Content | Owner |
|---|---|---|
| `data/hp_control.db` (SQLite) | Run state, run events, response cache, QA assignments and ratings in progress | Sachin |
| `data/hp.duckdb` (DuckDB) | Analytical staging tables for `episodes`, `episode_turns`, `probes` and `qa_ratings` | Sachin |
| `data/parquet/` | Zstd Parquet exports plus `manifest.json` | Sachin |

Table names, physical types, row-group size and other layout details are implementer-defined (C4-D-5). The column sets and meanings in §4.1, §4.2 and §4.4 are fixed.

#### Write and export behaviour

- **Immediate write (frozen).** A completed episode (with all its turns) or a completed probe item is written to DuckDB as soon as it is complete, one unit at a time, so that a crash never loses completed work and never produces duplicates.
- **Atomic unit.** An episode and its turns are written together or not at all. A partial episode is never stored (derived, §6.4).
- **Resume.** On resume, work whose key is already present is skipped, work whose key is absent is executed again (CT-5 run states).
- **Export (frozen).** At each run checkpoint, pause and completion, `ParquetStorageService` exports `episodes.parquet`, `episode_turns.parquet` and `probes.parquet` to `data/parquet/` as Zstd Parquet, with a `manifest.json` containing the SHA-256 of every file. `qa_ratings.parquet` is exported with them once ratings exist.
- **Whole-file rewrite.** Each export writes complete files to a temporary directory and renames atomically. Rows are sorted by logical key. A cancelled or failed export leaves the previous export intact (derived, §6.4).
- **Source of truth.** After an export, the Parquet files are the record. DuckDB is rebuildable from them. Rows written since the last export exist only in DuckDB until the next export (derived, §6.4).
- **No partitioning.** One file per dataset (derived, §6.4).

#### Java-to-Python handoff (frozen)

| Dataset | Written by | Read by |
|---|---|---|
| `episodes.parquet` | Java | Python analysis, Panel |
| `probes.parquet` | Java | Python analysis, Panel (Tab 4) |
| `episode_turns.parquet` | Java | Panel (Tab 3), QA UI |
| `qa_ratings.parquet` | Java | Python (agreement and κ, CT-5) |
| `units.parquet` and later outputs | Python (CT-5) | Panel |

Python opens only files whose SHA-256 matches the manifest, and re-verifies the invariants it depends on at analysis start (CT-1 §13): unique keys, one `comparability_key` per `model_id`, one `param_b` per `model_id`, no mock rows.

#### Response cache

The cache is in SQLite and is used only by Java. Python caches nothing (CT-3 §1).

| Item | Rule |
|---|---|
| **Identity (frozen)** | SHA-256 of the canonical JSON (CT-1 §7.3) of `model_id`, model SHA-256, the post-fold `messages`, the constraint hash, the sampling parameters, `replicate_id` and `server_fingerprint` |
| Constraint hash | SHA-256 of the canonical JSON of the constraint object (derived, §6.5) |
| **Eligibility** | Every `/v1/generate` call of rollouts, and every probe generation call, may be cached. A reply with `finish_reason = error` is **never** cached. A reply that was retried successfully is cached once |
| Entry content | The reply as returned by CT-3 §3.3: `text`, `finish_reason`, `prompt_tokens`, `completion_tokens`, `timings`, `server_fingerprint`. Entries are never modified |
| **Replicate isolation (frozen)** | `replicate_id` is part of the identity, so replicates never share an entry. The calibration repeats and the stability study therefore measure fresh inference |
| **Invalidation** | There is no explicit invalidation. Any change to the model, messages, constraint, sampling, replicate or server fingerprint produces a different identity, so the old entry is never found (derived, §6.5) |
| Cache hit effect | The row records `from_cache = true`, the original token counts and the original timings. `cache_hits` counts them in the episode (C4-D-2). The result of a cache hit is identical to the original reply |
| `--no-cache` | Skips the lookup. Whether it writes a new entry is implementer-defined |
| `/v1/score` | Not cached (CT4-OP-3). Every P5 row has `from_cache = false`. No P5 request is repeated, and resume skips the rows already stored |

**Why `server_fingerprint` is in the identity.** A restart with an identical setup gives the same fingerprint (CT-3 C3-D-1), so resumed runs keep their cache hits. Any real change of model, build or launch settings gives a different one.

#### Missing and failed data

| Situation | Result |
|---|---|
| Infrastructure failure of a model call after retries (`FAILED_INFRA`) | No row. The run is paused or failed (CT-5). The key stays absent, so resume re-runs the work |
| Run paused or cancelled mid-episode | Rows of completed episodes remain. The in-flight episode is discarded. No partial row (§6.4) |
| Episode ends abnormally (`format_budget`, `step_limit`, `context_overflow`) | A complete row with `success = false` and its `failure_reason`. Not missing |
| Defect in world, oracle or mechanism code | The episode is not recorded as a model failure. The run moves to `PAUSED` with an `INTERNAL_DEFECT` event (CT-5 §5.3) |
| Probe reply unparseable or wrong | A row with `parsed_ok = false`, or `matches_gold = false`, and a `value` |
| Probe call failed for infrastructure reasons | No row. The batch continues for the other items. Resume re-runs only absent keys |
| A `generate_batch` job fails or is cancelled | Rows of items completed before it remain. No row for the others |
| Duplicate logical key with identical content | Written once |
| Duplicate logical key with different content | Rejected (`REC_PK_DUPLICATE`) |
| Null in a mandatory column | Rejected (`REC_PROVENANCE_MISSING` for provenance, `REC_COLUMN_NULL` otherwise) |

### 4.4 Human QA Ratings (P2)

Blind QA follows the Master Specification: two raters, neither the author of the audited world, review a stratified sample of 240 main episodes (6 models × 4 worlds × 10 episodes, half passing and half failing) in Tab 3 **without seeing the oracle verdict**. Acceptance needs at least 95% agreement, and Cohen's κ is reported. If agreement is lower, the oracle is fixed and affected runs are regenerated.

#### What the system guarantees

- A rater never sees `success`, `failure_reason`, `targets_matched`, `side_effect_count` or `final_state_diff` while rating. The QA view shows the transcript and the information the rater needs to judge the task (the task's user message and the observed final state, without the oracle's verdict).
- A rater who authored the world of the episode cannot be assigned to it (`REC_QA_RATER_CONFLICT`). World authors are those in CT-2 §2.
- The sample is reproducible from the data: it is derived deterministically from the episode set and a recorded selection seed (implementer-defined, Namrata).
- Ratings are written to SQLite as they are given and exported as `qa_ratings.parquet`.

#### Rating record (`qa_ratings` dataset)

| Column | Type | Nullable | Meaning |
|---|---|---|---|
| `episode_id` | string | No | The audited episode |
| `rater_id` | string | No | Identifies the rater. Identifiers are fixed per rater and recorded in the QA configuration |
| `verdict` | enum `success`, `failure` | No | The rater's judgement of whether the task was completed correctly |
| `rated_at` | timestamp | No | UTC, milliseconds |

- Logical key: (`episode_id`, `rater_id`). A rater rates an episode once. A change creates no second row.
- QA is a Panel workflow, not a run (CT-5 §5.3), so ratings carry no `run_id`. The audited episode carries its own `run_id`.
- Raters and the worlds they authored are listed in a QA configuration file. A rater selects their `rater_id` at the start of a session; only episodes of worlds they did not author are offered (`REC_QA_RATER_CONFLICT`).
- Agreement, κ and the comparison with the oracle verdict are computed in Python (CT-5). The definition of agreement is in CT-5 §5.1. The raters are Zeeshan and Sachin for all four core worlds. A rater who writes any part of a core world cannot rate it and must be replaced (decided 2027-01-02).

### 4.5 Manifest, Validation, Merge and Freeze

#### `manifest.json` (per export, in `data/parquet/`)

Information required. The field names are those of `contracts/fixtures/ct4/synthetic/manifest.json`, and `MANIFEST.json` of a freeze uses the same names (decided 2027-01-02):

| Information | Purpose |
|---|---|
| Each exported file and its SHA-256 | Integrity |
| Row count per file | Completeness |
| `contract_version` | CT-1 §16 |
| `run_id` values present | Traceability |
| `comparability_key` per `model_id`, `prompts_sha256` values, `execution_mode` values | Merge checks |
| Creation time and `git_commit` | Reproducibility |

#### `hp validate`

`hp validate` checks one dataset (an export, a merge result or a frozen archive). It reports **all** failures in one pass and never repairs data (CT-1 §13).

| Check | Code |
|---|---|
| File SHA-256 equals the manifest | `MRG_CHECKSUM_MISMATCH` |
| Duplicate logical keys | `REC_PK_DUPLICATE` |
| Every `episode_turns` row refers to an episode, and every episode has its turns with consecutive `turn_index` values | `REC_REFERENCE_MISSING` |
| Mandatory columns present and not null, including provenance | `REC_PROVENANCE_MISSING`, `REC_COLUMN_NULL` |
| `config_id`, `state` and `mechanism` agree (C4-D-1) | `REC_CONFIG_ID_INVALID` |
| No mock rows, no non-collectable profile rows | `REC_MOCK_IN_COLLECTION`, `REC_PROFILE_NOT_COLLECTABLE` |
| No probe row with an S4 `slice_id` | `REC_S4_PROBE` |
| One `comparability_key` and one `param_b` per `model_id` | `CMP_KEY_MISMATCH`, `REC_PARAM_B_CONFLICT` |
| One `prompts_sha256` per dataset, unless an accounting is recorded | `CMP_PROMPT_MISMATCH` |
| Reuse eligibility between EXP-3 replicate 0 and the EXP-6 replicates (C4-D-4) | `CMP_REUSE_INELIGIBLE` |
| Derived probe rows have a matching source row (`source_family`, `source_config_id`), zero tokens and `from_cache = false` | `REC_REFERENCE_MISSING` |
| `failure_reason` is `null` if and only if `success = true`; `terminated_properly` is `false` for the three abnormal reasons | `REC_COLUMN_NULL` |
| Completeness against the experiment definitions (below), required before `hp freeze` | `REC_COUNT_MISMATCH` |

**Completeness.** The expected row count per experiment is derived from the experiment file (CT-1 §10): models × worlds × tasks × configurations × replicates for episodes, and 540 or 450 items per model and world for probes (`EXP-5`), minus reused rows. Rows missing because of recorded infrastructure failures are reported, not accepted: a frozen dataset must be complete.

#### `hp merge`

`hp merge` combines the shards of several machines into a new dataset directory.

1. Verify each shard's file checksums against its manifest (`MRG_CHECKSUM_MISMATCH`).
2. Verify that every row of one `model_id` has the same `comparability_key` across shards (`CMP_KEY_MISMATCH`).
3. For rows with the same logical key, keep one if the content is identical. If the content differs, **abort** (`MRG_ROW_CONFLICT`).
4. Verify `prompts_sha256` equality, or a recorded accounting (`CMP_PROMPT_MISMATCH`).
5. Write the merged files and a new manifest to a new directory by temporary directory and atomic rename. Source shards are never modified.
6. **Cross-machine inference consistency.** When shards of one `model_id` come from different `machine_id` values, the merge requires a recorded consistency validation (CT-1 §7.1). Without a passing record (below) the merge is refused.

Merge is deterministic: the same inputs produce the same merged rows.

#### Cross-machine consistency (CT4-OP-5, CT-1 OD-3, decided 2027-01-02)

**Rule.** All rows of one model are collected on one machine, so no validation is needed. This procedure applies only when that is not possible.

1. On both machines, with the same `comparability_key`, run the 80 EXP-2 tasks (20 `calib` tasks × 4 core worlds) under `H0`, replicate 0, with `--no-cache`. Store these rows apart from `data/parquet/`. They are never merged.
2. Pair the episodes by `task_id` and compute the share of tasks with the same `success`, the difference between the two success rates, and the share of identical first replies.
3. The pair **passes** when at least 90% of tasks have the same `success` and the success rates differ by at most 0.05, the floor of τ. The share of identical replies is reported only.
4. Write `data/consistency/<model_id>__<machine_id>__<machine_id>.json`, with the two machine IDs in alphabetical order, holding `model_id`, `machine_ids`, `comparability_key`, `n_tasks`, `same_success_rate`, `success_rate_difference`, `identical_reply_rate`, `passed`, `created_at` and `git_commit`.

`hp merge` accepts the pair only when the record exists, `passed` is `true` and its `comparability_key` equals that of the shards. Eighty tasks can only detect large differences, so a passed record is a check against obvious problems, not proof that the machines are equal.

#### `hp freeze`

At Week 23, `hp freeze` is performed on a merged dataset that passes `hp validate`, including completeness.

- It writes `data/freeze/MANIFEST.json`, tags the repository `data-freeze-v1`, and sets the archives read-only.
- `MANIFEST.json` records at least: every archive file and its SHA-256, row counts, the `comparability_key` per `model_id`, `prompts_sha256`, `contract_version`, the `git_commit`, the `run_id` values included, and the freeze time.
- After a freeze, no row is added, changed or removed. A correction requires a new, separately identified dataset and a change request (CT-1 §16).
- Only analyses with `dataset_frozen: true` may feed reported results (CT-1 §4.2).

---

## 5. Validation Codes and Acceptance Tests

**New codes** (exit code 4, validation, with the reporting rules of CT-1 §13): `REC_REFERENCE_MISSING`, `REC_COLUMN_NULL`, `REC_COUNT_MISMATCH`, `REC_QA_RATER_CONFLICT`, `MRG_CHECKSUM_MISMATCH`, `MRG_ROW_CONFLICT`. **Reused CT-1 codes:** `REC_PK_DUPLICATE`, `CMP_REUSE_INELIGIBLE`, `REC_S4_PROBE`, `REC_PROVENANCE_MISSING`, `REC_MOCK_IN_COLLECTION`, `REC_PROFILE_NOT_COLLECTABLE`, `REC_PARAM_B_CONFLICT`, `REC_CONFIG_ID_INVALID`, `CMP_KEY_MISMATCH`, `CMP_PROMPT_MISMATCH`.

| Test | Verifies | Blocked by |
|---|---|---|
| `CT4-T01 SchemaFixtureTest` | Each dataset's fixture has exactly the columns of this contract. Valid fixtures load. Each invalid fixture fails with its code | None |
| `CT4-T02 KeyUniquenessTest` | Identical duplicates collapse. Different duplicates are rejected | None |
| `CT4-T03 StateConfigTest` | `config_id`, `state` and `mechanism` agree. `H0` rows have `mechanism = null` and are stored once | None |
| `CT4-T04 DerivedRowTest` | Re-parse rows (P1 and P2 `parser_B`) and reuse rows (P1 `schema_B` from P3) have zero tokens, a resolvable source row and `from_cache = false`. P1 uses at most 90 requests per model and world. ρ counts each distinct request once per feature set | None |
| `CT4-T05 CacheKeyTest` | Same inputs give the same identity in Java. Changing any one input gives a different one. Replicate 0 and 1 never share an entry. A `finish_reason = error` reply is not cached | None |
| `CT4-T06 CacheHitRecordTest` | A cache hit records original tokens and timings, `from_cache = true`, and counts in `cache_hits` | `ScriptedInferenceStub` |
| `CT4-T07 AtomicWriteTest` | A crash between turns of one episode leaves no partial episode. Resume produces no duplicates | None |
| `CT4-T08 ExportTest` | Export writes sorted, complete files with a valid manifest. A cancelled export leaves the previous one. Two exports of the same state give identical content and checksums | None |
| `CT4-T09 HandoffTest` | Python analysis runs with only Parquet available. Python reads no database and no `episode_turns` | None |
| `CT4-T10 TurnTranscriptTest` | Turns are consecutive. Raw replies are unrepaired. `parsed_json` and `final_state_diff` are present as specified. `final_state_diff` appears only on the last row | None |
| `CT4-T11 ReuseTest` | EXP-3 replicate 0 is not duplicated. Any difference in an eligibility field gives `CMP_REUSE_INELIGIBLE` | None |
| `CT4-T12 MergeTest` | Matching shards merge. A conflicting row aborts. A key mismatch aborts. Sources stay unchanged. Merging one model across machines is refused without a passing consistency record with the same `comparability_key` | None |
| `CT4-T13 CompletenessTest` | Expected counts follow the experiment definitions, with and without P5. A missing row gives `REC_COUNT_MISMATCH` | None |
| `CT4-T14 FreezeTest` | Freeze writes the manifest, tags and sets files read-only. A later write fails | None |
| `CT4-T15 QaBlindingTest` | The QA view exposes no oracle verdict. An author of the world cannot be assigned (`REC_QA_RATER_CONFLICT`) | QA UI |
| `CT4-T16 PrefixTest` | 60 prefixes per core world with the stated kinds. At least 25 probe tasks have 3 or more gold steps. No probe prefix exists for an S4 world | World specifications |

CT-4 is accepted when every unblocked test passes on Ubuntu and Windows CI and every blocked test has been unblocked and passes.

---

## 6. Derived Rules (confirmed 2027-01-02)

Zeeshan confirmed all of them as written, for every owner named.

| ID | Rule | Basis | Confirms |
|---|---|---|---|
| 6.1 | Each probe task yields exactly one prefix, so `prefix_id` always ends in `p00`. | 60 probe tasks and 60 prefixes per core world. At least 25 probe tasks with 3 or more gold steps, which matches the 25 `middle` prefixes (Master Specification §9, §11; CT-2 §4.4) | Namrata |
| 6.2 | Probe row `value` is a number, never null. A failed item has a value defined by its item definition. | Items are defined with higher always better, and aggregation needs no gaps | Namrata |
| 6.3 | Four derived points of record content. (1) Rows exist only for completed work. (2) `tokens_in` and `tokens_out` of an `assistant` turn row are those of the call that produced it. (3) `parsed_json` holds the action after State B repairs. (4) `steps_on_gold_prefix` is the number of leading model calls of the episode whose parsed action is equal to the next gold step, counted in order, stopping at the first difference, and `null` when the task has no gold trajectory. | The column exists in the Master Specification without a definition. This reading fits "1-Step Replay" and CT2-OP-4 | Nikhil, Zeeshan |
| 6.4 | Storage behaviour: an episode and its turns are written atomically; exports are whole-file rewrites by temporary directory and atomic rename, sorted by key; after an export the Parquet files are the record and DuckDB is rebuildable from them; there is no partitioning. | "Written immediately ... crash recovery without duplicate rows", "atomic rename", "rebuildable" (Master Specification §12, `ARCHITECTURE.md`) | Sachin |
| 6.5 | The constraint hash is the SHA-256 of the canonical JSON of the constraint object. A `finish_reason = error` reply is never cached. Cache entries are never invalidated explicitly. | The identity already contains the constraint hash and the fingerprint. An error reply is not a result (CT-3 C3-D-3) | Sachin |
| 6.6 | `lineage` and `param_b` are columns of both `episodes` and `probes`. | CT-1 D-4 requires export by Java. The Master Specification lists `lineage` for episodes only | Sachin, Zeeshan |
| 6.7 | The per-model constraint kind and `supports_system_role` (CT3-OP-6) are recorded in the run manifest at model verification and copied into the run's configuration record in SQLite. The constraint kind is not a column of episodes or probes, because `config_id = decoding_B` and the model fix it. | Avoids a new column. Both are properties of a model, not of a row | Sachin, Nikhil |

---

## 7. Open Items (decided 2027-01-02)

Decided by Zeeshan, for every owner, without a teammate's review. Reasons are in [DECISIONS.md](../DECISIONS.md).

| ID | Open item | Blocks | Owner (with) | Decision (2027-01-02, Zeeshan) |
|---|---|---|---|---|
| CT4-OP-2 | Item scoring equations, `metric_name` values and the P5 value definition (register blocker B7) | Probe `value` | Namrata (Zeeshan) | **Decided, provisional.** "Probe item definitions" in §4.1, until compared with Master Specification §11 |
| CT4-OP-3 | Whether `/v1/score` results are cached | P5 cache behaviour | Sachin (Namrata) | **Decided.** Not cached (§4.3) |
| CT4-OP-4 | Definition of QA agreement (rater against rater, or against the oracle) and the rater roster | CT-5 agreement computation | Zeeshan (Namrata) | **Decided.** Each rater against the oracle, CT-5 derived 7.3. Raters: §4.4 |
| CT4-OP-5 | Method and record of cross-machine inference-consistency validation (CT-1 OD-3) | Merging one model's shards from different machines | Zeeshan (Sachin) | **Decided.** One machine per model, otherwise the consistency record in §4.5 |


---

## 8. Change Control

Changes follow CT-1 §16. In addition:

- Changing a frozen decision (C4-D-1 to C4-D-5) requires a written change request, review by a second team member and approval by Zeeshan.
- Adding, removing or changing a column, a key or the meaning of a column after data collection starts is a **breaking** change. Data written before and after must not be merged.
- Changing the cache identity after data collection starts is breaking: old entries would no longer match.
- Closing an open item (§7) or confirming a derived rule (§6) is a compatible change.

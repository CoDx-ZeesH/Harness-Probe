# Implementation Plan: Namrata Yadav

**Project:** Harness-Probe (28_CS_4G_17) · **Baseline:** 1.0 · **Plan date:** 20 December 2026
**Role:** Control Panel, probe execution, cost tracking, QA · **Derived from:** `IMPLEMENTATION_MASTER_PLAN.md` (tasks R0-M*, R1-M1, R2-M*, R3-M1, R4-M*, shared tasks)

---

## 0. How to Use This Plan

- **Interfaces** come only from CT-1 to CT-5 (`CT-n §x`). Run states and events are CT-5 §5.3; probe records are CT-4 §4.1; QA records CT-4 §4.4; analysis tables CT-5 §5.1. Do not add endpoints, event fields, columns or metrics; raise a change request.
- **Sequencing and ownership** come from the master plan; task IDs are the master plan's.
- **Confirmed** = stated by the register, a contract, the specification or `ARCHITECTURE.md`. **Rec.** = recommendation of this plan, yours to change; record the change here.
- **No result is assumed.** Values shown in the Panel come from data; targets (ρ ≤ 0.20, QA ≥ 95%) are displayed as targets.

**Decisions that shape this plan**

| # | Decision | Date |
|---|---|---|
| M-1 | You write all web controllers, views, `RunEventBus` and the Tab 5 job-stream proxy. You call Sachin's `RunService` API and his read-only query API on `ParquetStorageService`. You write no SQL against the stores | 19 Dec (P-2) |
| M-2 | `ProbeEngine` and the Panel reach Python only through Sachin's `InferenceClient` | 19 Dec (P-3) |
| M-3 | You write `PromptParityTest` and the `GoldenMalformed100Test` cases from Nikhil's 10 categories | 19 Dec (N-3) |
| M-4 | `CostRatioTracker` keeps live running token totals (probe tokens per family, rollout tokens; once per distinct request) for display only. The authoritative ρ is Python's | 20 Dec |
| M-5 | `qa_ratings` has no `run_id`; QA is a Panel workflow, not a run (CT-4 §4.4 amended) | 20 Dec |
| M-6 | Tab 1 profile choice applies only to starting services; its switch toggles drive the prompt/schema preview only. Runs are defined only by experiment files and Tab 2 / CLI start options | 20 Dec |
| M-7 | Raters and their authored worlds are listed in a QA configuration file; a rater picks their `rater_id` at session start; only eligible episodes are offered; no passwords | 20 Dec |

---

## 1. Scope

### 1.1 Yours

| Area | Components | Master plan tasks |
|---|---|---|
| Panel | Shell, security, Tabs 1–6, `RunEventBus`, job-stream proxy | R0-M1, R2-M3, R3-M1, R4-M2 |
| QA | QA configuration, sample selection, blind rating UI | R4-M2, R5 |
| Probe execution | `PrefixExtractor`, `ProbeEngine`, `CostRatioTracker` | R2-M1, R2-M2 |
| Authored content | P1–P6 item definitions (with Zeeshan); `PromptParityTest`; golden malformed cases | R0-M2, R1-M1, M-3 |
| Worlds | `InventoryEnv`, `LedgerEnv` and YAMLs | R1-A3, R4-M1 |
| Operations | EXP-1 probes; probe data for the W13 m lock; EXP-5 battery; QA W20–22; final dashboards; Tab 6 demo | R3-A1, R4-A2, R5, R6, R7 |
| Reviews | `hp-mech`, worlds 1–2 (Nikhil); Sachin's run-control and storage API; analysis outputs (Zeeshan) | — |

### 1.2 Not yours

| Item | Owner | Your touchpoint |
|---|---|---|
| Run states, commands, persistence, exports, cache, CLI, experiment files | Sachin | Call `RunService`; read via query API; Tab 2 lists his experiment files |
| `hp-mech`, `EpisodeRunner`, world framework, canonical action text | Nikhil | `ProbeEngine` calls them |
| Python service, analysis, ρ, agreement and κ, predictors | Zeeshan | You display his outputs; Tab 6 calls his endpoints through `InferenceClient` |
| Statistics of any kind | Zeeshan | Never computed in Java or in the browser |

---

## 2. Module and File Map

Confirmed: modules, packages, class names `RunEventBus`, `ProbeEngine`, `PrefixExtractor`, `CostRatioTracker`, `InventoryEnv`, `LedgerEnv`; stack Spring Boot 4.2.0, Thymeleaf, htmx 2.x, SSE, no Node/npm. File names are **Rec.**

```
hp-app/src/main/java/edu/hp/web/
  security config (CSRF, Host-header check, bind 127.0.0.1:9090)
  Tab1Controller … Tab6Controller          one controller per tab (Rec.)
  RunEventBus                              SSE for run events
  JobStreamProxy                           forwards Python job events (Rec. name)
  QaController                             QA session and rating (Rec. name)
hp-app/src/main/resources/
  templates/layout.html, tab1.html … tab6.html
  templates/fragments/                     htmx partials (tables, progress, transcript)
  static/htmx.min.js                       vendored, pinned version (no CDN, Rec.)
  static/app.css
hp-engine/src/main/java/edu/hp/probe/
  PrefixExtractor, ProbeEngine, CostRatioTracker
hp-worlds/…/edu/hp/worlds/
  InventoryEnv, LedgerEnv
configs/worlds/w3_inventory.yaml, w4_ledger.yaml
configs/qa.yaml                            rater list and authored worlds (Rec. name)
contracts/fixtures/ct2/                    golden malformed cases (Rec. location)
```

---

## 3. Complete User Flow

| Step | Tab | User action | Backend call | Contract |
|---|---|---|---|---|
| 1 | 1 | Start services, choose a runtime profile | `RunService`/supervisors via Sachin's API | CT-3 §3.2 |
| 2 | 1 | Verify a model; see lock match, health, GPU memory, readiness | `model_verify` job; `GET /v1/runtime/status` via `InferenceClient` | CT-3 §3.2, §3.4 |
| 3 | 1 | Preview prompt and schema for a chosen configuration | `PromptAssembler.build()` | CT-2 §6.6 |
| 4 | 2 | Choose `EXP-<n>`, set `--no-cache`, start | `RunService.start` | CT-5 §5.3 |
| 5 | 2 | Watch progress, slots, tokens/s, cache hit rate, ETA; pause, resume, cancel | `RunEventBus` (SSE); `RunService` commands | CT-5 §5.3 |
| 6 | 3 | Filter episodes; read transcript, raw vs parsed JSON, final-state diff | Query API over `episodes`, `episode_turns` | CT-4 §4.2 |
| 7 | 4 | Inspect probe results, token totals, ρ-vs-m curves | Query API over `probes`; `cost_ablation.parquet` | CT-4 §4.1, CT-5 §5.1 |
| 8 | 5 | Start an analysis; watch log; read units, reliability, regret, dashboards | `analysis` job via `InferenceClient`; job-stream proxy; analysis tables | CT-3 §3.4, CT-5 §5.1 |
| 9 | 3 (QA) | Rater selects identity, rates assigned episodes blind | QA ratings stored by Sachin; exported as `qa_ratings.parquet` | CT-4 §4.4 |
| 10 | 5 | View `qa_summary.json` (agreement computed by Zeeshan) | Analysis output | CT-5 §5.1 |
| 11 | 6 | Load unseen GGUF → verify → 20-prefix probes → features → predictions | `model_verify`; `ProbeEngine`; `/v1/features/unit`; `/v1/predict` | CT-5 §5.2 |

---

## 4. Components

### Part A: Panel

#### A1. Panel Shell and Security (R0-M1) · Weeks 1–2

**Steps.** Spring Boot web layer in `hp-app`; bind `127.0.0.1:9090`; CSRF on all state-changing requests (htmx sends the token header); reject requests whose `Host` is not the loopback address and port (Confirmed, spec §14); layout with six tabs; vendored htmx (Rec.); started by Sachin's `hp panel --port 9090`.
**States.** Python service down → banner on every tab with the health status.
**Tests.** MockMvc: POST without CSRF token → 403; wrong `Host` → rejected; each tab renders.
**Acceptance.** IC-0: Tab 1 shows Python and `llama-server` health.

#### A2. Tab 1: Setup, Health and Configurator · Weeks 2–5

**Shows.** Java, Python and `llama-server` health; lock-file match; GPU telemetry (`/v1/runtime/status`: busy slots, tokens/s, GPU memory — nullable); model readiness (`model_verify` result incl. SHA match, metadata, `supports_system_role`, VRAM estimate).
**Actions.** Start/stop services; pick a runtime profile for service start (M-6); verify a model (job, streamed through the proxy); preview: pick world, tool set and the three switch states → render `PromptAssembler` output and the constraint (no model call).
**States.** Services stopped (start button only); `LOCK_MISMATCH` or `ATTACH_MISMATCH` shown with the `details` fields; `pending_benchmark` / non-collectable profiles marked; telemetry `null` shown as "not available".
**Tests.** MockMvc with a fake `InferenceClient`; preview equals `PromptAssembler` output byte for byte.

#### A3. `RunEventBus` and Job-Stream Proxy (R2-M3) · Weeks 3–5

**Run events (CT-5 §5.3, C5-D-3).**
1. Subscribe to Sachin's `RunService` event source.
2. SSE per run; envelope `event_id`, `run_id`, `type`, `timestamp`, `payload`; types `snapshot`, `state_changed`, `error`, `gate_result`, `progress`, `gauges`.
3. New connection: `snapshot`, then live. Reconnect with `Last-Event-ID`: `snapshot`, persisted events with greater IDs (`state_changed`, `error`, `gate_result`), then live. Never replay `progress`/`gauges`.
4. End the stream after a final `state_changed`.
5. Rate-limit `progress`/`gauges` (rate yours, Rec. ≤ 2 per second).

**Job-stream proxy.** Forward `GET /v1/jobs/{id}/events` through `InferenceClient` to the browser for Tabs 1, 5, 6; pass the browser's `Last-Event-ID` (CT-5 derived 7.10).
**Tests.** `CT5-T04` (ordering, replay, snapshot first, end of stream), `CT5-T05` (no run status where mechanism state belongs).

#### A4. Tab 2: Live Batch Runner · Weeks 4–6

**Shows.** Experiment registry (EXP-0..9 from Sachin's loader: name, kind, scope, gates, `depends_on`); runs with state; live progress (completed, failed, expected per configuration or family); slots; tokens/s; cache hit rate; ETA; running token totals from `CostRatioTracker` labelled "running totals".
**Actions.** Start (with `--no-cache`), pause, resume, cancel; buttons enabled only for transitions allowed in the current state; refused command shows `RUN_TRANSITION_INVALID`.
**States.** No runs (empty list); `QUEUED` waiting for dependencies (show which); `PAUSED` with reason (command, `INTERNAL_DEFECT`, restart); `FAILED_INFRA` final with "start a new run to continue" (C5-D-1); `COMPLETED` with gate results (pass/fail); ETA `null` → "unknown".
**Tests.** MockMvc with a fake `RunService`; button enablement per state; SSE rendering of each event type.

#### A5. Tab 3: Episodes and Review · Weeks 6–8 (shell), 9–16 (full)

**Shows.** Episode list filtered by model, world, config, `failure_reason`; episode outcome columns (CT-4 §4.2); transcript from `episode_turns`: role, raw `content`, `parsed_kind`, `parsed_json` side by side (raw vs repaired), `finish_reason`, tokens, `from_cache`; `final_state_diff` on the last row.
**States.** No exported data yet; episode without turns (validation error shown, `REC_REFERENCE_MISSING`); long transcripts paged; `parsed_json` null for parse failures.
**Tests.** Query API fake with CT-4 fixtures; raw text displayed unescaped-safe (HTML-escaped, never interpreted).

#### A6. QA Workflow (R4-M2, R5) · Weeks 12–16 build, 20–22 use

**Steps**
1. `configs/qa.yaml` (Rec. name): raters (`rater_id`) and the worlds each authored (from CT-2 §2 ownership) (M-7).
2. Sample: 240 main episodes, 6 models × 4 core worlds × 10, half `success = true`, half false, selected deterministically from the episode set with a recorded seed (CT-4 §4.4; selection rule yours).
3. Session: rater picks `rater_id`; offered only episodes of worlds they did not author (`REC_QA_RATER_CONFLICT`) and not yet rated by them.
4. Blind view: transcript, the task's user message(s), observed final state; **hidden**: `success`, `failure_reason`, `targets_matched`, `side_effect_count`, `final_state_diff` (CT-4 §4.4).
5. Verdict `success` / `failure`; stored once per (`episode_id`, `rater_id`) through Sachin's API with `rated_at`; no edits create a second row.
6. Progress per rater (rated / assigned). No agreement figures in the rating view; agreement and κ come from Zeeshan's `qa_summary.json`, shown in Tab 5 after rating closes.

**States.** No eligible episodes for this rater; all done; sample not yet drawn (needs EXP-3 data).
**Tests.** `CT4-T15` (no oracle field in the QA view; author cannot be assigned); one verdict per pair.

#### A7. Tab 4: Probes and Cost · Weeks 9–16

**Shows.** Probe rows by model, world, family, config, `prefix_kind`; `value`, `parsed_ok`, `matches_gold`, `raw_reply`; derived and reused rows marked with their source; token totals per family; ρ-vs-m curves for m ∈ {10, 20, 30, 45, 60} against the 0.20 target from `cost_ablation.parquet`.
**Rule.** The curves are drawn from Python's table (Rec.: embed Zeeshan's self-contained Plotly HTML; otherwise a server-rendered chart from the table). Java computes nothing.
**States.** No probes yet; P5 cut (column hidden, note shown); no analysis yet (curves area empty with "run an analysis").

#### A8. Tab 5: Statistical Analysis · Weeks 6–8 (shell), 9–16 (full)

**Shows.** Analysis list (`data/analysis/<analysis_id>/`, manifest: `dataset_frozen`, `partial`, `excluded_units`, `tau`); `units.parquet` (72 rows on complete data), label reliability, regret comparisons (`evaluations.parquet`), interactions, QA summary; embedded Plotly dashboards.
**Actions.** Start an `analysis` job (via `InferenceClient`); live log via the proxy; cancel.
**States.** Job running; job failed (error code and message); `dataset_frozen: false` shown prominently ("not for reporting", CT-1 §4.2); `partial: true` lists excluded units; no analyses yet.
**Rule (Rec.).** Plotly dashboards are self-contained HTML (plotly.js inline) written by Zeeshan, served read-only from the analysis directory in an iframe; no external network.

#### A9. Tab 6: Live Pre-Screener (R4-M2, R7) · Weeks 13–16 build, 33–40 polish

**Steps (CT-5 §5.2)**
1. Choose an unseen GGUF; Sachin starts `llama-server` with the demo profile (`laptop_6gb`); run `model_verify`.
2. `ProbeEngine` runs a seeded 20-prefix World 1 subset: 7 early, 8 middle, 5 completion.
3. Per mechanism: send item rows to `/v1/features/unit`, then features and `probe_tokens` to `/v1/predict` with the artifact chosen by CT-5 §5.2 (CT5-OP-6, decided 2027-01-02).
4. Show the recommended switch per mechanism, predicted value and ρ.
5. Demo rows are not collected data: stored apart (Rec.: `data/demo/` via Sachin's storage), never in `data/parquet/` or `data/freeze/` (CT-5 derived 7.9).

**States.** Verification failure (hash, template); no artifact available; prediction error (`NOT_FOUND`, `BAD_REQUEST` details); time over ~2 minutes shown.
**Tests.** `CT5-T14` (end to end; rows absent from collected data).
**Acceptance.** Final defense: passes twice from a clean clone with an unseen GGUF in about 2 minutes (spec §16.2).

### Part B: Probe Execution

#### B1. Probe Item Definitions (R0-M2, R1-M1) · Draft W2, final W4

**Deliver, per family P1–P6 (CT-4 §4.1):** the prompt situation built from the prefix; configurations compared (CT-1 §5); the item scoring equation, `metric_name` values, value range with higher always better; P5 value definition; P6 synthetic broken call (deterministic from task and prefix); which family owns a reused request (P1 `schema_B` from P3 fixed by register §2).
**With.** Zeeshan (aggregation into Q and features). **Decided 2027-01-02 by Zeeshan:** the definitions are in CT-4 §4.1 (CT4-OP-2, B7, CT5-OP-1). They are provisional until compared with Master Specification §11.
**Acceptance.** Reviewed by Zeeshan; frozen at IC-1.

#### B2. `PrefixExtractor` (R2-M1) · Weeks 4–5

**Steps**
1. Read probe-split tasks of each core world (Nikhil's `TaskGenerator`); never S4.
2. One prefix per probe task (`prefix_id` ends `p00`, CT-4 derived 6.1); 20 `early` (step 0), 25 `middle` (after ≥ 1 tool call), 15 `completion` (final answer expected).
3. Assignment: the rule in CT-4 §4.1, "Choosing prefixes" (decided 2027-01-02).
4. History for a prefix: user message(s) plus gold steps up to the position, each gold call as Nikhil's canonical action text with its tool observation (N-2).

**Tests.** `CT4-T16`. **Acceptance.** Deterministic; same prefixes on every machine.

#### B3. `ProbeEngine` (R2-M2) · Weeks 4–6

**Steps**
1. For each (model, prefix, family, configuration) allowed by CT-1 §5: build the request with `PromptAssembler.build()` (same `MechanismConfig`, prompts, `supports_system_role`, constraint kind as rollouts, CT-2 §6.7).
2. Identical requests made once across the battery (register §2): check `CacheService`; submit only misses as `generate_batch` jobs; P5 via `/v1/score` if P5 is kept.
3. Parse replies with `OutputParser` in the row's parser state; compute item `value`, `parsed_ok`, `matches_gold` (Nikhil's equality rule) per B1.
4. Derived rows: P1 and P2 `parser_B` re-parse their own `H0` reply; P1 `schema_B` reuses P3's — zero tokens, `source_family`, `source_config_id`, `from_cache = false` (CT-4 §4.1).
5. Rows: `state` from `config_id`; `mechanism` null for `H0`; `replicate_id = 0`; provenance from Sachin's factory; written through `ParquetStorageService`.
6. Infrastructure failure of an item → no row; batch continues; resume re-runs absent keys only.

**Tests.** `CT4-T03`, `CT4-T04`; integration with the stub (W5) then a real model (EXP-1).
**Acceptance.** 540 requests per model and world at most (450 without P5); P1 ≤ 90.

#### B4. `CostRatioTracker` (R2-M2) · Weeks 5–6

**Steps.** Count tokens per distinct request (probe per family; rollout per run) as rows are written; publish running totals to `RunService` progress for Tabs 2 and 4 (M-4). Never compute or display ρ as a result.

#### B5. `PromptParityTest` and Golden Malformed Cases (M-3) · Weeks 4–6

- `PromptParityTest` (`CT2-T06`): for a set of histories (live-episode and gold-prefix), the rollout path and the probe path give byte-identical messages and constraint, across all five configurations and both `supports_system_role` values.
- Golden cases (`CT2-T03`): 10 cases for each of Nikhil's 10 categories, each with the expected State A and State B result. Nikhil reviews.

### Part C: Worlds

#### C1. `InventoryEnv`, `LedgerEnv` (R1-A3, R4-M1) · YAML W4, code W9–16

**Steps.** Author `w3_inventory.yaml` (8 tools per spec, `world_index = 2`) and `w4_ledger.yaml` (6 tools, `world_index = 3`) with the CT-2 §4.2 information; implement on Nikhil's framework; model mistakes return error observations; atomic calls; run the oracle-validity harness. Reviewer: Nikhil.
**Tests.** `CT2-T07`, `T09`, `T10`, `T11`. **Acceptance.** `hp generate --all --verify-oracle` green before IC-3.

---

## 5. UI States Summary

| State | Behaviour (all tabs) |
|---|---|
| Loading | htmx indicator on the fragment being refreshed |
| Empty | Explicit message naming what is missing and which step produces it |
| Backend error | Show the CT-3 or CT-5 code, message and `details`; never hide or retry silently |
| Python down | Global banner; Python-dependent actions disabled |
| Stale data | Show the export time (`manifest.json`) and the analysis `created_at` |
| Not for reporting | `dataset_frozen: false` badge on every analysis view |

---

## 6. Implementation Sequence

`●` independent (mock data or agreed interface) · `◐` needs another member first · `◆` integration point

| Week | Work | Waits on |
|---|---|---|
| 1 | ● A1 shell; ● B1 draft | — |
| 2 | ● A2 health view; ◆ **IC-0** | Sachin's supervisors, Zeeshan's health |
| 3 | ● B1 with Zeeshan; ● A3 with a synthetic event source; ● C1 YAML drafts | Nikhil's YAML layout |
| 4 | ● B1 frozen; ◐ B2 (world framework); ● B5 golden cases; ● C1 YAMLs; ◆ **IC-1** content | Nikhil (framework, fault categories) |
| 5 | ◐ B3 (`PromptAssembler`, `OutputParser`, jobs API, cache); ◐ A3, A4 on real `RunService` events; ● B4 | H8, H10, H11 |
| 6 | ● B5 `PromptParityTest`; ◐ B3 on the stub; ◆ **W6 Core Gate** | — |
| 7–8 | ◐ EXP-1 probes; ● A5, A8 shells; ◆ **IC-2** | Real model, query API, analysis tables |
| 9–12 | ● C1 code; ● A5 full; ◐ probe data for the W13 m lock (EXP-1 probes; extra pilot if Zeeshan asks) | — |
| 13–16 | ● A6 QA tooling; ◐ A7, A8 full, A9 (prediction API, H15); ◆ **IC-3** | H14, H15 |
| 17–23 | EXP-5 battery; QA W20–22; ◆ **IC-4** | Roster, `max_tokens` |
| 24–32 | Final Tab 5 dashboards | Final analysis |
| 33–40 | Tab 6 polish and rehearsals; ◆ **Final Defense** | Final artifact |

---

## 7. Handoffs

| # | Direction | What | Week |
|---|---|---|---|
| H5 | Nikhil → you | CT-2 records | 3 |
| — | Nikhil → you | World framework, YAML layout, fault categories, canonical action text and equality | 3–4 |
| — | You ↔ Zeeshan | Item definitions | 4 |
| H8 | Nikhil → you | `PromptAssembler`, `OutputParser` | 5 |
| H10 | Zeeshan → you | Jobs API, score | 5 |
| H11 | Sachin → you | `RunService` API and events | 5 |
| — | Sachin → you | Query API signatures (full by W16) | 5 |
| H14 | Zeeshan → you | Analysis tables, dashboards | W8 shell, W16 full |
| H15 | Zeeshan → you | Prediction API, fixture artifact | 16 |

---

## 8. Test Checklist

| Contract | Tests |
|---|---|
| CT-2 | `T03` cases, `T06` (you write); `T07`, `T09`, `T10`, `T11` for worlds 3–4 |
| CT-4 | `T03`, `T04`, `T15`, `T16` |
| CT-5 | `T04`, `T05`, `T14` |
| Panel | MockMvc per tab (render, actions, error states); CSRF and Host tests; SSE reconnect test; manual checklist per tab before each IC (Rec.; no browser automation required) |

---

## 9. Deliverables and Acceptance

| By | Deliverable | Accepted when |
|---|---|---|
| IC-0 (W2) | Panel shell, Tab 1 health | Health of all processes shown |
| IC-1 (W4) | Item definitions; world 3–4 YAMLs; golden cases | Reviewed, frozen, allocation checks pass |
| W6 | `PrefixExtractor`, `ProbeEngine`, `CostRatioTracker`, `RunEventBus`, Tab 2, `PromptParityTest` | `CT4-T03`, `T04`, `T16`; `CT5-T04`, `T05`; `CT2-T06` green |
| IC-2 (W8) | EXP-1 probes; Tabs 3, 5 shells | 60 prefixes probed; Tab 3 shows raw vs parsed JSON; Tab 5 streams a job |
| IC-3 (W16) | Worlds 3–4; Tabs 3–6 full; QA tooling | Oracle tests green; `CT4-T15`; `CT5-T14` on the stub |
| IC-4 (W23) | EXP-5 probes; 240 ratings by two raters | Completeness clean; ratings exported |
| W40 | Tab 6 demo | Passes twice from a clean clone in about 2 minutes |

---

## 10. Decisions and Open Items You Own or Track

Decided on 2027-01-02 by Zeeshan, except the query API method list and the QA sample seed, which are left to the implementation. See [DECISIONS.md](../DECISIONS.md).

| Item | Role | Due |
|---|---|---|
| CT4-OP-2, CT5-OP-1 (item scoring, P5 feature) | Owner with Zeeshan | W4 |
| CT-4 derived 6.1, 6.2 (one prefix per task, item values never null) | Confirm | W3 |
| CT-5 derived 7.9 (demo isolation), 7.10 (job-stream resume) | Confirm with Sachin, Zeeshan | W3 |
| Query API method list | Agree with Sachin | W5 |
| QA sample seed and rule | Owner | Before W20 |
| CT5-OP-6 (Tab 6 artifact) | With Zeeshan | R6 |

---

## 11. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| R4 load: four tabs, QA tooling, two worlds | IC-3 slips | Build tabs against synthetic data from W6; worlds first in W9–12, tabs W13–16 |
| `PromptAssembler` late (H8) | `ProbeEngine` blocked | Code against the H5 interfaces with a stub builder |
| SSE behaves differently behind htmx on reconnect | Missed state changes | Snapshot first on every connection (C5-D-3); test reconnect explicitly |
| Long transcripts or large Parquet slow the Panel | Unusable Tab 3 | Paged queries in Sachin's API; render fragments on demand |
| QA blinding leak | QA invalid | `CT4-T15`; review the QA view with a second member before W20 |
| Tab 6 exceeds ~2 minutes on `laptop_6gb` | Demo fails | Time it at IC-3; cut list item 6 (recorded run) as fallback |

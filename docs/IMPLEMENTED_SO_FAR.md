# Harness-Probe: What Has Been Implemented So Far

**Last updated:** 2027-01-02
**State this page describes:** `main` at `4179ebc` (after PR #11), plus two open branches of Zeeshan: the `analysis` job (`zeeshan/r2-analysis-job`, PR #12) and the decisions (`zeeshan/decisions`)

**All open decisions were taken on 2027-01-02.** Zeeshan took them for every owner, because no teammate can review. They are in [DECISIONS.md](DECISIONS.md), with what still needs a measurement.

This is the shared progress page for the whole team. It says what is built, how it was checked, and what is still open. It is not a contract: if it disagrees with [Contracts](Contracts/), the contract is right. Each person keeps a detailed page in their own folder, such as [Zeeshan/IMPLEMENTED_SO_FAR.md](Zeeshan/IMPLEMENTED_SO_FAR.md).

**Please update your own section when you merge a PR.**

## Overall progress

The plan ([IMPLEMENTATION_MASTER_PLAN.md](Implementation/IMPLEMENTATION_MASTER_PLAN.md)) lists **70 tasks for R0 to R4** (Weeks 1–16): 55 tasks with one owner and 15 shared tasks (`-A` tasks and gates). R5 to R7 (Weeks 17–40) are listed only at checkpoint level.

Each task below counts as 1 when done, as a fraction when partly done, and as 0 when not started. Early drafts written by someone other than the owner count for a small part only. The plan does not size its tasks, so these numbers are an estimate.

| Person | Own tasks in R0–R4 | Done | % |
|---|---|---|---|
| Zeeshan | 19 (+ handoff H12, done) | 11.7 | **62%** |
| Sachin | 14 | 2.4 | **17%** |
| Nikhil | 13 | 0.4 (early drafts by Sachin, prompt component list by Zeeshan) | **3%** |
| Namrata | 9 | 1.7 (probe item definitions, by Zeeshan) | **19%** |
| Shared (`-A` tasks and gates) | 15 | 2 (R0-A1, repo layout; R1-A1, derived rules confirmed) | **13%** |
| **Whole team, R0–R4** | **70** | **18.2** | **about 26%** |
| **Whole project, R0–R7** (R0–R4 taken as about 70% of all the work) | — | — | **about 18%** |

How the numbers are counted:

- **Zeeshan:** R0-Z1 to R0-Z8 (8), R2-Z1, R2-Z2 and R2-Z3 (3). R2-Z1 counts in full once the `analysis` job PR is merged; until then it is 0.8. R3-Z2 counts 0.7: the method and record format are written but not used yet. H12 is a handoff, not a numbered task, so it is not counted.
- **Sachin:** R0-S1 (0.8, no GPL ban yet), R0-S3 (1), R0-S5 (0.2, the client on `main` does not follow CT-3), and prototypes close to R2-S3 (0.1, the cache key does not follow the CTs) and R2-S5 (0.1). R3-S1 counts 0.2: the gates and dependencies are decided, the files are not written.
- **Nikhil:** Sachin's early versions of R2-N1 (0.1), R2-N2 (0.1) and R2-N5 (0.1). They were lowered on 2027-01-02 because the contract check below found that they use a different action format from CT-2 and have no loop rules. They have to be reviewed or replaced. R1-N2 counts 0.1: the component list is decided, the texts are not written.
- **Namrata:** R0-M2 (1) and R1-M1 (0.7, because the definitions must still be compared with Master Specification §11).
- The 3.7 tasks added on 2027-01-02 are **decisions and definitions, not code**.

Zeeshan's own page uses effort-weighted units, so its numbers differ: 54% of R0–R4 and about 38% of the whole plan.

## Overview

| Person | Area | Plan tasks with code on `main` | Detailed page |
|---|---|---|---|
| Zeeshan | Python: `hp_inference`, `hp_llmops`, `hp_analysis` | R0-Z1 to R0-Z8, R2-Z1 to R2-Z3, H12 | [Zeeshan/](Zeeshan/) |
| Sachin | Java: Maven, `hp-contracts`, `hp-engine`; early versions of `hp-mech` and `hp-worlds` | R0-S1 (part), R0-S3; first drafts of R0-S5 and of Nikhil's R2-N1, R2-N2, R2-N5. Three newer commits are on his branch only | Not yet in the repo |
| Nikhil | Harness (`hp-mech`), worlds framework | None yet | — |
| Namrata | Worlds content, probes, QA, Panel | None yet | — |

## Checks run on 2026-12-27 and 2027-01-02

| Check | Result |
|---|---|
| Java on `main`: `mvn -B -ntp verify` with JDK 21 and Maven 3.9.11 | **Pass**: 34 tests, 0 failures, ArchUnit green |
| Java on Sachin's branch at `3775b62` (2027-01-02) | **Pass**, including 13 `PythonInferenceClient` tests |
| Java ↔ Python hash parity (CT1-T10): the Java `GoldenVectorsTest` reads the shared `contracts/fixtures/ct1/golden_vectors.json` | **Pass** |
| Python on `main` with PRs #8–#10: `pytest`, `ruff`, `mypy` | **Pass**: 276 passed, 20 skipped (the skipped tests need a real `llama-server`) |
| Python with the `analysis` job (`zeeshan/r2-analysis-job`, 2027-01-02) | **Pass**: 286 passed, 20 skipped |
| Python with the decisions (`zeeshan/decisions`, 2027-01-02) | **Pass**: 290 passed, 20 skipped |
| Java `hp-contracts` tests on the edited golden vectors (`zeeshan/decisions`) | **Pass**, but on JDK 24 with the version rule skipped, because JDK 21 was not installed. The other modules were not run; no Java code changed |
| Java client talking to the Python service | **Does not work on `main`**, see [Open issue 2](#2-the-java-client-on-main-cannot-talk-to-the-python-service) |

There is no CI yet (`.github/workflows` does not exist). Every result above comes from running the checks by hand.

## Zeeshan: Python side

| Task | What it does | Status |
|---|---|---|
| R0-Z1 | `uv` project with the four packages, pytest, ruff, mypy | Done, on `main` |
| R0-Z2 | CT-1 types, canonical JSON, hashes, shared golden vectors | Done, on `main`; the rounding details were accepted on 2027-01-02 |
| R0-Z3 | `hp_inference` service: auth, `X-HP-Contract`, error envelope, health, status, attach, detach, `/v1/generate` | Done, on `main` |
| R0-Z4 | `MockLlamaServer`, a fake `llama-server` for tests | Done, on `main` |
| R0-Z5 | `inference.yaml` (OpenAPI) and its drift test | Done, on `main` |
| R0-Z6 | Tested against a real `llama-server` (build `b13368`); `configs/llama_cpp.lock` | Done, on `main`; the lock was accepted on 2027-01-02 |
| R0-Z7 | `/v1/score` for probe P5 | Built and tested, on `main`; P5 is kept provisionally. T2 and T4 have not been run, because their wording is missing |
| R2-Z2 | `hp_llmops`: GGUF reader, SHA-256 check (`MODEL_HASH_MISMATCH`), system-role check, VRAM estimate, readiness smoke | Done, on `main`; VRAM numbers provisional until Week 6 |
| R2-Z1 | Jobs API: `generate_batch`, `analysis`, `model_verify`, `model_smoke`, event stream | Done. The `analysis` job is on `zeeshan/r2-analysis-job`, the rest is on `main`. The optional `bfcl_pilot` job belongs to R4-Z3 |
| R0-Z8 | `configs/models.yaml`: candidate models, all Q4_K_M, SHA-256 from Hugging Face; checked against CT-1 §11.1 | Done, on `main` with 10 models. `zeeshan/decisions` changes the list to 8 models in 5 lineages, a provisional 6 + 2 roster |
| H12 (Z-4) | Synthetic CT-4 data: `contracts/fixtures/ct4/` with `schema.json`, a complete synthetic dataset, known answers and 23 invalid cases; record checks in `hp_analysis.records` | Done, on `main`; P5 values and names updated on `zeeshan/decisions` |
| R2-Z3 | Analysis skeleton: input checks, calibration (τ) and main analysis (Δ, intervals, labels), `units.parquet`, atomic `data/analysis/<analysis_id>/` with `analysis_manifest.json`; `python -m hp_analysis <config.json>`. All 72 units of the synthetic answers match | Done, on `main`. `zeeshan/decisions` adds the P5 feature, the freeze check and the shared-request count |
| R3-Z2 | Cross-machine consistency method and its record format (CT-4 §4.5) | Method written on `zeeshan/decisions`; `hp merge` does not exist yet |

**Not started yet:** R3-Z1 (Week-6 benchmark, needs R0-S6), R3-Z3 (`power_sim.py`), R3-Z4 (pre-registration), R4-Z1 to R4-Z4.

Details: [Zeeshan/IMPLEMENTED_SO_FAR.md](Zeeshan/IMPLEMENTED_SO_FAR.md). Decisions: [DECISIONS.md](DECISIONS.md), from [Zeeshan/NEEDS_APPROVAL.md](Zeeshan/NEEDS_APPROVAL.md). Measurements: [week2_smoke.md](week2_smoke.md), [p5_scoring.md](p5_scoring.md), [llmops_record.md](llmops_record.md), [jobs_record.md](jobs_record.md), [models_record.md](models_record.md), [synthetic_record.md](synthetic_record.md), [analysis_record.md](analysis_record.md).

## Sachin: Java side

### On `main` (PR #6)

Sachin's commit labels run from R0-S1 to R0-S15. The plan has only R0-S1 to R0-S6, so the table below maps each piece of work to the plan task it belongs to.

| What was built | Module | Plan task | Notes |
|---|---|---|---|
| Maven parent and five modules; Enforcer pins Java 21 and the Maven version | root `pom.xml` | R0-S1 | The GPL ban that R0-S1 asks for is not in the Enforcer rules yet |
| ArchUnit rules: layer order, no Spring in `hp-mech` or `hp-worlds`, `hp-contracts` stays a leaf | `hp-app` tests | R0-S1 | Green |
| CT-1 enums, identifiers, canonical JSON, hashes, provenance record, `ConfigValidationException` | `hp-contracts` | R0-S3 | Matches the Python side; golden vectors pass |
| `PythonInferenceClient`, `ClientInferenceSource`, `--live` flag on the CLI | `hp-engine` | First draft of R0-S5 | Does not follow CT-3 on `main`, see [Open issue 2](#2-the-java-client-on-main-cannot-talk-to-the-python-service) |
| `SchemaRenderer`, `OutputParser` (State B repair), `GrammarCompiler`, `MechanismConfig` | `hp-mech` | Nikhil's R2-N1, R2-N2 | Early versions; Nikhil owns these tasks |
| `EpisodeRunner` | `hp-engine` | Nikhil's R2-N5 | Early version |
| `SandboxWorld`, `KeyValueWorld`, `EpisodeGenerator`, `OodProbeSpec` | `hp-worlds` | No matching task | `KeyValueWorld` is not one of the contract slices; the R0 test world is `smoke_toy` (R0-N1) |
| `RolloutCache` (SHA-256 keys), `ProbeSuiteRunner`, `ProbeReportStore` (JSONL), `HarnessProbeCli` | `hp-engine` | Close to R2-S3 and R2-S5 | Prototype. CT-4 output is DuckDB and Parquet, not JSONL |

### Contract check of Sachin's code on `main` (2027-01-02)

Each class was read and compared with the contract section it implements.

| Class | Contract | Result |
|---|---|---|
| `Ct1Enums`, `Identifiers`, `CanonicalJson`, `ContractHashes` | CT-1 §4, §5, §7.3 | **Matches.** Same values as Python; golden vectors pass (CT1-T10) |
| `ProvenanceRecord` | CT-1 §6.1 | **Matches.** All 15 fields. Uses `REC_PROVENANCE_MISSING`, `REC_MOCK_IN_COLLECTION` and `REC_PROFILE_NOT_COLLECTABLE` as CT-1 §13 names them. `created_at` is UTC with `Z` and milliseconds (CT1-T14) |
| `MechanismConfig` | CT-1 §8.1 | **Matches.** The five `config_id` tuples are right, and `inter_PB_DB` is refused for probes with `REC_CONFIG_ID_INVALID` |
| `pom.xml` Enforcer | R0-S1, `ARCHITECTURE.md` §2 | **Partly.** Java `[21,22)` is pinned. The GPL ban is missing |
| `OutputParser` | CT-2 §6.1, §6.4 | **Does not match.** CT-2 §6.1 fixes the action format as `{"action": "call", "name": ..., "arguments": {...}}` and `{"action": "final", "answer": ...}`. The parser reads `type`, `tool` and `content` instead. State A is a hand-written parser, not strict Jackson (`FAIL_ON_TRAILING_TOKENS`). State B strips the fence and trailing commas, but does not normalize `True`/`False`/`None` or lenient quotes |
| `GrammarCompiler` | CT-2 §6.5 | **Does not match.** State B must send a flat-union `json_schema` first, with GBNF only as the fallback. This class emits GBNF only, in the wrong action format, and the call branch has no `arguments`, so a constrained model cannot pass any |
| `EpisodeRunner` | CT-2 §8 (R1–R8) | **Prototype only.** It handles one reply. There is no loop, no counters, no step limit, no parse-error message and no `failure_reason`. `allowArgumentFallback` fills in the task's own target key and value when the model gives no arguments. That must never reach a real run, because it would score a model failure as a success |
| `RolloutCache` | CT-1 §4.3, CT-3 §3.2 | **Does not match.** The key is `config_id`, `probe_id`, `episode_id` and the model's reply. CT-1 requires `replicate_id` in the key and CT-3 requires `server_fingerprint`. The reply is the cached value, so it cannot be part of the key. CT-4 §4.3 stores the cache in SQLite (`data/hp_control.db`), not in memory |
| `ProbeReportStore` | CT-4 §4.3 | **Does not match.** It writes JSONL. CT-4 requires DuckDB, then a Parquet export with `manifest.json` |
| `OodProbeSpec`, `ProbeSuiteRunner` | CT-1 §4.4 (D-2) | **Risk.** It runs "probes" with renamed tools on the OOD worlds, which is in effect an S4 probe set. D-2 says no S4 probe pool exists. It writes no probe rows yet, but it should be removed or renamed before it does (`CT1-T05`) |
| `PythonInferenceClient` | CT-3 §3.1, §3.3 | **Does not match on `main`.** See [Open issue 2](#2-the-java-client-on-main-cannot-talk-to-the-python-service) |

### On his branch only: commits `2789e9c`, `120263c`, `3775b62` (2026-12-25 to 2026-12-30)

`feature/sachin-project-setup` has three commits that are not on `main`. They rewrite `PythonInferenceClient`. Zeeshan reviewed them against CT-3 on 2027-01-02.

**Now correct:**

- `/v1/generate`, `Authorization: Bearer`, `X-HP-Contract: 1` and the CT-3 body (`request_id`, `model_id`, `messages`, `constraint`, `sampling`).
- Retries only for `BUSY`, `SERVER_UNREACHABLE` and `TIMEOUT`, waiting 1 s, 4 s, then 16 s, at most 3 retries. A 200 reply with `finish_reason = error` is retried (C3-D-3). A retry reuses the same `request_id`.
- A real JSON parser replaces the regular expressions, and `timings` is read.

**Still needed before approval:**

1. `HarnessProbeCli` builds the client without a token, so the live path gets 401.
2. After the last retry, a `finish_reason = error` reply comes back as a normal reply, and its partial text reaches the harness. It should fail, so the run is marked `FAILED_INFRA`.
3. `maxRetries` can be set below 3 and `retryBackoff` is never used. CT-3 freezes the policy, so both should go.
4. `escape()` does not escape control characters other than `\n`, `\r` and `\t`, so some messages produce invalid JSON.
5. `DEFAULT_SAMPLING` (`top_k=0`, `seed=0`, `max_tokens=512`) is used on the only live path. CT-3 §3.3 requires the values from `configs/sampling.yaml` and `seed = task_seed`.
6. Minor: a test uses `INVALID_REQUEST`, which is not a CT-3 code (`BAD_REQUEST` is). Retrying on `IOException` is not in CT-3.

This branch is based on the history from before the force push (see [Open issue 1](#1-branches-from-before-the-force-push)), so it should be rebased onto the current `main` before a PR.

**Not built yet in Sachin's R0 list:** CI (R0-S2), `ScriptedInferenceStub` (R0-S4), a CT-3-compliant retry policy (R0-S5), `PythonServiceSupervisor` and `LlamaServerManager` (R0-S6). The progress report named in the PR #6 description (`docs/Sachin/PROGRESS_REPORT_FEATURE_SACHIN_PROJECT_SETUP.md`) is not in the repo.

## Nikhil and Namrata

No commits yet. Nikhil's R0 tasks are R0-N1 (`smoke_toy` world, needed for IC-0) and R0-N2 (CT-2 records). Nikhil asked for Master Specification §10 (R1–R8 wording), §16.1 (Mock 1 and Mock 2, and the meaning of L in 0.84(L+1)) and the starting tool summaries for `w1_files` and `w2_calendar`. The copy of the Master Specification the team has ends at §2.5 (15 pages), so a full copy is needed. Until then, CT-2 §8 and §12 (D1, D2) define the loop rules and the context-overflow handling. Namrata's are R0-M1 (`hp-app` shell and Tab 1) and R0-M2 (draft probe items P1–P6).

## Open issues

### 1. Branches from before the force push

A force push on 2026-12-27 rewrote the history of `main` and dropped PRs #8, #9 and #10. PR #11 brought them back, so nothing is missing now. Branches made before that date still carry the old history. Rebase them onto the current `main` before opening a PR; this affects `feature/sachin-project-setup`. Please do not force-push `main` again.

### 2. The Java client on `main` cannot talk to the Python service

`PythonInferenceClient` on `main` does not match CT-3 §3:

| CT-3 says | Java client on `main` does |
|---|---|
| `POST /v1/generate` | `POST /generate`, which returns 404 |
| `Authorization: Bearer <HP_API_TOKEN>` | No auth header, which returns 401 |
| `X-HP-Contract: 1` | No header, which returns `CONTRACT_MISMATCH` |
| Body: `request_id`, `model_id`, `messages`, `constraint`, `sampling` (temperature, top_p, top_k, seed, max_tokens) | Body: `model`, `messages`, `temperature`, `max_tokens` |
| Response: `text`, `finish_reason`, token counts, `timings`, `server_fingerprint` | Reads only `text`, with a hand-written parser |
| Retry policy (CT3-T05) | No retry |

Sachin's branch (up to `3775b62`) fixes every row of this table but is not on `main` yet. Six smaller points are still open; see [his branch section](#on-his-branch-only-commits-2789e9c-120263c-3775b62-2026-12-25-to-2026-12-30). The Java side can follow [`contracts/openapi/inference.yaml`](../contracts/openapi/inference.yaml), which is the CT-3 API description.

### 3. For Java: shared CT-4 fixtures and the model registry

- `contracts/fixtures/ct4/` holds `schema.json`, a synthetic dataset and `invalid_cases.json` for Java's export tests. The export and the freeze manifest must use the field names of `synthetic/manifest.json` (CT-4 §4.5).
- `configs/models.yaml` holds `candidate` entries only. Java's config loader should accept `candidate` before the Week-9 roster lock (CT-1 §11.1).

### 4. For Java: what the decisions of 2027-01-02 add

- Java can now start an analysis with `POST /v1/jobs` and `type: analysis`: first `kind: calibration`, then `kind: main` with the `tau_analysis_id` of the calibration. See [jobs_record.md](jobs_record.md).
- `hp freeze` writes `data/freeze/MANIFEST.json`. The analysis compares its checksums with `data/parquet/` and records `dataset_frozen: true` when they match.
- Every `llama-server` launch needs the fixed arguments of CT-1 §12.4, and the launcher test must check them. Without them, Llama 3.2 gets a different prompt every day.
- P5 requests must run one at a time, with nothing else on the server (CT-3 §3.3).
- A command whose run ends `PAUSED` or `CANCELLED` exits with the new code 6 (CT-5 §5.3).
- The gates and dependencies for the experiment files are in CT-1 §10.4, and the probe scoring is in CT-4 §4.1.

### 5. No reviews

PRs #1 to #11 were all merged without a second team member's review. No teammate can review at the moment, so CT-1 §16.2 now says how a change may be merged without one. Such changes are recorded as not reviewed.

### 6. Stacked PRs

PRs #3, #4 and #5 were merged into their base branches, not into `main`. PR #7 fixed this. In future, merge stacked PRs from the bottom up, or change a PR's base to `main` before merging it.

## Integration milestones

| Milestone | Needs | Status |
|---|---|---|
| **IC-0**: `hp smoke` green on the mock and on the real server (end of Week 2) | R0-S6, R0-Z6, R0-N1 | Python side ready. Java side blocked on issue 2 and R0-S6. `smoke_toy` (R0-N1) not started |
| **IC-1**: contracts frozen (W3), content ready (W4) | R1-A1 to R1-A4 | Not started |
| **W6 Core Gate** | All R2 tasks | Python R2 work done once the `analysis` job PR is merged. R2-A1 (`ParquetRoundTripTest`) needs Sachin's R2-S4 |

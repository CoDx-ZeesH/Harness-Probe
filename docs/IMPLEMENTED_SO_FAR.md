# Harness-Probe: What Has Been Implemented So Far

**Last updated:** 2026-12-24
**State this page describes:** `main` after PR #7 (Sachin's PR #6 and all of Zeeshan's R0 and R2 service work), plus Zeeshan's open PRs #8 (R0-Z8), #9 (H12) and #10 (R2-Z3), to be merged in that order

This is the shared progress page for the whole team. It says what is built, how it was checked, and what is still open. It is not a contract: if it disagrees with [Contracts](Contracts/), the contract is right. Each person keeps a detailed page in their own folder, such as [Zeeshan/IMPLEMENTED_SO_FAR.md](Zeeshan/IMPLEMENTED_SO_FAR.md).

**Please update your own section when you merge a PR.**

## Overview

| Person | Area | Plan tasks with code | Detailed page |
|---|---|---|---|
| Zeeshan | Python: `hp_inference`, `hp_llmops`, `hp_analysis` (started); model registry | On `main`: R0-Z1 to R0-Z7, R2-Z1 (part), R2-Z2. In open PRs: R0-Z8, H12, R2-Z3 | [Zeeshan/](Zeeshan/) |
| Sachin | Java: Maven, `hp-contracts`, `hp-engine`; early versions of `hp-mech` and `hp-worlds` | R0-S1 (part), R0-S3; first drafts of R0-S5 and of Nikhil's R2-N1, R2-N2, R2-N5 | Not yet in the repo |
| Nikhil | Harness (`hp-mech`), worlds framework | None yet | — |
| Namrata | Worlds content, probes, QA, Panel | None yet | — |

## Checks run on 2026-12-24

| Check | Result |
|---|---|
| Java: `mvn -B -ntp verify` with JDK 21 and Maven 3.9.11 | **Pass**: 34 tests, 0 failures, ArchUnit green |
| Java ↔ Python hash parity (CT1-T10): the Java `GoldenVectorsTest` reads the shared `contracts/fixtures/ct1/golden_vectors.json` | **Pass** |
| CT-1 enums and ID patterns, Java compared with Python | **Same values** |
| Python: `pytest`, `ruff`, `ruff format --check`, `mypy` | **Pass** on `main`: 209 passed, 20 skipped (skipped tests need a real `llama-server`). On the PR #10 branch: 276 passed |
| Java client talking to the Python service | **Does not work yet**, see [Open issues](#open-issues) |

There is no CI yet (`.github/workflows` does not exist). Every result above comes from running the checks by hand.

## Zeeshan: Python side

| Task | What it does | Status |
|---|---|---|
| R0-Z1 | `uv` project with the four packages, pytest, ruff, mypy | Done |
| R0-Z2 | CT-1 types, canonical JSON, hashes, shared golden vectors | Done; a few rounding details need Sachin's agreement |
| R0-Z3 | `hp_inference` service: auth, `X-HP-Contract`, error envelope, health, status, attach, detach, `/v1/generate` | Done |
| R0-Z4 | `MockLlamaServer`, a fake `llama-server` for tests | Done |
| R0-Z5 | `inference.yaml` (OpenAPI) and its drift test | Done |
| R0-Z6 | Tested against a real `llama-server` (build `b13368`); `configs/llama_cpp.lock` proposed | Done; the lock needs approval |
| R0-Z7 | `/v1/score` for probe P5 | Built and tested; the keep-or-cut decision needs the T1–T5 checks from the Master Specification |
| R2-Z2 | `hp_llmops`: GGUF reader, SHA-256 check (`MODEL_HASH_MISMATCH`), system-role check, VRAM estimate, readiness smoke | Done; VRAM numbers provisional until Week 6 |
| R2-Z1 | Jobs API: `generate_batch`, `model_verify`, `model_smoke`, event stream | Done; the `analysis` and `bfcl_pilot` jobs come with R2-Z3 and R4-Z3 |
| R0-Z8 | `configs/models.yaml`: 10 candidate models, 5 lineages, all Q4_K_M, SHA-256 from Hugging Face; checked against CT-1 §11.1 | Done (`zeeshan/r0-models`); list open for team review |
| H12 (Z-4) | Synthetic CT-4 data: `contracts/fixtures/ct4/` with `schema.json`, a complete synthetic dataset, known answers and 23 invalid cases; record checks in `hp_analysis.records` | Done (`zeeshan/h12-synthetic`); item metrics are placeholders until CT4-OP-2 |
| R2-Z3 | Analysis skeleton: input checks, calibration (τ) and main analysis (Δ, intervals, labels), `units.parquet`, atomic `data/analysis/<analysis_id>/` with `analysis_manifest.json`; `python -m hp_analysis <config.json>` | Done (`zeeshan/r2-analysis-skeleton`); features provisional (CT4-OP-2, CT5-OP-1); job not yet wired |

Details: [Zeeshan/IMPLEMENTED_SO_FAR.md](Zeeshan/IMPLEMENTED_SO_FAR.md). Open decisions: [Zeeshan/NEEDS_APPROVAL.md](Zeeshan/NEEDS_APPROVAL.md). Measurements: [analysis_record.md](analysis_record.md), [synthetic_record.md](synthetic_record.md), [models_record.md](models_record.md), [week2_smoke.md](week2_smoke.md), [p5_scoring.md](p5_scoring.md), [llmops_record.md](llmops_record.md), [jobs_record.md](jobs_record.md).

## Sachin: Java side (PR #6)

Sachin's commit labels run from R0-S1 to R0-S15. The plan has only R0-S1 to R0-S6, so the table below maps each piece of work to the plan task it belongs to.

| What was built | Module | Plan task | Notes |
|---|---|---|---|
| Maven parent and five modules; Enforcer pins Java 21 and the Maven version | root `pom.xml` | R0-S1 | The GPL ban that R0-S1 asks for is not in the Enforcer rules yet |
| ArchUnit rules: layer order, no Spring in `hp-mech` or `hp-worlds`, `hp-contracts` stays a leaf | `hp-app` tests | R0-S1 | Green |
| CT-1 enums, identifiers, canonical JSON, hashes, provenance record, `ConfigValidationException` | `hp-contracts` | R0-S3 | Matches the Python side; golden vectors pass |
| `PythonInferenceClient`, `ClientInferenceSource`, `--live` flag on the CLI | `hp-engine` | First draft of R0-S5 | Does not follow CT-3 yet, see [Open issues](#open-issues). No retry policy yet |
| `SchemaRenderer`, `OutputParser` (State B repair), `GrammarCompiler`, `MechanismConfig` | `hp-mech` | Nikhil's R2-N1, R2-N2 | Early versions; Nikhil owns these tasks |
| `EpisodeRunner` | `hp-engine` | Nikhil's R2-N5 | Early version |
| `SandboxWorld`, `KeyValueWorld`, `EpisodeGenerator`, `OodProbeSpec` | `hp-worlds` | No matching task | `KeyValueWorld` is not one of the contract slices; the R0 test world is `smoke_toy` (R0-N1) |
| `RolloutCache` (SHA-256 keys), `ProbeSuiteRunner`, `ProbeReportStore` (JSONL), `HarnessProbeCli` | `hp-engine` | Close to R2-S3 and R2-S5 | Prototype. CT-4 output is DuckDB and Parquet, not JSONL |

**Not built yet in Sachin's R0 list:** CI (R0-S2), `ScriptedInferenceStub` (R0-S4), the CT-3 retry policy (R0-S5), `PythonServiceSupervisor` and `LlamaServerManager` (R0-S6).

The PR #6 description mentions `docs/Sachin/PROGRESS_REPORT_FEATURE_SACHIN_PROJECT_SETUP.md`, but that file is not in the merge.

## Open issues

### 0. For Java: shared CT-4 fixtures

`contracts/fixtures/ct4/` now holds `schema.json` (the CT-4 tables as data), a synthetic dataset and `invalid_cases.json`. Java's export tests can use them directly; see the README there. The export manifest's field names are a proposal (item 25 in [Zeeshan/NEEDS_APPROVAL.md](Zeeshan/NEEDS_APPROVAL.md)).

### 0b. For Java: the model registry is now real

`configs/models.yaml` now holds 10 `candidate` entries instead of an empty list. Java's config loader should accept `candidate` before the Week-9 roster lock (CT-1 §11.1). Four of the models think by default and SmolLM3 puts the date in its prompts: see items 20 and 21 in [Zeeshan/NEEDS_APPROVAL.md](Zeeshan/NEEDS_APPROVAL.md).

### 1. The Java client cannot talk to the Python service yet

`PythonInferenceClient` does not match CT-3 §3:

| CT-3 says | Java client does |
|---|---|
| `POST /v1/generate` | `POST /generate`, which returns 404 |
| `Authorization: Bearer <HP_API_TOKEN>` | No auth header, which returns 401 |
| `X-HP-Contract: 1` | No header, which returns `CONTRACT_MISMATCH` |
| Body: `request_id`, `model_id`, `messages`, `constraint`, `sampling` (temperature, top_p, top_k, seed, max_tokens) | Body: `model`, `messages`, `temperature`, `max_tokens` |
| Response: `text`, `finish_reason`, token counts, `timings`, `server_fingerprint` | Reads only `text`, with a hand-written parser |
| Retry policy (CT3-T05) | No retry |

The PR's loopback smoke test passed because it used a stand-in server built for this client, not the real Python service. The Java side can follow [`contracts/openapi/inference.yaml`](../contracts/openapi/inference.yaml), which is the CT-3 API description.

### 2. Stacked PRs did not reach `main`

PRs #3, #4 and #5 were merged into their base branches instead of `main`. The `zeeshan/sync-main` PR fixes this. In future, merge stacked PRs from the bottom up, or change a PR's base to `main` before merging it.

### 3. No reviews

PRs #1 to #6 were all merged without a second team member's review, although the plan requires one.

## Integration milestones

| Milestone | Needs | Status |
|---|---|---|
| **IC-0**: `hp smoke` green on the mock and on the real server | R0-S6, R0-Z6, R0-N1 | Python side ready. Java side blocked on issue 1 and R0-S6. `smoke_toy` (R0-N1) not started |
| **W3 contract freeze** | Every derived rule confirmed (R1-A1) | Not started |

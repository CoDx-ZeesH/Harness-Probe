# What Zeeshan Has Implemented So Far

**Last updated:** 2027-01-02

**Covers:** the repository structure, tasks R0-Z1 to R0-Z8 (the Python foundation, the real-server test, P5 scoring and the candidate models), R2-Z2 (model checks), R2-Z1 (background jobs), H12 (synthetic data) and R2-Z3 (analysis skeleton)

**Where the code is:** everything is on `main` except the `analysis` job, which is on `zeeshan/r2-analysis-job`. A force push on 2026-12-27 dropped PRs #8 to #10 from `main`, and PR #11 brought them back. None of the PRs had a second reviewer. The shared team page is [../IMPLEMENTED_SO_FAR.md](../IMPLEMENTED_SO_FAR.md).

This page explains the work in simple language. It is not a contract. If it disagrees with a file in [Contracts](../Contracts/), the contract is right.

## The big picture

Three programs run on one computer:

```text
Java controller  ──►  Python service (hp_inference)  ──►  llama-server
port 9090             port 9100                           port 8081
decides everything    passes messages and checks them     runs the AI model
```

Java is the boss. It never talks to the model directly. It asks the Python service, which asks `llama-server` and returns the answer. The Python service is what has been built so far.

## Summary

| Task | What it is | Status |
|---|---|---|
| Repository structure | Folders, Maven files and placeholder config files | Done, on `main` |
| R0-Z1 | Python project setup | Done, on `main` |
| R0-Z2 | Shared names, IDs and hashes | Done, on `main`; some details need Sachin's agreement |
| R0-Z4 | Fake `llama-server` for tests | Done, on `main` |
| R0-Z3 | The Python service | Done, on `main`; improved in R0-Z6 |
| R0-Z5 | API description file for Java | Done, on `main` |
| R0-Z6 | Test with a real `llama-server` | On `main`; decisions need approval |
| R0-Z7 | `/v1/score` for probe P5 | On `main`; keep-or-cut decision open |
| R2-Z2 | `hp_llmops`: model checks | On `main`; VRAM numbers provisional until Week 6 |
| R2-Z1 | Background jobs | Done: `generate_batch`, `model_verify` and `model_smoke` on `main`; `analysis` on its own branch |
| R0-Z8 | Candidate models | On `main`: 10 models in `configs/models.yaml` |
| H12 | Synthetic data | On `main`: CT-4-exact Parquet, known answers and record checks |
| R2-Z3 | Analysis skeleton | τ, Δ, labels, `units.parquet` and the analysis manifest; on `main` |

All 286 normal tests pass on a Windows computer without a GPU (on the `analysis` job branch). Another 20 tests run against a real `llama-server` with a small model, and they pass too. They are skipped unless you ask for them.

The list of things that still need a teammate's agreement is in [NEEDS_APPROVAL.md](NEEDS_APPROVAL.md).

## Progress tracker

**Last updated:** 2027-01-02, after the `analysis` job (R2-Z1)

This compares the work done with every task the [master plan](../Implementation/IMPLEMENTATION_MASTER_PLAN.md) gives Zeeshan. It is updated after each task.

### Own tasks, R0 to R4

| Task | What it is | Effort units | Status | Units done |
|---|---|---|---|---|
| R0-Z1 | `uv` project and package skeletons | 1 | ✅ Merged | 1 |
| R0-Z2 | CT-1 types, canonical JSON, golden vectors | 2 | ✅ Merged | 2 |
| R0-Z3 | `hp_inference` core | 3 | ✅ Merged | 3 |
| R0-Z4 | `MockLlamaServer` | 1 | ✅ Merged | 1 |
| R0-Z5 | OpenAPI v0 and drift check | 1 | ✅ Merged | 1 |
| R0-Z6 | Week-2 smoke on a real `llama-server` | 2 | ✅ Merged; the version lock still needs approval | 2 |
| R0-Z7 | `/v1/score` and `P5ScoringTest` | 2 | ✅ Merged; keep-or-cut waits for T1–T5 | 2 |
| R0-Z8 | Candidate `models.yaml` | 0.5 | ✅ Merged | 0.5 |
| R2-Z1 | Jobs API | 3 | 🟡 Built; the `analysis` job PR is not merged yet. `bfcl_pilot` is part of R4-Z3 | 3 |
| R2-Z2 | `hp_llmops` | 2 | ✅ Merged | 2 |
| H12 (Z-4) | Synthetic CT-4 data and known answers | 2 | ✅ Merged | 2 |
| R2-Z3 | Analysis skeleton on synthetic data | 5 | ✅ Merged; features provisional | 5 |
| R3-Z1 | Week-6 benchmark | 3 | ⬜ Not started | 0 |
| R3-Z2 | Cross-machine consistency method | 1.5 | ⬜ Not started | 0 |
| R3-Z3 | `power_sim.py` | 2 | ⬜ Not started | 0 |
| R3-Z4 | `docs/prereg.md` | 2 | ⬜ Not started | 0 |
| R4-Z1 | Roster lock and lineage | 1 | ⬜ Not started | 0 |
| R4-Z2 | `OodHospitalEnv` | 2 | ⬜ Not started | 0 |
| R4-Z3 | Optional BFCL bridge and pilot | 2 | ⬜ Not started | 0 |
| R4-Z4 | Full analysis, predictors and serving endpoints | 10 | ⬜ Not started | 0 |
| **Total** | | **47** | | **24.5** |

### Overall

| Method | Result |
|---|---|
| Task count (including H12) | 12 of 20 tasks, **60%** |
| Effort-weighted, R0 to R4 | 24.5 of 47 units, about **52%** |
| Effort-weighted, whole plan: adds about 20 units for shared and later work (R0-A2, R1-A1/A2, R2-A1, R4-A1 to A3, R5 monitoring analyses, R6 final statistics and predictor artifact) | 24.5 of about 67 units, about **37%** |

### How to read it

- The effort units are an estimate, not part of the plan. The plan does not size its tasks.
- "Built" is not the same as approved. PRs #1 to #11 are merged but had no second reviewer, and the open decisions are in [NEEDS_APPROVAL.md](NEEDS_APPROVAL.md). A task can lose units if a review asks for changes.
- Shared gates (IC-0, the W3 contract freeze, IC-1 to IC-3) are not counted. They also depend on other team members.
- The service side is mostly done. The analysis side, the larger half, has its test data (H12) and its skeleton (R2-Z3); the full analysis (R4-Z4) is the biggest task left.

## 0. Repository structure

**What:** the folders and starting files that the whole team works in.

**How:** it follows section 2.1 of the [Master Plan](../Implementation/IMPLEMENTATION_MASTER_PLAN.md). It has the five Java module folders with their `pom.xml` files, the `python/`, `configs/` and `contracts/` folders, and a `.gitignore` that keeps data and local settings out of Git. Most files were only placeholders.

## 1. Python project setup (R0-Z1)

**What:** a Python workspace that behaves the same on every computer.

**How:**

- **uv** installs Python 3.12 and the libraries. `uv.lock` records the exact version of each one.
- **FastAPI** and **uvicorn** run the web service, **pydantic** checks the data, and **httpx** sends requests to `llama-server`.
- **pytest** runs the tests, **ruff** checks code style, and **mypy** checks that types are used correctly.
- There are four packages: `hp_inference`, `hp_llmops`, `hp_analysis` and `hp_bfcl`. When R0-Z1 was done, only `hp_inference` had working code; `hp_llmops` was added in R2-Z2.

**Files:** [pyproject.toml](../../python/pyproject.toml), [uv.lock](../../python/uv.lock)

## 2. Shared names, IDs and hashes (R0-Z2)

### Shared names

**What:** Java and Python must use exactly the same words, such as `w1_files` or `schema_B`.

**How:** every allowed name and ID format from CT-1 is written in one file. A wrong spelling is rejected. It is never corrected or guessed.

**File:** [contract_types.py](../../python/src/hp_inference/contract_types.py)

### Hashes (fingerprints)

**What:** a hash turns some data into a 64-character code. The same data always gives the same code, and changed data gives a different one. The project uses this to tell whether two results were made under the same conditions.

**How:**

1. Write the data as text in one fixed way: keys sorted, no extra spaces. This is called canonical JSON.
2. Write decimal numbers as text with six digits, so `0.7` becomes `"0.700000"`. This stops Java and Python from writing the same number differently.
3. Run SHA-256 on that text to get the code.

| Hash | What it identifies |
|---|---|
| `prompts_sha256` | The set of prompt texts |
| `comparability_key` | The conditions that must match before results can be compared |
| `episode_id` | One episode: model, slice, split, task, config and replicate |
| `server_fingerprint` | One exact `llama-server` setup (built in R0-Z3) |

**File:** [canonical.py](../../python/src/hp_inference/canonical.py)

### Golden vectors

**What:** an answer sheet of example inputs and their correct hashes. Java and Python must both get these answers.

**How:** the canonical text was written by hand instead of being copied from the program's output, so the file really checks the code. Every example is marked `provisional` until Sachin agrees.

**File:** [golden_vectors.json](../../contracts/fixtures/ct1/golden_vectors.json)

## 3. Fake llama-server (R0-Z4)

**What:** `MockLlamaServer`, a small pretend `llama-server`. It lets the tests run without a GPU or a model. It is never used to collect data.

**How:** it is a real local web server that sends replies chosen by the test. It can also misbehave on purpose:

- answer slowly, or not be ready yet
- reject a grammar, or say the prompt is too long
- drop the connection before or during a reply
- return an error

It also records every request it receives. This is how the tests prove that the service sent exactly one request and changed nothing.

**File:** [mock_llama_server.py](../../python/tests/mock_llama_server.py)

## 4. The Python service (R0-Z3)

### What it can do

R0-Z3 built the first five requests below; R0-Z7 added `/v1/score`; R2-Z1 added the job requests (section 9).

| Request | In simple words |
|---|---|
| `GET /v1/health` | "Are you alive?" |
| `GET /v1/runtime/status` | "Which model is connected, and how busy is it?" |
| `POST /v1/runtime/attach` | "Connect to this model, and check it is the right one." |
| `POST /v1/runtime/detach` | "Forget the connected model." |
| `POST /v1/generate` | "Send these messages to the model and give me its reply." |
| `POST /v1/score` | "How likely is the model to write exactly this answer, token by token?" (added in R0-Z7) |

### What happens to every request

1. Check the secret token. A missing or wrong token gives `UNAUTHORIZED`.
2. Check the contract version. It must be `1`, or the answer is `CONTRACT_MISMATCH`.
3. Check the request's fields. Unknown, missing or wrong fields give `BAD_REQUEST`.
4. Do the work.
5. Return the result with the same `request_id` that Java sent, so Java can match them.

The token comes from the `HP_API_TOKEN` environment variable. The service will not start without it and does not log it. The service listens only on this computer (`127.0.0.1`).

### How attach works

Java starts `llama-server` and then tells Python what should be running. Python does this:

1. Forget any earlier connection.
2. Wait until `llama-server` is ready, for up to 60 seconds.
3. Read the server's real settings and compare them with what Java expects: model path, llama.cpp build and version, number of slots, and context size per slot.
4. Calculate the hash of the model file and compare it.
5. If anything is different, return `ATTACH_MISMATCH` with the full list of differences. No model stays connected.
6. If everything matches, save the connection and return the `server_fingerprint`.

`llama-server` does not report four settings: `cache_type_k`, `cache_type_v`, `flash_attn` and `gpu_layers`. Python accepts Java's values for these and lists them in `unverified_settings`, so it is clear that they were not checked.

### How generate works

1. Check that a model is connected and that it is the one Java asked for.
2. Check for a free slot. If all are in use, return `BUSY` at once. There is no waiting line.
3. Send one request to `llama-server`, with the messages, sampling settings and optional output rule (a JSON schema or a GBNF grammar).
4. Collect the reply piece by piece as it arrives.
5. Return the exact text, the reason it stopped, the token counts and the speed.

Special cases:

- **Too slow:** after 120 seconds, or the limit Java sent, Python closes the connection and returns `TIMEOUT`.
- **Cut off in the middle:** Python returns the part it received, with `finish_reason` set to `error`. The token counts are then empty.
- **No reply at all:** Python returns an error code.

### What it never does

- It never retries. Java decides that.
- It never saves old replies and reuses them.
- It never reads meaning from a reply or changes it.
- It never calls Java.

### Error codes

| Code | Meaning | Can Java retry? |
|---|---|---|
| `BAD_REQUEST` | The request is wrong | No |
| `UNAUTHORIZED` | The token is missing or wrong | No |
| `CONTRACT_MISMATCH` | Wrong contract version | No |
| `NOT_FOUND` | No such address | No |
| `ATTACH_MISMATCH` | The running model or server is not the expected one | No |
| `CONTEXT_OVERFLOW` | The prompt is too long for the model | No |
| `CONSTRAINT_REJECTED` | The server refused the schema or grammar | No |
| `BUSY` | All slots are in use | Yes |
| `SERVER_UNREACHABLE` | `llama-server` is not connected, not ready or failed | Yes |
| `TIMEOUT` | The reply took too long | Yes |
| `INTERNAL_ERROR` | A bug in the Python service | No |

### Which file does what

All of these are in [python/src/hp_inference/](../../python/src/hp_inference/).

| File | Job |
|---|---|
| `__main__.py` | Starts the service and reads the token |
| `app.py` | Builds the service and applies the checks made on every request |
| `routers/` | Defines the five addresses |
| `models.py` | Describes every request and response |
| `runtime.py` | Holds the attach, detach and generate logic |
| `llama_client.py` | The only file that talks to `llama-server` |
| `errors.py` | Lists the 11 error codes |
| `settings.py` | Holds the port, server address and time limits |

## 5. API description for Java (R0-Z5)

**What:** `inference.yaml` describes exactly what Java can send and what it gets back. The Java side can be built from this file.

**How:** the file is generated from the Python code. A test compares the two and fails if they differ, so neither can change unnoticed. We checked this by changing the file on purpose: the test failed, and it passed again once the file was restored.

**File:** [inference.yaml](../../contracts/openapi/inference.yaml)

## 6. Test with a real llama-server (R0-Z6)

**What:** until now the service had only talked to the fake server. This task checked it against the real program, with a small real model on the laptop's GPU.

**How:** we chose `llama.cpp` build `b13368`, started it with the `laptop_6gb` settings, and measured how it behaves. The important checks became automatic tests. The fake server now copies the real replies and error messages.

**What we fixed:**

- **Version check:** the real version text looks different from what we expected, so the comparison was corrected.
- **Thinking text:** some models write their thoughts before the answer. The server was removing that text from the reply. Our service now asks it to leave the reply unchanged.
- **Empty grammar:** the server silently ignored an empty grammar, so the reply had no rule at all. Our service now rejects it with `BAD_REQUEST`.

**What we learned:**

- `top_k = 0` really turns top-k off.
- The context limit counts only the prompt, not the reply.
- The same seed does not always give the same reply. The server's prompt cache is one cause and can be turned off. Running two requests at once is another.

**Files:** [week2_smoke.md](../week2_smoke.md), [test_real_server.py](../../python/tests/test_real_server.py), [llama_cpp.lock](../../configs/llama_cpp.lock)

## 7. P5 scoring (R0-Z7)

**What:** probe P5 asks how likely the model is to write the correct tool call. `/v1/score` answers with one number per token: its log-probability. It is closer to 0 when the model finds the token more likely.

**How:**

1. Ask `llama-server` to split the correct answer into tokens.
2. Force the model to write exactly those tokens, using a grammar that lists them.
3. Read the model's own probability for each token. This is measured before any sampling rule or grammar, as P5 requires ("unconstrained").

Python checks that every token has exactly one number. If one is missing, it returns `INTERNAL_ERROR` instead of a wrong or empty value.

**What we learned:**

- The same request gives exactly the same numbers when requests run one at a time.
- When two requests run together, the numbers can differ slightly.
- A character split over several tokens, such as some emoji, cannot be scored with this build.

**Still open:** P5 is kept only if five checks (T1 to T5) from the Master Specification pass. That document is not in the repository, so the keep-or-cut decision waits for its exact wording.

**Files:** [p5_scoring.md](../p5_scoring.md), [test_ct3_score.py](../../python/tests/test_ct3_score.py)

## 8. Model checks: hp_llmops (R2-Z2)

**What:** before a model is used, these tools check it. Later, the `model_verify` and `model_smoke` jobs will run them for Java and the Panel.

**How:**

| Tool | In simple words |
|---|---|
| GGUF reader | Opens the model file and reads its "label": number of layers, attention heads, longest context and chat template. It reads only the start of the file, so it takes under a second |
| SHA-256 check | Calculates the file's fingerprint and compares it with the registry. If they differ, it stops with `MODEL_HASH_MISMATCH` |
| System-role check | Tests whether the model's chat template accepts a "system" message. If not, Java must fold the system text into the user message (Gemma-style models) |
| VRAM estimate | Predicts how much GPU memory a model needs: model file + conversation memory (KV cache) + a small extra |
| Readiness smoke | Asks the running server three things: are you ready, are your settings right, can you write a short reply? |

**What we learned:**

- **KV cache:** the plan's formula gave exactly what `llama-server` reported, 51.00 MiB.
- **Total VRAM:** on this laptop the estimates were within 9 MiB of real use.
- **Overhead:** the extra amount (43 MiB) was measured on one small model only. Week 6 will measure it for every candidate model.
- **System role:** our answer agrees with `llama-server`'s own.

**Files:** [llmops_record.md](../llmops_record.md), the code in [python/src/hp_llmops/](../../python/src/hp_llmops/), and [test_llmops.py](../../python/tests/test_llmops.py)

## 9. Background jobs (R2-Z1)

**What:** some work takes too long for one request: hundreds of probe questions, or checking a model file of several gigabytes. Java starts such work as a **job** and checks on it later.

**How:**

1. Java sends the job. It gets a job number back at once.
2. The job waits in line (`queued`), then runs (`running`), then ends: `succeeded`, `failed` or `cancelled`. It only ever moves forward.
3. While it runs, Java can follow a live stream of events: state changes, progress ("3 of 10 done") and log lines. If the connection drops, Java reconnects and continues where it stopped.
4. When it ends, Java collects the result, page by page for big batches.

**The four jobs built so far:**

| Job | In simple words |
|---|---|
| `generate_batch` | Many probe questions, each answered like one `/v1/generate` call. Never more at once than the server has slots |
| `analysis` | Runs the statistics of section 12 on the exported data |
| `model_verify` | Checks a model file with the R2-Z2 tools: fingerprint, label, system-role support, VRAM need and a short readiness test |
| `model_smoke` | Only the readiness test, on the model already connected |

**Rules:**

- **Failed question:** if one question fails, for example because it is too long, the batch continues and that question is marked failed.
- **Server gone:** if the server stops answering, the whole job fails. The answers it already got are kept.
- **One at a time:** only one job runs at a time; the others wait their turn.
- **Kept in memory:** jobs are not saved to disk, so they are forgotten when the service restarts.

**How the `analysis` job works:**

1. Java sends the kind of analysis and the list of models. First comes a `calibration`, which fixes the noise floor τ. Then comes a `main` analysis, which names that calibration.
2. The service starts the statistics as a **separate program**, so a long calculation never slows down the service itself. It reads only `data/parquet/` and writes to `data/analysis/<analysis_id>/`.
3. If the data has a problem, the job fails with the reason (`ANL_INPUT_INVALID` or `ANL_TAU_NOT_LOCKED`), and the log lines list what was wrong, up to 100 problems.
4. If Java cancels, the program is stopped and everything it wrote is removed, even if it had just finished. Stopping the service does the same.

The random seed, the 10,000 resamples and m = 60 are fixed, so Java cannot change them by accident.

**Not yet built:** the optional `bfcl_pilot` job (R4-Z3).

**Files:** [jobs_record.md](../jobs_record.md), [jobs.py](../../python/src/hp_inference/jobs.py), [test_ct3_jobs.py](../../python/tests/test_ct3_jobs.py), [test_ct3_analysis_job.py](../../python/tests/test_ct3_analysis_job.py)

## 10. Candidate models (R0-Z8)

**What:** the list of models the project might test, in [configs/models.yaml](../../configs/models.yaml). Each entry has exactly the six fields CT-1 §11.1 allows: name, role, file name, SHA-256 fingerprint, family (lineage) and size in billions of parameters. All ten have the role `candidate`. The Week-6 benchmark narrows them, and in Week 9 the final 6 main and 2 reserve models are locked.

**The ten models:** Qwen3 0.6 B, 1.7 B, 4 B and 4 B-Instruct-2507; Llama 3.2 1 B and 3 B; Gemma 3 1 B and 4 B; SmolLM3 3 B; Phi-4-mini 3.8 B. They cover all five families and are all the same compression level (Q4_K_M).

**How:**

1. For each model, the file and its official SHA-256 were looked up on Hugging Face. Nothing was downloaded in full.
2. Only the start of each file (the header) was downloaded and read with the R2-Z2 tools: architecture, layers, context length, system-role support and a GPU memory estimate. All ten fit the 6 GB laptop by that estimate.
3. A new test checks the file against CT-1 §11.1: the right fields, valid names and fingerprints, known families, positive sizes, no duplicates, and the Week-9 roster rule (6 + 2, at least 4 families). Only the test reads the file. Python's service never does (CT-1 D-4).

**What the checks found:**

- **A bug, now fixed:** SmolLM3's template uses a Hugging Face tag (`{% generation %}`) that the system-role check could not read.
- **Gemma 3** joins the system text to the first user message by itself.
- **Four models "think" before answering** by default, and the contract has no way to turn that off yet.
- **SmolLM3 puts today's date into every prompt.**

The last three are open questions 16, 20 and 21 in [NEEDS_APPROVAL.md](NEEDS_APPROVAL.md).

**Files:** [models_record.md](../models_record.md), [models.yaml](../../configs/models.yaml), [test_ct1_model_registry.py](../../python/tests/test_ct1_model_registry.py)

## 11. Synthetic experiment data (H12)

**What:** fake experiment results in exactly the format Java will export (CT-4), so the analysis can be built and tested before any real experiment runs.

**How:**

1. **The rules as a file.** [schema.json](../../contracts/fixtures/ct4/schema.json) lists every column of the CT-4 tables, with its type, whether it may be empty, its allowed values and the key. Java can use the same file to test its exports.
2. **A checker.** [records.py](../../python/src/hp_analysis/records.py) checks a table against those rules and CT-4's record rules, and lists every problem with its contract code. Examples: a missing column, an empty required value, an unknown value, a duplicate key, a probe row in an outside (S4) world, a derived row without its source.
3. **A generator.** [synthetic.py](../../python/src/hp_analysis/synthetic.py) creates 6 made-up models in 4 worlds. It plants a known effect for each switch and writes the full design: 6,960 episodes and 16,560 probe rows. It also writes the **answers**, such as the noise floor τ, the effect Δ, the labels and the regret, computed by simple counting.
4. **Fixed example.** The default dataset is committed in [contracts/fixtures/ct4/synthetic](../../contracts/fixtures/ct4/synthetic/). Running the generator again gives exactly the same files.
5. **Broken examples.** [invalid_cases.json](../../contracts/fixtures/ct4/invalid_cases.json) lists 23 small edits that make the data invalid, each with the error code it must produce.

**Why it matters:** R2-Z3, the analysis skeleton, will be tested against these known answers. Sachin's real exports must pass the same checker (handoff H12, Week 6).

**Not final:** the probe scores and how they combine into features wait for Namrata's item definitions (CT4-OP-2). Open questions 23 to 26 are in [NEEDS_APPROVAL.md](NEEDS_APPROVAL.md).

**Files:** [synthetic_record.md](../synthetic_record.md), [test_ct4_synthetic.py](../../python/tests/test_ct4_synthetic.py)

## 12. Analysis skeleton (R2-Z3)

**What:** the first real analysis. It reads the experiment files, checks them, and works out for every unit whether the B setting helped, hurt or made no difference.

**How:**

1. **Check the input first.** Each file's fingerprint must match the export manifest before it is opened. The H12 checker then runs again. Any problem stops the analysis with `ANL_INPUT_INVALID` and a list of every finding. The turn-by-turn transcripts are never opened (CT-4).
2. **Calibration run.** It compares the two repeat runs of EXP-2 in each (model, world) cell, to see how much results change by chance alone. That gives the noise floor τ, at least 0.05. The run records τ, which "locks" it.
3. **Main run.** It must name the calibration run, or it stops with `ANL_TAU_NOT_LOCKED`. For each unit it compares the success rates of the A and B settings over the same 50 tasks, giving Δ. It then resamples the tasks 10,000 times for a 95% range, and labels the unit `help`, `neutral` or `hurt`. The label counts as **reliable** when the whole range is on one side of τ.
4. **Missing data.** On unfinished data, a unit with missing tasks is left out and listed. On frozen data, nothing may be missing.
5. **Safe writing.** Results go to a hidden temporary folder, which is renamed to `data/analysis/<analysis_id>/` only when everything is written. A crash leaves nothing half-written.

**Result on the synthetic data:** all 72 units match the known answers exactly.

**Not final:** the probe feature formula (Q as a plain average) waits for Namrata's item definitions, and the P5 feature waits for its name. The analysis can be started as a job (section 9). Open questions 27 to 31 are in [NEEDS_APPROVAL.md](NEEDS_APPROVAL.md).

**Files:** [analysis_record.md](../analysis_record.md), [run.py](../../python/src/hp_analysis/run.py), [test_ct5_analysis.py](../../python/tests/test_ct5_analysis.py)

## How to check it yourself

Run these in the `python/` folder:

```text
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
```

After an approved API change, update the description file with `uv run tests/update_openapi.py`.

Regenerate the synthetic data (the result must not change) and run an analysis on it:

```text
uv run python -m hp_analysis.synthetic ../contracts/fixtures/ct4/synthetic
uv run python -m hp_analysis <config.json>
```

A config needs at least `kind` (`calibration` or `main`), `roster`, `dataset_location` and `analysis_root`; a main analysis also needs `tau_analysis_id`. See [analysis_record.md](../analysis_record.md).

## What is not final yet

| Item | What is needed |
|---|---|
| The `llama.cpp` version and how it is started | Team approval, and the P5 keep-or-cut decision |
| Whether P5 stays in the project | The five P5 checks from the Master Specification |
| Starting `llama-server` from Java | Sachin's launcher. In R0-Z6 it was started without Java |
| Small hashing details, such as how to handle decimals with more than six digits | Sachin's agreement, and matching Java results |
| The 120 s and 60 s time limits | The Week-6 benchmark |
| GPU memory in `status` | Not measured yet, so it is always empty |
| Running on Ubuntu | Not tested yet |
| The candidate model list, and whether to keep the four models that think by default | Team review; the Week-6 benchmark (items 20 to 22) |
| Probe item scores, how they combine into features, and the P5 feature's name | Namrata's item definitions (CT4-OP-2, CT5-OP-1) |
| The analysis configuration, how τ is locked, and the bootstrap details | Sachin and Namrata; `prereg.md` by Week 8 (items 26 to 31) |
| How an analysis knows its data is frozen. CT-4 puts the freeze file in `data/freeze/`, the analysis may read only `data/parquet/`, and the code looks for it beside the data | Sachin's agreement, before Week 23 (item 28) |
| The shared CT-4 fixtures matching Sachin's real exports | Handoff H12 in Week 6 (items 23 to 25) |

## What has not been started

- The `bfcl_pilot` job and `hp_bfcl` (optional)
- The power simulation and `prereg.md` (R3-Z3, R3-Z4)
- Baselines, predictors, splits and the other CT-5 tables (R4-Z4)

The full task list is in [IMPLEMENTATION_ZEESHAN.md](../Implementation/IMPLEMENTATION_ZEESHAN.md).

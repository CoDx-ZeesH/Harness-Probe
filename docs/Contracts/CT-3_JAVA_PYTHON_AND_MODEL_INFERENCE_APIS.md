# CT-3: Java-Python and Model Inference APIs

**Project:** Harness-Probe (28_CS_4G_17) · **Baseline:** 1.0 · **Document date:** 18 December 2026
**Contract:** CT-3 (Priority P1) · **Contract major version:** 1 (`X-HP-Contract: 1`) · **Depends on:** CT-1, CT-2
**Document status:** Decisions C3-D-1 to C3-D-5 are **frozen**. The derived rules in §6 were confirmed, and the items in §7 decided, on 2027-01-02.

---

## Who this document is for

This is the developer-facing contract for every HTTP exchange needed to run inference and long jobs: Java to Python, and Python to `llama-server`. It fixes **information, behaviour, error semantics and responsibilities**. The committed file `contracts/openapi/inference.yaml` is the source of truth for the exact JSON schemas. Where this document gives a field name, the name is part of the contract. Where it says "implementer-defined", the owner decides and records the choice in `inference.yaml`.

| Reader | What to use it for |
|---|---|
| **Zeeshan** (maintainer: Python service, `hp_inference`, `llama_client.py`, `hp_llmops`) | All of it. Primary author of §3.3 to §3.6, §4, §5 |
| **Sachin** (maintainer: Java client, `InferenceClient`, `PythonServiceSupervisor`, `LlamaServerManager`; reviewer of the whole contract) | §2, §3.1, §3.2, §3.4 and the retry, timeout and cancellation rules |
| **Namrata** (reviewer of scoring; `ProbeEngine`) | §3.3 (`/v1/score`), §3.4 (`generate_batch`) |
| **Nikhil** (`EpisodeRunner`, `hp-mech`) | §3.3 response fields and §6.1 error handling as seen by the loop |
| **Authors of CT-4 and CT-5** | Reference these definitions, never redefine them |

**Status labels:** *Frozen* (confirmed decision), *Derived* (follows from the Master Specification, `ARCHITECTURE.md`, CT-1 or CT-2; confirmed 2027-01-02; §6), *Implementer-defined* (owner decides; the stated test proves it), *OPEN* (no item has this status since 2027-01-02; §7).

---

## 0. Decision Summary

| ID | Frozen decision | Section |
|---|---|---|
| C3-D-1 | `server_fingerprint` is the lowercase-hex SHA-256 of the canonical JSON (CT-1 §7.3) of the stable facts of the running server: model file SHA-256, `llama-server` release tag and version string, and launch settings (slots, context per slot, cache types, flash attention, GPU layers). It contains no process ID, port or time. The same setup after a restart gives the same fingerprint. | §3.2 |
| C3-D-2 | `POST /v1/runtime/attach` waits for `llama-server` to be ready (bounded by a timeout), then verifies and returns the fingerprint. Java never calls `llama-server`. Python is its only HTTP client. | §3.2 |
| C3-D-3 | `finish_reason = error` in a 200 response is a transient infrastructure condition. Java retries it on the retry schedule. After exhaustion the run is `FAILED_INFRA`. It is never scored as a model failure and never treated as a format failure. | §3.3, §6.1 |
| C3-D-4 | Four error codes are added to the Master Specification's seven: `UNAUTHORIZED` (401), `CONTRACT_MISMATCH` (400), `NOT_FOUND` (404) and `INTERNAL_ERROR` (500). None is retried. | §3.1 |
| C3-D-5 | Exact JSON schemas, optional fields and field order are defined in `inference.yaml` by the owners. This contract fixes the information, behaviour and tests. | §4 |

**Closed items from other contracts (derived, §6):** CT2-OP-1 (`supports_system_role` reaches Java through the `model_verify` job result). CT-1 OD-5 is closed in §7: no extra lock fields.

---

## 1. Purpose, Scope and Boundaries

**Purpose:** define what Java and Python send each other, what Python sends `llama-server`, and how failures are reported.

| In scope | Section |
|---|---|
| Common rules: headers, authentication, identifiers, timestamps, error envelope, retries | §3.1 |
| Launch, health, runtime status, attach, detach | §3.2 |
| `POST /v1/generate`, `POST /v1/score` | §3.3 |
| Jobs API and SSE | §3.4 |
| Python to `llama-server` | §3.5 |
| BFCL bridge (optional) | §3.6 |
| OpenAPI, versioning, compatibility | §4 |
| Contract tests | §5 |

| Out of scope (referenced only) | Owner |
|---|---|
| Identifiers, enums, provenance, `comparability_key`, sampling file, model registry, runtime profiles, `llama_cpp.lock` | CT-1 |
| Prompt assembly, parsing, constraint construction, failure reasons, the agent loop | CT-2 |
| Content of `generate_batch` items, probe records, response cache layout | CT-4 |
| `POST /v1/features/unit`, `POST /v1/predict`, `GET /v1/artifacts`, analysis job outputs, run states and events | CT-5 |

**Boundaries (frozen, not to be moved without Zeeshan's approval)**

- Java is the sole controller and the only caller of Python. Python never initiates a connection to Java.
- Python is the sole HTTP client of `llama-server`.
- Java supervises both processes: it launches, health-polls and restarts them.
- Java owns the agent loop, parsing, worlds, execution and the response cache. Python owns inference calls, LLMOps and analysis.
- `/v1/generate` performs no parsing, caching or retries.
- All three processes bind to `127.0.0.1` only (Java 9090, Python 9100, `llama-server` 8081).

---

## 2. Ownership

| Section | Maintainer | Reviewer | Reason |
|---|---|---|---|
| §3.1 Common rules | Zeeshan and Sachin (joint) | Each reviews the other's side | Shared by both ends |
| §3.2 Launch and runtime control | Sachin (requests, supervision), Zeeshan (responses, verification) | Each reviews the other's side | Process lifecycle is Java infrastructure. The service is Python |
| §3.3 Generation and scoring | Zeeshan | Sachin (generate), Namrata (score) | Zeeshan owns inference. Reviewers own the callers |
| §3.4 Jobs | Zeeshan | Sachin, Namrata | Job runner in Python. Callers are Java components |
| §3.5 Python to `llama-server` | Zeeshan | Sachin | Python-only, reviewed for supervision impact |
| §3.6 BFCL bridge | Zeeshan | Nikhil | Remote `SandboxEnv` (CT-2 §5) |
| §4 OpenAPI and versioning | Zeeshan | Sachin | |

Zeeshan approves cross-component decisions. A change to `inference.yaml` requires review by the other end's owner.

---

## 3. API Sections

### 3.1 Common Rules

**Transport.** Plain HTTP/1.1 with UTF-8 JSON on `http://127.0.0.1:9100`. No TLS (loopback only). All JSON keys are `snake_case`. All timestamps are ISO-8601 UTC.

**Required on every request**

| Item | Rule |
|---|---|
| `Authorization: Bearer <token>` | `<token>` is `HP_API_TOKEN`, generated per Java launch and injected into `hp-python` by `PythonServiceSupervisor`. It is never written to config files, logs or Parquet |
| `X-HP-Contract: 1` | The major contract version (CT-1 §16.1) |
| `request_id` | A Java-generated UUID. Echoed in every response and in logs. For `POST` requests it is a field of the JSON body. For `GET` requests it is a query parameter (derived, §6.1) |

**Authentication and version checks** are performed on every endpoint, including `GET /v1/health`. A missing or wrong token returns `UNAUTHORIZED`. A missing or different major version returns `CONTRACT_MISMATCH`.

**Error envelope.** Every non-2xx response has this body:

```json
{
  "request_id": "6f1c2a3e-8c1d-4a52-9b7e-0d2f4b1a9c10",
  "error": {
    "code": "BUSY",
    "message": "All slots are busy",
    "retryable": true,
    "details": {}
  }
}
```

`details` is a JSON object whose content is defined per code in `inference.yaml`. The `request_id` echoes the request's. If the request had none, it is `null`.

**Error codes (frozen)**

| Code | HTTP | `retryable` | Meaning | Source |
|---|---|---|---|---|
| `BAD_REQUEST` | 400 | false | Malformed request, schema violation, or both `json_schema` and `gbnf` set | Master Specification |
| `ATTACH_MISMATCH` | 409 | false | The running server or model does not match what Java expects | Master Specification |
| `CONTEXT_OVERFLOW` | 422 | false | The prompt exceeds the slot's context | Master Specification |
| `CONSTRAINT_REJECTED` | 422 | false | `llama-server` rejected the JSON Schema or GBNF | Master Specification |
| `BUSY` | 429 | true | No free slot | Master Specification |
| `SERVER_UNREACHABLE` | 503 | true | Python cannot reach `llama-server`, or no server is attached | Master Specification |
| `TIMEOUT` | 504 | true | The upstream call exceeded its timeout | Master Specification |
| `UNAUTHORIZED` | 401 | false | Missing or wrong bearer token | C3-D-4 |
| `CONTRACT_MISMATCH` | 400 | false | `X-HP-Contract` is missing or not the service's major version | C3-D-4 |
| `NOT_FOUND` | 404 | false | Unknown job, artifact or path | C3-D-4 |
| `INTERNAL_ERROR` | 500 | false | Unexpected defect in the Python service | C3-D-4 |

**Retry policy (Java, frozen).** Java never retries a code whose `retryable` is false. For `BUSY`, `SERVER_UNREACHABLE` and `TIMEOUT` it waits 1 s, then 4 s, then 16 s, retrying after each wait, up to three retries (four attempts) (derived reading of the schedule, §6.2). When retries are exhausted, the run is marked `FAILED_INFRA` (CT-2 §8.6). The same rule applies to a `finish_reason = error` reply (C3-D-3). Python never retries (§1).

**Contract of the retry.** A retry reuses the original `request_id` (derived, §6.2).

### 3.2 Launch and Runtime Control

#### Launch

`PythonServiceSupervisor` runs `python -m hp_inference --port 9100 --data-dir <path>` inside the locked `uv` environment, with `HP_API_TOKEN` in the environment. `<path>` is the project data directory. Java restarts the service after three consecutive missed health polls and then re-attaches the model (§3.2, Supervision).

#### `GET /v1/health`

Liveness and version. Requires auth. Returns, at least: the service status, the contract version, and a timestamp. Exact fields are implementer-defined (C3-D-5).

#### `GET /v1/runtime/status`

Returns, for Tab 1 and supervision:

| Information | Nullable |
|---|---|
| Liveness and contract version | No |
| Attached server: `model_id`, `server_fingerprint`, slots, context per slot | Yes (no server attached) |
| Busy slots | No |
| Tokens per second | Yes |
| GPU memory | Yes (CPU, or not measurable) |

#### `POST /v1/runtime/attach`

Verifies the running `llama-server` and returns its fingerprint (C3-D-1, C3-D-2).

**Request information (Java to Python)**

| Information | Source |
|---|---|
| `request_id` | §3.1 |
| `model_id` and the expected model file SHA-256 | `configs/models.yaml` (CT-1 §11) |
| Path of the model file | `LlamaServerManager`, which launched the server |
| Expected `llama-server` release tag and version string | `configs/llama_cpp.lock` (CT-1 §12.3) |
| Expected launch settings: slots, context per slot, cache types, flash attention, GPU layers | The selected runtime profile (CT-1 §12.2) |

**Behaviour**

1. Python polls `llama-server` readiness until it is ready or an attach timeout elapses. The timeout is configuration: 60 s until the Week-6 benchmark (§7). On expiry it returns `SERVER_UNREACHABLE`.
2. Python reads the properties of the running server (§3.5) and the model file's SHA-256.
3. Python compares every expected item with what it reads. Any difference returns `ATTACH_MISMATCH`, and `details` lists each field that differs with its expected and actual value.
4. On success Python computes `server_fingerprint` (C3-D-1) and returns it, with the verified facts.
5. Which settings can be read from the running server is limited by the locked build. Settings that cannot be read are verified by comparing with the flags Java passed at launch, and the response states which. This is confirmed by the Week-2 smoke test (§7).

**Fingerprint (C3-D-1).** Input object, canonicalised by CT-1 §7.3:

| Key | Value |
|---|---|
| `model_sha256` | SHA-256 of the GGUF file |
| `llama_cpp_build` | `release_tag` |
| `llama_cpp_version` | `version_string` |
| `slots`, `ctx_per_slot`, `cache_type_k`, `cache_type_v`, `flash_attn`, `gpu_layers` | The verified launch settings |

`gpu_layers` is included here although it is excluded from `comparability_key` (CT-1 D-17), because the fingerprint identifies one concrete server, and it is part of the response cache key. The fingerprint is stored as `server_fingerprint` in provenance (CT-1 §6).

#### `POST /v1/runtime/detach`

Marks no server attached. Idempotent. After a detach, `/v1/generate` and `/v1/score` return `SERVER_UNREACHABLE`. Java stops the process.

#### Supervision (frozen)

- Java polls `GET /v1/health` every 5 s. Three consecutive misses restart the Python service and then re-attach.
- Java watches the `llama-server` process. On exit it restarts it, up to 3 times with exponential backoff. Exhaustion pauses the run and marks it `FAILED_INFRA`.
- Only one `llama-server` runs at a time. Java stops the active instance before loading a different model.
- A restarted Python service has no attachment until Java re-attaches. Until then every inference call returns `SERVER_UNREACHABLE`.

### 3.3 Generation and Scoring

#### `POST /v1/generate`

Executes **one** model turn. Used synchronously by `EpisodeRunner` (CT-2 §8.3 step 3).

**Request**

| Field | Type | Rule |
|---|---|---|
| `request_id` | string (UUID) | §3.1 |
| `model_id` | string | Must equal the attached model, otherwise `ATTACH_MISMATCH` (derived, §6.3) |
| `messages` | array of `{role, content}` | The **post-fold** messages from `PromptAssembler` (CT-2 §6.6). Python never changes them. Roles: `system`, `user`, `assistant` |
| `constraint` | object | `kind` is `none`, `json_schema` or `gbnf`. `json_schema` requires a schema object. `gbnf` requires a grammar string. `none` carries nothing else |
| `sampling` | object | `temperature`, `top_p`, `top_k`, `seed`, `max_tokens` (§3.3, Sampling) |
| `timeout_s` | number | Optional per-request timeout. Defaults to the service setting (§7) |

**Constraint rules (frozen)**

- A request carrying both a JSON Schema and a GBNF grammar returns `BAD_REQUEST` (400). The schema allows only one of them under `constraint`, and the service enforces it again.
- `json_schema` and `gbnf` are passed to `llama-server` as given. Python does not construct, modify or validate the grammar's meaning. If `llama-server` rejects it, Python returns `CONSTRAINT_REJECTED`.

**Sampling.** Values come from `configs/sampling.yaml` (CT-1 §9), with these rules:

- `seed` is the episode's `task_seed` (CT-1 `seed_policy`), the same for every replicate.
- `top_k = 0` is sent as `0`. Whether the locked build treats `0` as "disabled" is verified by the Week-2 smoke test (§7), as CT-1 §9 requires.
- Decimal values are JSON numbers on the wire. Hashes over sampling use the CT-1 §7.3 canonical form, not the wire form (derived, §6.3).
- A request with `max_tokens = null` is rejected with `BAD_REQUEST` (CT-1: no collection run starts until the Week-6 benchmark sets it).

**Response (200)**

| Field | Type | Rule |
|---|---|---|
| `request_id` | string | Echo |
| `text` | string | The raw reply, unchanged. No parsing, trimming or repair |
| `finish_reason` | enum | `stop`, `length` or `error` |
| `prompt_tokens` | integer | |
| `completion_tokens` | integer | |
| `timings` | object | Prompt-processing and generation durations and rates as reported by `llama-server`. Exact fields are implementer-defined |
| `server_fingerprint` | string | The fingerprint of the attached server |
| `cached_prompt_tokens` | integer, optional | Prompt tokens reused by the server's own KV cache, when reported |

**Behaviour**

- `finish_reason = length` means the reply was cut, at `max_tokens` or because the slot context filled up (CT-2 R5 treats it as a parse failure).
- `finish_reason = error` is a transient infrastructure condition: for example `llama-server` closed the stream before finishing. `text` may be partial and must not be parsed or scored. Java retries (C3-D-3).
- The context limit is the slot's `ctx_per_slot`. It counts prompt tokens only, not `max_tokens`. The largest accepted prompt is `ctx_per_slot − 1` tokens; a longer one returns `CONTEXT_OVERFLOW` (422) (CT3-OP-3, measured on `b13368`). How the count is obtained (tokenising before the call, or the upstream error) is implementer-defined and tested (§5, `CT3-T07`).
- If no free slot exists, Python returns `BUSY` at once and never queues (derived, §6.4).
- If the upstream call exceeds the timeout, Python closes the upstream connection so the generation stops and the slot is freed, and returns `TIMEOUT` (derived, §6.2).

**Example**

```json
{
  "request_id": "6f1c2a3e-8c1d-4a52-9b7e-0d2f4b1a9c10",
  "model_id": "qwen-0.5b",
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "..."}
  ],
  "constraint": {"kind": "json_schema", "json_schema": {"oneOf": ["..."]}},
  "sampling": {"temperature": 0.0, "top_p": 1.0, "top_k": 0, "seed": 3042, "max_tokens": 512}
}
```

```json
{
  "request_id": "6f1c2a3e-8c1d-4a52-9b7e-0d2f4b1a9c10",
  "text": "{\"action\":\"call\",\"name\":\"list_files\",\"arguments\":{}}",
  "finish_reason": "stop",
  "prompt_tokens": 412,
  "completion_tokens": 18,
  "timings": {},
  "server_fingerprint": "9d1c...e7"
}
```

(The `model_id` and values in examples are illustrative. They are not registry entries.)

#### `POST /v1/score`

Token-ID log-probability scoring for probe P5. **Active only if the Week-2 `P5ScoringTest` passes** (Master Specification §11).

**Request information**

| Information | Rule |
|---|---|
| `request_id`, `model_id` | As for generate |
| `messages` | The post-fold messages up to the point where the answer would begin (built by `PromptAssembler`, so no skew) |
| `target_text` | The canonical gold call to score |
| `sampling.seed` | Optional, as for generate |

No constraint applies. Scoring is always unconstrained.

**Response information**

| Information | Rule |
|---|---|
| `request_id`, `server_fingerprint` | As for generate |
| `tokens` | One entry per token of `target_text`, in order: `token_id`, `token` (text piece), `logprob` |
| `logprob_kind` | Always `unconstrained` (P5 check T5) |
| `prompt_tokens` | Count of the prompt |

**Rules (derived, §6.5)**

- Python tokenises `target_text` with the loaded model's tokenizer. Java sends text, not token IDs.
- There is exactly one `logprob` per token. A missing value is an error (`INTERNAL_ERROR`), never `null` (P5 check T1).
- The same error codes and retry rules apply as for generate.
- **P5 requests run one at a time**, with no other request on the server, so that repeats are identical (ε = 0, CT3-OP-4). Java enforces this.
- Results are not cached (CT-4 §4.3).
- **Status (decided 2027-01-02): P5 is kept provisionally.** Checks T1, T3 and T5 are met (`docs/p5_scoring.md`). T2 and T4 have not been run, because their wording is not available. If either fails, P5 is cut before data collection starts.

**Cut behaviour.** If `P5ScoringTest` fails, P5 is cut. The path is then removed from `inference.yaml` and not served. A request returns `NOT_FOUND`. `ProbeEngine` does not call it, and the quiz runs on P1 to P4 and P6. The keep-or-cut decision is made by the end of Week 2 (IC-0) and is recorded by the presence or absence of the path in `inference.yaml`. Reinstating it later requires a contract change (§4.3).

### 3.4 Jobs (Asynchronous)

Long operations run as jobs. Jobs do not use the response cache (Java does, §6.6).

**Endpoints**

| Endpoint | Purpose |
|---|---|
| `POST /v1/jobs` | Submit a job. Returns the job ID, state and creation time |
| `GET /v1/jobs/{id}` | Job status: state, progress, timestamps, and any error |
| `GET /v1/jobs/{id}/events` | Server-Sent Events stream of progress and log events |
| `GET /v1/jobs/{id}/result` | The manifest or paged result of a finished job |
| `POST /v1/jobs/{id}/cancel` | Request cancellation |

**Job types (frozen)**

| `type` | Used by | Input and result content defined in |
|---|---|---|
| `generate_batch` | `ProbeEngine`: single-turn probe batches | Items and results: CT-4. Execution rules: this section |
| `analysis` | Java to Tab 5, EXP-9 | Outputs: CT-5. Python runs `hp_analysis` in a separate subprocess with the fixed seed `20261102`, reading only `data/parquet/` |
| `model_verify` | Tab 1, Tab 6 | Result below |
| `model_smoke` | Tab 1, Tab 6 | Result: pass or fail with the check results |
| `bfcl_pilot` | Optional (EXP-8) | Result: pilot summary |

**Job states (derived, §6.7):** `queued`, `running`, `succeeded`, `failed`, `cancelled`. A job moves forward only, and a finished job never changes state.

**Rules**

- `request_id` identifies the HTTP request. The job has its own `job_id`. A submit that is a retry reuses its `request_id` (§3.1), and a duplicate submit may therefore create a second job. The caller must not assume exactly-once creation (§6.2).
- **Events.** `GET .../events` streams `text/event-stream`. Every event carries a sequence number, a timestamp, a type (state change, progress, or log) and a payload. Event identifiers increase within a job. The stream ends after the final state event. Exact field names are implementer-defined. Java consumes it as a client. For Tab 5, Java proxies the stream to the browser. Resuming a dropped stream is OPEN (§7).
- **Result.** For a finished job, `/result` returns a manifest, or pages of items for large results. Requesting it for an unfinished job returns `BAD_REQUEST`.
- **Cancel.** A cancel request on a `queued` or `running` job moves it to `cancelled`. Cancelling a finished job has no effect and returns its final state. For `analysis`, the job writes to a temporary directory and renames atomically on success, so a cancelled job leaves no partial files (frozen by the Master Specification).
- **Slots.** A `generate_batch` job consumes `llama-server` slots like synchronous calls. The job runner never has more requests in flight than the attached server has slots. A batch item that cannot be completed after the job's own timeout is reported as failed in the result. A batch that fails because the server is unreachable ends in the state `failed`, with the same error code as a synchronous call would have returned (derived, §6.6).
- **Single analysis.** At most one `analysis` job runs at a time (derived, §6.7).

**`model_verify` result (information)**

| Information | Used by |
|---|---|
| Model file SHA-256 and whether it matches the registry | CT-1 §11 |
| GGUF metadata: `n_layers`, `n_kv_heads`, `head_dim`, `n_ctx_train`, chat template | VRAM estimate, checks |
| `supports_system_role` | `PromptAssembler` and `RoleFoldAdapter` (derived closure of CT2-OP-1, §6.8) |
| VRAM estimate and readiness smoke result | Tab 1 |

How Java stores the verified value for later runs is implementer-defined within CT-4's run records (§7).

### 3.5 Python to `llama-server`

Python's `llama_client.py` is the only client of `llama-server` (`127.0.0.1:8081`, plain HTTP, `httpx`).

**Used operations (frozen as a set; exact paths are those of the locked build, recorded in the Week-2 smoke test)**

| Purpose | Notes |
|---|---|
| Chat completion with sampling, optional `json_schema` or `grammar` | Used for `/v1/generate`. The chat template of the model is applied by `llama-server`. Python sends the already-folded messages |
| Server properties and readiness | Attach (§3.2) |
| Tokenisation | `/v1/score`, and context-overflow detection if used |
| Per-token log-probabilities of a given text | `/v1/score`. Must be unconstrained |
| Slot status | Busy-slot count for `/v1/runtime/status` and `BUSY` |

**Rules**

- One request to `llama-server` per `/v1/generate` call. No retries and no caching in Python.
- Python passes the constraint to the server as given. The mapping of `json_schema` and `gbnf` to the server's parameters is fixed per build and recorded in the Week-2 smoke test.
- `seed`, `temperature`, `top_p` and `top_k` are sent exactly as received. The confirmation that `top_k = 0` disables top-k in the locked build is a Week-2 deliverable (§7, CT-1 §9).
- The smoke test also confirms that the same request with the same seed gives the same reply, and measures nondeterminism for CT-1 OD-3.
- Upstream failures map to the error codes in §3.1: unreachable to `SERVER_UNREACHABLE`, timeout to `TIMEOUT`, a rejected grammar to `CONSTRAINT_REJECTED`, a too-long prompt to `CONTEXT_OVERFLOW`, any other upstream error to `finish_reason = error` when a partial reply exists, or to `SERVER_UNREACHABLE` when none exists (derived, §6.3).

### 3.6 BFCL Bridge (Optional, P3)

`POST /v1/bfcl/reset`, `/step`, `/state` and `/evaluate` implement a remote `SandboxEnv` (CT-2 §5.1) for the optional BFCL Multi-Turn pilot (EXP-8). The same headers, errors and retry rules apply.

| Endpoint | Information |
|---|---|
| `reset` | Start a task (identified by the bridge) and return the first observation |
| `step` | Execute one tool call and return the observation |
| `state` | Return the current state |
| `evaluate` | Return the benchmark's own verdict |

The BFCL pilot maps its `slice_id` to `bfcl_mt` (CT-1 §4). The bridge is not needed for the core experiments. If it is cut, the endpoints are removed from `inference.yaml` (§4.3). Request and response shapes are implementer-defined and fixed when EXP-8 is scheduled.

---

## 4. OpenAPI, Versioning and Compatibility

### 4.1 Source of truth

- `contracts/openapi/inference.yaml` is the single source of truth. It is OpenAPI 3.1.
- FastAPI generates a schema from the Pydantic v2 models. CI compares it with the committed file and fails on any difference (**drift check**).
- Java DTOs in `hp-contracts` mirror the schemas. A test fails if a DTO and the schema differ in field names, types or required flags (§5, `CT3-T01`).
- The file begins at **OpenAPI v0** at the end of Week 2 (IC-0) and is frozen with Contracts v1 at Week 3 (IC-1).

### 4.2 Versions

| Version | Meaning |
|---|---|
| `X-HP-Contract` | Major version of the contract set (CT-1 §16.1), currently `1`. A request with a different value gets `CONTRACT_MISMATCH` |
| `info.version` in `inference.yaml` | Version of this API. Minor bumps for compatible additions. A major bump matches `X-HP-Contract` |

### 4.3 Compatibility rules

| Change | Class | Effect |
|---|---|---|
| Adding an optional request field, an optional response field, a new endpoint, or a new error `details` key | Compatible | Minor bump. Java and Python ignore unknown response fields |
| Adding a new enum value used only by new data (CT-1 §16.3) | Compatible | Minor bump |
| Removing or renaming a field, changing a type or required flag, changing the meaning of a field or error code, or changing a retry class | Breaking | Major bump and `X-HP-Contract` increment. Data collected under the old behaviour is not merged with new |
| Removing `/v1/score` or the BFCL endpoints (cut) | Compatible for removal of an optional feature, at the cut decision before data collection | Recorded in `inference.yaml` |
| Reinstating `/v1/score` after data collection began | Breaking | Requires a contract change |

After the Week-3 freeze, every change needs a written change request, review by a second team member and approval by Zeeshan (CT-1 §16.2, which also covers the time when no teammate can review).

### 4.4 Sunset

There is one supported contract major version at any time. The two processes are always released together from one repository. There is no multi-version negotiation.

---

## 5. Validation and Acceptance Tests

| Test | Verifies | Blocked by |
|---|---|---|
| `CT3-T01 OpenApiDriftTest` | The generated schema equals `contracts/openapi/inference.yaml`. Java DTOs match it | None |
| `CT3-T02 CommonRulesTest` | Missing or wrong token gives 401. Wrong `X-HP-Contract` gives `CONTRACT_MISMATCH`. `request_id` is echoed in every response and error. Every error has the envelope | None |
| `CT3-T03 ConstraintExclusivityTest` | A request with both `json_schema` and `gbnf` returns 400. Each alone passes through unchanged. `none` sends no constraint | None |
| `CT3-T04 GenerateContractTest` | Using a stub server: raw text unchanged, `finish_reason` values, token counts, fingerprint, `max_tokens = null` rejected, no retry in Python | `ScriptedInferenceStub` |
| `CT3-T05 RetryPolicyTest` | Java retries only `BUSY`, `SERVER_UNREACHABLE`, `TIMEOUT` and `finish_reason = error`, at 1 s, 4 s and 16 s with the same `request_id`. It never retries the non-retryable codes. Exhaustion gives `FAILED_INFRA` and no episode row | Stub with injected faults |
| `CT3-T06 AttachTest` | Matching server gives a fingerprint. Each mismatch in a value the server reports (model, build number and commit, `slots`, `ctx_per_slot`) gives `ATTACH_MISMATCH` listing the field. `cache_type_k`, `cache_type_v`, `flash_attn` and `gpu_layers` are not reported, so they are accepted as declared and listed in `unverified_settings`. Same setup after restart gives the same fingerprint. Any changed setting gives a different one | Real `llama-server` (Week 2) |
| `CT3-T07 ContextOverflowTest` | A prompt of `ctx_per_slot` tokens or more returns `CONTEXT_OVERFLOW`, never retried, and CT-2 scores it `context_overflow` | Real `llama-server` |
| `CT3-T08 SlotsAndBusyTest` | Never more requests in flight than slots. A call with no free slot returns `BUSY` immediately | Real `llama-server` |
| `CT3-T09 TimeoutAbortTest` | After `TIMEOUT` the upstream generation stops and the slot is free | Real `llama-server` |
| `CT3-T10 JobsTest` | State transitions, events order and sequence, result paging, cancel (including no partial files for `analysis`), one analysis at a time | None |
| `CT3-T11 SupervisionTest` | Three missed health polls restart and re-attach. `llama-server` crash restarts at most 3 times then `FAILED_INFRA`. In-flight calls during a restart return `SERVER_UNREACHABLE` | Mock processes |
| `CT3-T12 P5ScoringTest` | The five Master Specification checks T1 to T5 on a model of 1 B parameters or fewer. Result decides keep or cut | Week 2 |
| `CT3-T13 TopKZeroTest` | The locked build treats `top_k = 0` as disabled. Same seed gives the same reply | Real `llama-server` |
| `CT3-T14 NoJavaToLlamaTest` | ArchUnit and a network test: Java code contains no client of port 8081, and Python never connects to Java | None |

CT-3 is accepted when every unblocked test passes on Ubuntu and Windows CI and every blocked test has passed on a real server.

---

## 6. Derived Rules (confirmed 2027-01-02)

Zeeshan confirmed all of them as written, for every owner named.

| ID | Rule | Basis | Confirms |
|---|---|---|---|
| 6.1 | `request_id` is a body field on `POST` and a query parameter on `GET`. | The Master Specification requires it on every request without saying where | Sachin |
| 6.2 | Retries: up to three retries after the 1 s, 4 s and 16 s waits (four attempts). A retry reuses the same `request_id`. Duplicate requests are safe for `/v1/generate` and `/v1/score` because they have no side effect except slot use. After a `TIMEOUT`, Python aborts the upstream call. There is no exactly-once guarantee for job creation. | The schedule implies three waits. A retried call is the same logical call | Sachin, Zeeshan |
| 6.3 | `model_id` in generate is checked against the attached model. Wire numbers are JSON numbers. An upstream error with a partial reply becomes `finish_reason = error`. Without a reply it becomes `SERVER_UNREACHABLE`. | Prevents calls against a stale attachment. The Master Specification lists `error` but not when | Zeeshan |
| 6.4 | Python never queues requests. Java limits in-flight generate calls to the profile's slot count, so `BUSY` is rare. | "Performs no retries" and the slot counts in CT-1 §12.2 | Sachin |
| 6.5 | `/v1/score` takes text, tokenises in Python, and returns one entry per token. | Java has no tokeniser. P5 test T1 needs one value per token | Namrata, Zeeshan |
| 6.6 | Java checks the response cache before submitting `generate_batch` items, submits only misses, and writes results after the job. Python caches nothing. | The Master Specification gives Python no caching | Namrata (layout in CT-4) |
| 6.7 | Job states are `queued`, `running`, `succeeded`, `failed`, `cancelled`. One `analysis` job at a time. | The Master Specification lists the operations, not the states | Zeeshan, Sachin |
| 6.8 | `supports_system_role` is returned by the `model_verify` result. | `hp_llmops` checks the chat template (Master Specification §6) | Nikhil, Zeeshan |

---

## 7. Open Items (decided 2027-01-02)

Decided by Zeeshan, for every owner, without a teammate's review. Reasons are in [DECISIONS.md](../DECISIONS.md).

| ID | Open item | Blocks | Owner (with) | Decision (2027-01-02, Zeeshan) |
|---|---|---|---|---|
| CT3-OP-1 | Timeout values: generate default, attach readiness wait, job timeouts. Depends on `max_tokens` (CT-1 OD-4) | Integration | Zeeshan (Sachin) | **Rule fixed, value in Week 6.** Generation: the larger of 120 s and twice the slowest full-length generation. Attach: the larger of 60 s and twice the slowest load. A batch item uses the generation timeout. `analysis` has none |
| CT3-OP-2 | Which launch settings the locked build exposes for attach verification, and extra `llama_cpp.lock` fields (CT-1 OD-5) | Attach verification details | Zeeshan (Sachin) | **Decided.** Four settings are not reported and are accepted as declared (`CT3-T06`). No extra lock fields. Fixed launch arguments are in CT-1 §12.4 |
| CT3-OP-3 | Whether the context limit counts prompt tokens only, or prompt plus `max_tokens` | `CT3-T07` | Zeeshan (Nikhil) | **Decided.** Prompt tokens only, at most `ctx_per_slot − 1` (§3.3) |
| CT3-OP-4 | Tolerance ε for P5 check T3 (repeats across slots) | `CT3-T12` | Zeeshan (Namrata) | **Decided.** ε = 0, with P5 requests one at a time (§3.3) |
| CT3-OP-5 | Resuming a dropped SSE stream (replay from a sequence number, or restart) | Tab 5 robustness | Zeeshan (Sachin) | **Decided.** Replay from `Last-Event-ID`, CT-5 derived 7.10 |
| CT3-OP-6 | Where the verified `supports_system_role` and the per-model constraint kind (CT2-OP-2) are stored for later runs | Role folding, Decoding B data | Sachin (Nikhil, Zeeshan) | **Decided.** The run manifest, CT-4 derived 6.7 |
| CT3-OP-7 | Cross-machine inference-consistency validation (CT-1 OD-3). The fingerprint already differs across machines when settings differ | Functional pairing across machines | Zeeshan | **Decided.** CT-4 §4.5 |

None blocks the rest of this document.

---

## 8. Change Control

Changes follow CT-1 §16. In addition:

- Changing a frozen decision (C3-D-1 to C3-D-5) requires a written change request, review by a second team member and approval by Zeeshan.
- Changing the fingerprint definition, an error code's meaning or retry class, or the constraint rules after data collection starts is a **breaking** change.
- Closing an open item (§7) or confirming a derived rule (§6) is a compatible change.

# Jobs Record (R2-Z1)

**Date:** 2026-12-21, `analysis` added 2027-01-02. **Run by:** Zeeshan. **Status:** `generate_batch`, `analysis`, `model_verify` and `model_smoke` are built and tested. The optional `bfcl_pilot` comes with `hp_bfcl`.

For Namrata (`ProbeEngine`, Tabs 1, 5 and 6) and Sachin (`InferenceClient`, handoff H10, due Week 5). The exact fields are in `contracts/openapi/inference.yaml`. This page explains how the jobs behave and lists every choice the contract left to the implementer.

## Endpoints (CT-3 §3.4)

| Endpoint | Returns |
|---|---|
| `POST /v1/jobs` | `job_id`, `state` (`queued`), `created_at` |
| `GET /v1/jobs/{id}` | State, progress (`done` of `total`), timestamps, and `error` when the job failed |
| `GET /v1/jobs/{id}/events` | Server-Sent Events, replayed from the start or after `Last-Event-ID` |
| `GET /v1/jobs/{id}/result` | The result, in pages for `generate_batch` |
| `POST /v1/jobs/{id}/cancel` | The job's status after the cancel |

The common rules of CT-3 §3.1 apply to all of them: bearer token, `X-HP-Contract`, and `request_id` in the body or the query. An unknown `job_id` gives `NOT_FOUND`.

## States and events

States move forward only (derived rule 6.7): `queued` → `running` → `succeeded`, `failed` or `cancelled`. A `queued` job can also go straight to `cancelled`.

Each event has `id` (its sequence number, starting at 1 and increasing by 1), `event` (its type) and `data`:

| Type | Payload |
|---|---|
| `state` | `{state}`, plus `error: {code, message}` for `failed` |
| `progress` | `{done, total}` |
| `log` | `{message}`: a failed batch item, a SHA-256 mismatch, an unreadable chat template, the `analysis_id`, or an input finding |

- The first event is always the `queued` state. The stream ends after the final state event.
- Every event is kept while the job exists, so `Last-Event-ID` always works (CT-5 derived 7.10).

## Choices left to the implementer

All accepted on 2027-01-02 ([DECISIONS.md](DECISIONS.md)).

| Choice | Decision | Why |
|---|---|---|
| How many jobs run at once | **One**, in submission order. The others wait in `queued` | Matches "one analysis at a time" and keeps slot use predictable |
| How long jobs are kept | In memory, for the life of the service process. After a restart, old `job_id`s give `NOT_FOUND` | Nothing in the contracts needs them longer |
| `job_id` | A random UUID | CT-1 defines no job identifier |
| Batch item fields | `item_key` plus the `/v1/generate` fields `messages`, `constraint` and `sampling` | Each item runs exactly like one generate call. `item_key` is Java's own key, echoed back |
| The job's own timeout (CT-3 §3.4) | `item_timeout_s`, per item, defaulting to the service's 120 s | |
| Batch item and a busy slot | The item **waits** for a slot. Synchronous calls still get `BUSY` at once | A batch must never exceed the slots, and must not fail just because `EpisodeRunner` was using one |
| Result pages | `offset` and `limit` (1 to 1000, default 100), items in submission order, `next_offset` null on the last page | |
| `model_verify` input | `model_id`, `model_path`, the registry `model_sha256`, and the runtime profile (`slots`, `ctx_per_slot`, cache types, `gpu_layers`) | The profile is needed for the VRAM estimate |
| SHA-256 mismatch | The job **succeeds** and reports `sha256_matches: false`, with a `MODEL_HASH_MISMATCH` log event | CT-3 asks the result to say "whether it matches the registry" |
| Unreadable file or invalid GGUF | The job fails with `BAD_REQUEST` | |
| Readiness smoke | Checks `attached`, `ready`, `settings` and `reply`. It needs the model attached and uses one slot | |
| `/result` of a failed or cancelled job other than `generate_batch` | `BAD_REQUEST`: there is no result, so see the job's `error` | |

## Analysis job (CT-3 §3.4, CT-5 §5.1)

**Input:** `kind` (`calibration` or `main`), `roster` (the primary model IDs, each once) and, for `main`, `tau_analysis_id`. **Result:** `analysis_id` and `manifest`, the content of `analysis_manifest.json`. The tables are in `data/analysis/<analysis_id>/`.

- **Subprocess:** the service runs `python -m hp_analysis`, which reads `parquet/` and `freeze/MANIFEST.json` and writes `analysis/` in the service's data directory. No model needs to be attached.
- **Fixed values:** the seed, the bootstrap draws, the headline m and the folders are not request fields. Sending one is `BAD_REQUEST`.
- **Frozen data:** the manifest says `dataset_frozen: true` when `freeze/MANIFEST.json` in the data directory lists the same SHA-256 for both Parquet files (CT-5 §5.1).
- **Refused analysis:** the job fails with `ANL_INPUT_INVALID` or `ANL_TAU_NOT_LOCKED`. These are CT-5 codes, not API codes, so they appear only in a job's `error`. Each input finding is a `log` event, up to 100, then a count of the rest.
- **Crash:** the job fails with `INTERNAL_ERROR`. The details go to the service log only.
- **Cancel, or the service stopping:** the subprocess is stopped first, then its folder is removed, even if it had just been renamed. A cancelled job never leaves a directory.
- **Service killed without a shutdown:** the subprocess may finish on its own. Its directory is then complete, but no job reports it.

## Batch rules (CT-3 §3.4, CT-4 §4.3)

- **Slots:** never more items in flight than the attached server has slots.
- **One failed item:** a timeout, context overflow or rejected constraint is reported as `failed` with its error code. The job continues.
- **Unreachable server:** `SERVER_UNREACHABLE` ends the job as `failed`, with that code, as a synchronous call would return. A model change mid-batch (`ATTACH_MISMATCH`) does the same.
- **Partial results:** a failed or cancelled batch keeps the items attempted before it ended. `reported_items` says how many.
- **No caching, no retries:** Java checks its cache first and submits only misses (CT-3 derived 6.6).

## Tests

| Run | Result |
|---|---|
| `tests/test_ct3_jobs.py` against the fake server | 19 passed, five runs in a row |
| `tests/test_ct3_analysis_job.py`, 11 tests with the real subprocess on the synthetic data | Passed. Removing the kill or the clean-up on purpose makes the cancel test fail |
| Real server, `laptop_6gb` | A 6-item batch never used more than 2 slots. `model_verify` on the real file matched the registry and passed readiness. 20 real-server tests passed, two runs in a row |
| Real server, `cpu_smoke` | 19 passed, 1 skipped |

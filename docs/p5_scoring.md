# P5 Scoring Record (R0-Z7)

**Date:** 2026-12-21. **Run by:** Zeeshan. **Status:** `/v1/score` is built and tested. **P5 is kept provisionally** (decided 2027-01-02, [DECISIONS.md](DECISIONS.md)): T2 and T4 have not been run.

`/v1/score` returns the probability, as a log-probability, that the model would write the gold call one token at a time. Probe P5 uses it. CT-3 §3.3 keeps P5 only if `P5ScoringTest` passes the five checks T1 to T5 of the Master Specification. The Master Specification is not in the repository, and the contracts describe only T1, T3 and T5:

| Check | What the contracts say | Result on build `b13368` |
|---|---|---|
| T1 | Exactly one value per token. A missing value is an error, never null | **Met**, except for text containing a character split across tokens: that returns `INTERNAL_ERROR` (see below) |
| T2 | Not described in the contracts | Not run |
| T3 | Repeats across slots agree within a tolerance ε (CT3-OP-4) | Identical when requests run one at a time, on either slot. Up to 0.34 apart per token when two identical requests run together. ε = 0, with requests one at a time |
| T4 | Not described in the contracts | Not run |
| T5 | Values are unconstrained | **Met** |

**To finish R0-Z7** the exact wording of T1 to T5 is needed. The available PDF of the Master Specification stops at §2.5. If T2 or T4 fails, P5 is cut before data collection.

## How scoring works

Test setup: the same as [week2_smoke.md](week2_smoke.md) (`laptop_6gb`, Qwen2.5-0.5B, `--no-cache-prompt`).

1. Python asks `llama-server` to split `target_text` into tokens. The text is treated as plain text, so a string such as `<|im_end|>` is not turned into a control token.
2. Python sends the messages with a grammar listing exactly those token IDs. The model is forced to produce the target, token by token.
3. With each token the server reports the model's own probability of that token, before any sampling setting or grammar is applied.

There is one upstream call per score, and Python checks that every token came back once, in order, with a value.

## Evidence

**T5, unconstrained.** We forced a first token that the model would not choose. Its value was exactly the same as the model's free probability for it (−8.4776), and the list of the model's top choices did not change. Temperature 0 and 1.0 gave the same values. An automatic test checks this.

**Comparison with one call per token.** Sending the prompt plus the first *i* target tokens, one call per position, gave the same first value and differences of 0.00003 to 0.015 at later positions. This is rounding from processing tokens in a different batch shape, the same effect as in T3.

**T3, repeats** (one 16-token gold call):

| How the repeats ran | Distinct results | Largest difference per token | Difference in the sum |
|---|---|---|---|
| 8 one at a time | 1 | 0 | 0 |
| Pinned to slot 0, then to slot 1 | 1 | 0 | 0 |
| 8 as four parallel pairs | 2 | 0.337 | 0.633 |
| 4 beside a long generation on the other slot | 1 | 0 | 0 |

The variation comes from requests being processed together, not from the slot.

**The KV cache type matters.** The sum for the same gold call was −18.95 with `q8_0`, −16.80 with `f16`, and −16.71 with `f16` without flash attention. Cache types are already part of `comparability_key`, so values from different profiles are never compared directly.

## Limits

- **Characters split across tokens.** Some characters, such as rare emoji, are tokenised as several byte pieces. The server joins those pieces before reporting values, so their values are lost and Python returns `INTERNAL_ERROR`. Gold calls written in plain ASCII JSON are not affected. A test checks this.
- **Context.** If the prompt and the target together do not fit in `ctx_per_slot`, Python returns `CONTEXT_OVERFLOW`.
- **Timeout.** The service's generation timeout applies (provisional: 120 s). When it fires, the server stops and the slot is freed. A test checks this.

## Decisions (taken 2027-01-02)

- **1:** still missing, see above.
- **2:** ε = 0. P5 requests run one at a time.
- **3:** world data and gold calls are ASCII only.
- **4: no**, against the recommendation below. No P5 request is ever repeated, resume skips stored rows, and the cache identity has no field for `target_text`.
- **5:** kept provisionally.

The original questions:

| # | Decision | Recommendation | Who |
|---|---|---|---|
| 1 | Definitions of T2 and T4, and the exact wording of T1, T3 and T5 | Copy them from the Master Specification into this file | Zeeshan |
| 2 | ε for T3 (CT3-OP-4) | Send P5 requests one at a time, and set ε to 0. If they must run in parallel, ε must be at least 0.34 per token for this model | Namrata, Zeeshan |
| 3 | Gold calls must not contain characters split across tokens | Keep world data in ASCII, or accept that such items return `INTERNAL_ERROR` | Nikhil, Namrata |
| 4 | Cache score results? (CT4-OP-3) | Yes: one call at a time gives identical results | Sachin, Namrata |
| 5 | Keep or cut P5 | Decide after T1 to T5 are run, by IC-0 | Zeeshan |

## Run the tests

The `/v1/score` tests are in [test_real_server.py](../python/tests/test_real_server.py), with the other real-server tests. They are skipped unless `HP_REAL_LLAMA_SERVER` and `HP_REAL_MODEL` are set ([week2_smoke.md](week2_smoke.md) shows how).

| Run | Result |
|---|---|
| `laptop_6gb` on the GPU | 16 passed, three runs in a row |
| `cpu_smoke` | 15 passed, 1 skipped |

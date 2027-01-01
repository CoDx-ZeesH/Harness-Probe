# Decision Log

**Decided on:** 2027-01-02. **Decided by:** Zeeshan, for every owner.

This page holds the decision for every item that was open in the contracts, the register, the implementation plans and [Zeeshan/NEEDS_APPROVAL.md](Zeeshan/NEEDS_APPROVAL.md). The contracts carry the same decisions where the rules are used. If this page and a contract disagree, the contract is right.

**How these were decided.** No teammate is available to review, so Zeeshan took the decisions that belonged to other owners too. No teammate has confirmed or reviewed any of them. A teammate who disagrees can raise a change request (CT-1 §16.2).

| Status | Meaning |
|---|---|
| **Final** | Implement it |
| **Rule fixed** | The rule is final. The value comes from a measurement that has not been made, and the "Value" note says when |
| **Provisional** | Use it now. The note says what would change it |

## What still needs a measurement or a document

These cannot be settled by deciding. Nothing was invented for them.

| Item | What is missing | Until then |
|---|---|---|
| `max_tokens` (OD-4) | Week-6 benchmark | `null`, so no collection run can start |
| Timeouts (CT3-OP-1) | Week-6 benchmark | 120 s per generation, 60 s for attach |
| Final roster (OD-2, CT5-OP-5) | Week-6 benchmark, `GrammarLiveTest`, Gate G1 | The provisional 6 + 2 below |
| `json_schema` or GBNF per model (CT2-OP-2) | `GrammarLiveTest` per model | `json_schema` |
| VRAM overhead and tolerance | Week-6 benchmark | 43 MiB, no tolerance claimed |
| P5 checks T2 and T4 | Their wording, in Master Specification §11. The available PDF stops at §2.5 | P5 is kept provisionally |
| P1–P6 scoring equations | The same missing §11, to compare with the definitions in CT-4 §4.1 | The CT-4 definitions apply |

## Running the model

| ID | Decision | Why | Status |
|---|---|---|---|
| CT-1 OD-5 | Pin `llama.cpp` build `b13368`. `llama_cpp.lock` needs no more fields | It passed the real-server tests. Archive checksums are in [week2_smoke.md](week2_smoke.md) | Final |
| Fixed launch arguments | Every launch, on every machine, uses `--no-cache-prompt --min-p 0 --chat-template-kwargs {"date_string":"26 Jul 2024"}` | With the prompt cache on, a reply depends on earlier requests. The server's own `min_p` is 0.05. Llama 3.2 otherwise writes today's date into every prompt ([models_record.md](models_record.md)) | Final |
| CT3-OP-2 | `cache_type_k`, `cache_type_v`, `flash_attn` and `gpu_layers` are accepted as Java declares them and listed in `unverified_settings`. `CT3-T06` covers only the settings the server reports. The fixed launch arguments are not checked at attach either, so Java's launcher test must check them | The server does not report them | Final |
| Parallel requests | Small reply changes between parallel requests are accepted. EXP-6 measures them | One slot would avoid them but is much slower | Final |
| CT3-OP-3 | The context limit counts prompt tokens only. The largest accepted prompt is `ctx_per_slot − 1` tokens | Measured on `b13368` | Final |
| Reply cut by the context | `finish_reason = length`, scored as a format failure (R5), not `context_overflow` | R5 already covers a cut reply, and it applies equally to A and B | Final |
| CT-1 OD-4 | `max_tokens` = the 99th percentile of completion tokens over replies that ended with `stop`, times 1.25, rounded up to a multiple of 64, at most 512. Take the largest value over the roster candidates, each run on the EXP-1 tasks with a limit of 512 | One value must serve every model, and it must leave room for eight calls in 4,096 tokens | Rule fixed. Value: Week 6 |
| CT3-OP-1 | Generation timeout = the larger of 120 s and twice the slowest full-length generation. Attach wait = the larger of 60 s and twice the slowest load. A batch item uses the generation timeout. An `analysis` job has none, because it can be cancelled | Slow machines must not be counted as failures | Rule fixed. Value: Week 6 |
| VRAM estimate | The overhead is the largest measured gap between real use and the estimate. A model fits if estimate + overhead is at most 90% of the card's memory | Leaves room for the desktop on a laptop | Rule fixed. Value: Week 6 |

## Models

| ID | Decision | Why | Status |
|---|---|---|---|
| Thinking models | `qwen3_0_6b`, `qwen3_1_7b` and `qwen3_4b` are removed from the candidate list | Tested on Qwen3 0.6B. With thinking on, the unconstrained arm thinks and the constrained arm does not, which would bias the Decoding comparison. With thinking off, every `json_schema` request fails with HTTP 400 on `b13368` | Final for `b13368` |
| `smollm3_3b` | Removed from the candidate list | It thinks by default, and its template writes today's date with no way to fix it | Final for `b13368` |
| New candidates | `smollm2_1_7b` and `qwen2_5_1_5b` are added | Only six usable candidates were left and the roster needs eight. Both are non-thinking, and they keep `smollm` and a small `qwen`. Both are one generation older than the original "newer generation" choice. This was not an exhaustive search | Final |
| CT-1 OD-2, CT5-OP-5 | Primary: `qwen3_4b_instruct_2507`, `llama3_2_1b`, `llama3_2_3b`, `gemma3_1b`, `gemma3_4b`, `phi4_mini`. Reserve, in order: `smollm2_1_7b`, `qwen2_5_1_5b`. A primary that fails `GrammarLiveTest` with both constraint kinds, does not fit `laptop_6gb`, or fails Gate G1 is replaced by the next reserve. At least 4 lineages must remain. `models.yaml` keeps `role: candidate` until the lock | Four lineages among the primaries, five in all | Provisional until Week 9 |
| `param_b` | The size in the published model name | Simple and the same for everyone | Final |
| CT2-OP-1 | `supports_system_role` comes from the `model_verify` result | CT-3 §3.4 | Final |
| Templates that fold the system text | They count as `supports_system_role = true` (Gemma 3) | This is how `llama.cpp` decides, and folding twice would change the prompt | Final |
| CT2-OP-2, CT3-OP-6 | The constraint kind and `supports_system_role` are written to the run manifest and the run's configuration record. Start with `json_schema`; a model that fails `GrammarLiveTest` uses GBNF everywhere | CT-4 derived 6.7 | Rule fixed. Value: Week 6 |

## Prompts and worlds

| ID | Decision | Why | Status |
|---|---|---|---|
| CT-1 OD-6, CT2-OP-7 | Seven components: `system_prompt`, `format_rules`, `schema_b_syntax`, `parse_error_message`, `role_fold_separator`, `tool_result_wrapper` (contains `{observation}`) and `parse_error_wrapper` (contains `{message}`). Task text is sent without a wrapper | These are all the texts CT-2 §6.6 says the harness adds | Final. The texts still have to be written (R1-N2) |
| CT2-OP-3 | Each S4 world has 10 templates × 5 instances = 50 tasks: 3 templates of tier 1, 4 of tier 2 and 3 of tier 3, and 6 to 8 tools | The same shape as the `eval` split of a core world | Final |
| CT2-OP-4 | `steps_on_gold_prefix` as defined in CT-4 derived 6.3 | Already derived | Final |
| CT2-OP-5 | Raw and parsed replies are stored in `episode_turns` | CT-4 C4-D-3 | Final |
| Text in worlds | World data and gold calls use ASCII only | A character split across tokens cannot be scored by P5 | Final |

## Probes

The full definitions are in CT-4 §4.1, "Probe item definitions".

| ID | Decision | Why | Status |
|---|---|---|---|
| CT4-OP-2, blocker B7 | `metric_name` values `exact`, `repair`, `schema`, `suppress`, `logprob` and `fix`, each with a scoring rule. Q is the plain mean of the item values | Built from the family descriptions in CT-4 §4.1 and from "higher is always better" | Provisional until compared with Master Specification §11 |
| CT5-OP-1 | The P5 value is the mean log-probability per target token. The feature is `f_p5_logprob_gap` | A mean does not favour short calls. The name follows the other features | Final, as above for the value |
| Keep or cut P5 | Keep. T1, T3 and T5 are met. T2 and T4 were **not run**. If either fails, P5 is cut before data collection | Cutting before collection is a compatible change; adding P5 back afterwards is a breaking one | Provisional |
| CT3-OP-4 | ε = 0. P5 requests run one at a time, with no other request on the server | Measured: identical one at a time, up to 0.337 apart per token in parallel | Final |
| CT4-OP-3 | `/v1/score` results are not cached. `from_cache` is always `false` for P5 | No P5 request is ever repeated, resume already skips stored rows, and the frozen cache identity has no field for `target_text` | Final |
| Prefix choice and m-subsets | By task index, and by SHA-256 order within each kind (CT-4 §4.1) | Java and Python can both compute it, with no shared random generator | Final |
| Headline m (Z-3) | The largest m in {10, 20, 30, 45, 60} whose mean ρ over the units is at most 0.20, using each mechanism's full feature set. If none qualifies, use 10 and report that the cost gate failed. Until it is locked, 60 | More prefixes give steadier features, within the cost limit | Rule fixed. Value: Week 13 |

## Experiments, runs and data

| ID | Decision | Why | Status |
|---|---|---|---|
| CT-1 OD-7, CT5-OP-4 | The `depends_on` edges and the gate registry in CT-1 §10.4 | Built from CT-1 §10.2 | Final |
| CT5-OP-3 | New exit code 6, "Incomplete": the run ended `PAUSED` or `CANCELLED`. It comes last in the order: 2, 4, 3, 5, 6 | The work is not finished, so 0 is wrong, and it is not an infrastructure failure | Final |
| CT-1 OD-3, CT4-OP-5, CT3-OP-7 | All rows of one model are collected on one machine. Merging one model across machines needs a passing consistency record (CT-4 §4.5) | One machine per model avoids the problem | Final |
| Frozen data | An analysis also reads `data/freeze/MANIFEST.json`. The data is frozen when that file exists and lists the same SHA-256 for every file the analysis reads | CT-4 writes the manifest there, and the analysis had no way to see it | Final, built |
| Wrong or extra columns | Python reports them as `ANL_INPUT_INVALID`. CT-4 gets no new code | Java writes the schema, so this can only be a defect | Final |
| Timestamps | Any precision, if UTC and whole milliseconds | DuckDB writes microseconds | Final |
| Export manifest fields | The names in `contracts/fixtures/ct4/synthetic/manifest.json`. The freeze manifest uses the same names | One format for both | Final |
| CT3-OP-5 | Job events are replayed from `Last-Event-ID` while the job exists | CT-5 derived 7.10, built | Final |
| Jobs | The job states, the one-at-a-time rule and the other choices in [jobs_record.md](jobs_record.md) | Built and tested | Final |
| `BUSY`, empty tokens on `error`, empty grammar | `BUSY` comes from Python's own count. Token counts are empty when `finish_reason` is `error`. An empty grammar is `BAD_REQUEST` | Built and tested | Final |
| Hashing details | The golden vectors are agreed as they are: lowercase hex, decimals with more than six digits rejected, `null` different from `{}` | Java and Python both pass them | Final |

## Analysis

| ID | Decision | Why | Status |
|---|---|---|---|
| CT-1 OD-10 | The interaction is in `interactions.parquet` only, with the formula of CT-5 derived 7.1 | `mechanism` has three values | Final |
| CT4-OP-4 | QA agreement is each rater against the oracle, at least 0.95 (CT-5 derived 7.3). The raters are Zeeshan and Sachin for all four core worlds. A rater who writes any part of a core world cannot rate it and must be replaced | Neither owns a core world. **This needs two people; it cannot be done by a program** | Final |
| CT5-OP-2 | For an S4 unit, each feature is the plain mean of that model and mechanism's four core-world features. S4 results are descriptive: intervals resample models, and no hypothesis is tested | The features are the same for both S4 worlds, so there are only 18 different inputs, from 6 models | Final |
| CT5-OP-6 | Tab 6 serves one artifact per mechanism, trained on all core units with features at m = 20. Choose M1 or M2, whichever has the lower mean regret under S2 with the locked τ on all units; M1 on a tie | The demo runs 20 prefixes. M3 is joint, so it does not fit a per-mechanism request | Final |
| CT5-OP-7 | `power_sim.py` writes `data/analysis/<analysis_id>/` like any analysis: `power.parquet`, `power_summary.json` and the manifest with `kind: power` | Reuses the atomic writer | Final |
| Statistics for `prereg.md` | P90 and the 95% interval use linear interpolation. Each unit has its own random stream from 20261102 and its `unit_id`. `label_reliable` needs the interval strictly on one side of τ. The defaults in `IMPLEMENTATION_ZEESHAN.md` C5 are accepted | Built, except C5 | Final |
| Analysis job | Input and result as built: [jobs_record.md](jobs_record.md), [analysis_record.md](analysis_record.md) | Built and tested | Final |

## Derived rules

All are confirmed as written: CT-2 D1–D5, CT-3 6.1–6.8, CT-4 6.1–6.7 and CT-5 7.1–7.10. One rule gets a clarification: under CT-5 7.7, `QUEUED` waits only for a dependency that is already queued or running. If a dependency has no such run and has never passed, `hp run` refuses to start (CT-1 §10.1).

## Reviews

The contracts ask for a review by a second team member. Nobody is available to give one. Until that changes, a change can be merged when Zeeshan approves it, every check passes, and contract changes are listed on this page. Such a change is recorded as **not reviewed**. PRs #1 to #11 were merged this way.

## Not decided here

- **The canonical text of a call and the parser details** (CT-2 §11). These are still set by the code that implements them, and frozen with its tests.
- **The prompt texts, the world files and the experiment files.** The decisions above fix their shape, not their content.

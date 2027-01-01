# Decisions That Needed Approval

**Last updated:** 2027-01-02

**All 32 items were settled on 2027-01-02 by Zeeshan**, for every person named in the "Who" column. No teammate reviewed or confirmed them. The reasons, and the decisions on the contracts' own open items, are in [DECISIONS.md](../DECISIONS.md).

Item 11 still needs a document we do not have. Items 17, 22 and 31 still need a measurement.

| # | What | Who | Before | Status |
|---|---|---|---|---|
| 1 | Review of PR #1, which was merged without a teammate's review | Sachin | Week-3 freeze | **Closed, not reviewed.** No teammate can review. The rule for this is in CT-1 §16.2 |
| 2 | Hashing details: the `provisional` entries in [golden_vectors.json](../../contracts/fixtures/ct1/golden_vectors.json), especially those marked PROPOSAL | Sachin | The Java hashing is written | **Accepted** as written |
| 3 | `BUSY` and the busy-slot count come from Python's own count | Sachin | Week-3 freeze | **Accepted** |
| 4 | Token counts are empty when `finish_reason` is `error` | Sachin | Week-3 freeze | **Accepted** |
| 5 | Settings the server does not report are accepted as Java declared them | Sachin | Week-3 freeze | **Accepted.** `CT3-T06` reworded |
| 6 | An empty grammar is rejected with `BAD_REQUEST` | Sachin | Week-3 freeze | **Accepted** |
| 7 | Pin `llama.cpp` build `b13368` | Whole team | Any data collection | **Accepted** |
| 8 | Start the server with `--no-cache-prompt` and `--min-p 0` | Sachin | Any data collection | **Accepted**, plus a fixed date for Llama 3.2 (CT-1 §12.4) |
| 9 | Accept that parallel requests can change replies slightly | Whole team | Any data collection | **Accepted.** EXP-6 measures it |
| 10 | How to score a reply cut off by the context limit | Nikhil | Week-3 freeze | **Decided:** a format failure (`length`, R5) |
| 11 | Exact wording of P5 checks T1 to T5, from the Master Specification | Zeeshan | IC-0 (end of Week 2) | **Still missing.** The available PDF stops at §2.5. T2 and T4 have not been run |
| 12 | Tolerance ε for P5 check T3, and whether P5 requests run one at a time | Namrata | IC-0 | **Decided:** ε = 0, one request at a time |
| 13 | Gold calls avoid characters that are split across tokens | Nikhil, Namrata | Week-3 freeze | **Decided:** ASCII only in world data |
| 14 | Whether score results are cached (CT4-OP-3) | Sachin, Namrata | Week 5 | **Decided:** not cached |
| 15 | Keep or cut P5 | Zeeshan | IC-0 | **Kept provisionally.** Cut before collection if T2 or T4 fails |
| 16 | A template that folds the system text into the user turn by itself counts as `supports_system_role = true`, as llama.cpp decides | Nikhil | Week-3 freeze | **Accepted** |
| 17 | VRAM overhead and the accepted tolerance, measured per candidate model | Zeeshan | Week 6 | **Rule fixed.** Largest measured gap, and at most 90% of the card. Values in Week 6 |
| 18 | Job states `queued`, `running`, `succeeded`, `failed`, `cancelled` (CT-3 derived 6.7) | Sachin, Zeeshan | Week-3 freeze | **Accepted** |
| 19 | Job choices left to the implementer: one job at a time, jobs kept in memory only, batch item fields, `model_verify` input, a SHA-256 mismatch reported instead of failing the job | Sachin, Namrata | Week 5 (handoff H10) | **Accepted** |
| 20 | Four candidates think by default (Qwen3 0.6 B, 1.7 B, 4 B and SmolLM3). CT-3 has no field to turn thinking off. Options: keep only non-thinking models, turn it off with a `llama-server` launch flag, or add a CT-3 field (a contract change) | Whole team | Week-6 benchmark | **Decided:** the thinking models are removed. Turning thinking off breaks `json_schema` on `b13368` |
| 21 | SmolLM3's template puts today's date in every prompt, so the same messages give a different prompt on a different day. Keep it, fix the date, or drop the model | Whole team | Week-6 benchmark | **Decided:** SmolLM3 removed. Llama 3.2 has the same problem, which this item had missed; a launch argument fixes it |
| 22 | Candidate list in `models.yaml` (10 models, 5 lineages, all Q4_K_M), and `param_b` taken from the size in each model's name. Check against any list in the Master Specification | Sachin, Namrata | Week-6 benchmark | **Changed:** 8 candidates, as a provisional 6 + 2 roster. `param_b` rule accepted. Not compared with the Master Specification |
| 23 | CT-4 has no code for an unexpected column or a column of the wrong type. The Python checks report both as `ANL_INPUT_INVALID`. A CT-4 code could be added | Sachin | Week-3 freeze | **Decided:** no new code |
| 24 | A Parquet timestamp is accepted at any precision if it is UTC and its values are whole milliseconds, so DuckDB's microsecond timestamps pass | Sachin | Handoff H12 (Week 6) | **Accepted** |
| 25 | Field names of the export `manifest.json` (CT-4 §4.5 leaves them to the implementer), as proposed in `contracts/fixtures/ct4/synthetic/manifest.json` | Sachin | Handoff H12 (Week 6) | **Accepted**, also for the freeze manifest |
| 26 | τ's P90 uses linear interpolation. To be written into `prereg.md` | Zeeshan, Namrata | Week 8 (Z-2) | **Accepted** for `prereg.md` |
| 27 | Analysis configuration (CT-3 leaves the `analysis` job input open): `kind`, `roster`, `dataset_location`, `analysis_root`, `tau_analysis_id`, `seed`, `bootstrap_draws`, `headline_m`, `splits`. Java passes the primary roster. A calibration analysis locks τ; a main analysis names it | Sachin, Namrata | Week 5 (handoff H10) | **Accepted** |
| 28 | How an analysis knows its data is frozen. CT-4 §4.5 writes `data/freeze/MANIFEST.json`, but CT-3 §3.4 lets the analysis read only `data/parquet/`. The code looks for `MANIFEST.json` beside the Parquet files, so today a job always records `dataset_frozen: false`. Options: the analysis also reads `data/freeze/MANIFEST.json` and compares its checksums with `data/parquet/`, or `hp freeze` also puts a copy beside the data | Sachin | Week 23 freeze | **Decided and built:** the analysis also reads `data/freeze/MANIFEST.json` |
| 29 | Until CT4-OP-2 and CT5-OP-1 close: Q is the mean item value, and the P5 feature is not written (`p5_available: false`) | Namrata | Week 4 | **Decided and built:** Q is the plain mean; the P5 feature is `f_p5_logprob_gap` |
| 30 | Bootstrap details: percentile interval with linear interpolation, a random stream per unit seeded from 20261102 and the `unit_id`, `label_reliable` strictly above or below τ. To be written into `prereg.md` | Zeeshan, Namrata | Week 8 (Z-2) | **Accepted** for `prereg.md` |
| 31 | `headline_m` is 60 (every prefix) until EXP-9 locks it and defines the prefix subsets | Zeeshan, Namrata | Week 13 | **Decided:** rule in CT-5 §5.1, subsets in CT-4 §4.1. The value is locked in Week 13 |
| 32 | The `analysis` job: input `kind`, `roster`, `tau_analysis_id`; result `analysis_id` and the manifest. A refused analysis puts the CT-5 code (`ANL_INPUT_INVALID`, `ANL_TAU_NOT_LOCKED`) in the job's `error`, next to the 11 API codes of CT-3. At most 100 findings are listed | Sachin, Namrata | Week 5 (handoff H10) | **Accepted** |

The measurements behind items 5 to 10 are in [week2_smoke.md](../week2_smoke.md), those behind items 11 to 15 in [p5_scoring.md](../p5_scoring.md), those behind items 16 and 17 in [llmops_record.md](../llmops_record.md), those behind items 18, 19 and 32 in [jobs_record.md](../jobs_record.md), those behind items 20 to 22 in [models_record.md](../models_record.md), those behind items 23 to 26 in [synthetic_record.md](../synthetic_record.md), and those behind items 27 to 31 in [analysis_record.md](../analysis_record.md). Gemma 3 is a real case of item 16.

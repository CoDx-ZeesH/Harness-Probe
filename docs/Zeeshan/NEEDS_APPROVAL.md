# Decisions That Need Approval

**Last updated:** 2027-01-02

Work continues while these are open, but each one must be agreed before its deadline. When one is settled, write the decision and the date in the Status column.

| # | What | Who | Before | Status |
|---|---|---|---|---|
| 1 | Review of PR #1, which was merged without a teammate's review | Sachin | Week-3 freeze | Open |
| 2 | Hashing details: the `provisional` entries in [golden_vectors.json](../../contracts/fixtures/ct1/golden_vectors.json), especially those marked PROPOSAL | Sachin | The Java hashing is written | Open |
| 3 | `BUSY` and the busy-slot count come from Python's own count | Sachin | Week-3 freeze | Open |
| 4 | Token counts are empty when `finish_reason` is `error` | Sachin | Week-3 freeze | Open |
| 5 | Settings the server does not report are accepted as Java declared them | Sachin | Week-3 freeze | Open |
| 6 | An empty grammar is rejected with `BAD_REQUEST` | Sachin | Week-3 freeze | Open |
| 7 | Pin `llama.cpp` build `b13368` | Whole team | Any data collection | Open |
| 8 | Start the server with `--no-cache-prompt` and `--min-p 0` | Sachin | Any data collection | Open |
| 9 | Accept that parallel requests can change replies slightly | Whole team | Any data collection | Open |
| 10 | How to score a reply cut off by the context limit | Nikhil | Week-3 freeze | Open |
| 11 | Exact wording of P5 checks T1 to T5, from the Master Specification | Zeeshan | IC-0 (end of Week 2) | Open |
| 12 | Tolerance ε for P5 check T3, and whether P5 requests run one at a time | Namrata | IC-0 | Open |
| 13 | Gold calls avoid characters that are split across tokens | Nikhil, Namrata | Week-3 freeze | Open |
| 14 | Whether score results are cached (CT4-OP-3) | Sachin, Namrata | Week 5 | Open |
| 15 | Keep or cut P5 | Zeeshan | IC-0 | Open |
| 16 | A template that folds the system text into the user turn by itself counts as `supports_system_role = true`, as llama.cpp decides | Nikhil | Week-3 freeze | Open |
| 17 | VRAM overhead and the accepted tolerance, measured per candidate model | Zeeshan | Week 6 | Open |
| 18 | Job states `queued`, `running`, `succeeded`, `failed`, `cancelled` (CT-3 derived 6.7) | Sachin, Zeeshan | Week-3 freeze | Open |
| 19 | Job choices left to the implementer: one job at a time, jobs kept in memory only, batch item fields, `model_verify` input, a SHA-256 mismatch reported instead of failing the job | Sachin, Namrata | Week 5 (handoff H10) | Open |
| 20 | Four candidates think by default (Qwen3 0.6 B, 1.7 B, 4 B and SmolLM3). CT-3 has no field to turn thinking off. Options: keep only non-thinking models, turn it off with a `llama-server` launch flag, or add a CT-3 field (a contract change) | Whole team | Week-6 benchmark | Open |
| 21 | SmolLM3's template puts today's date in every prompt, so the same messages give a different prompt on a different day. Keep it, fix the date, or drop the model | Whole team | Week-6 benchmark | Open |
| 22 | Candidate list in `models.yaml` (10 models, 5 lineages, all Q4_K_M), and `param_b` taken from the size in each model's name. Check against any list in the Master Specification | Sachin, Namrata | Week-6 benchmark | Open |
| 23 | CT-4 has no code for an unexpected column or a column of the wrong type. The Python checks report both as `ANL_INPUT_INVALID`. A CT-4 code could be added | Sachin | Week-3 freeze | Open |
| 24 | A Parquet timestamp is accepted at any precision if it is UTC and its values are whole milliseconds, so DuckDB's microsecond timestamps pass | Sachin | Handoff H12 (Week 6) | Open |
| 25 | Field names of the export `manifest.json` (CT-4 §4.5 leaves them to the implementer), as proposed in `contracts/fixtures/ct4/synthetic/manifest.json` | Sachin | Handoff H12 (Week 6) | Open |
| 26 | τ's P90 uses linear interpolation. To be written into `prereg.md` | Zeeshan, Namrata | Week 8 (Z-2) | Open |
| 27 | Analysis configuration (CT-3 leaves the `analysis` job input open): `kind`, `roster`, `dataset_location`, `analysis_root`, `tau_analysis_id`, `seed`, `bootstrap_draws`, `headline_m`, `splits`. Java passes the primary roster. A calibration analysis locks τ; a main analysis names it | Sachin, Namrata | Week 5 (handoff H10) | Open |
| 28 | How an analysis knows its data is frozen. CT-4 §4.5 writes `data/freeze/MANIFEST.json`, but CT-3 §3.4 lets the analysis read only `data/parquet/`. The code looks for `MANIFEST.json` beside the Parquet files, so today a job always records `dataset_frozen: false`. Options: the analysis also reads `data/freeze/MANIFEST.json` and compares its checksums with `data/parquet/`, or `hp freeze` also puts a copy beside the data | Sachin | Week 23 freeze | Open |
| 29 | Until CT4-OP-2 and CT5-OP-1 close: Q is the mean item value, and the P5 feature is not written (`p5_available: false`) | Namrata | Week 4 | Open |
| 30 | Bootstrap details: percentile interval with linear interpolation, a random stream per unit seeded from 20261102 and the `unit_id`, `label_reliable` strictly above or below τ. To be written into `prereg.md` | Zeeshan, Namrata | Week 8 (Z-2) | Open |
| 31 | `headline_m` is 60 (every prefix) until EXP-9 locks it and defines the prefix subsets | Zeeshan, Namrata | Week 13 | Open |
| 32 | The `analysis` job: input `kind`, `roster`, `tau_analysis_id`; result `analysis_id` and the manifest. A refused analysis puts the CT-5 code (`ANL_INPUT_INVALID`, `ANL_TAU_NOT_LOCKED`) in the job's `error`, next to the 11 API codes of CT-3. At most 100 findings are listed | Sachin, Namrata | Week 5 (handoff H10) | Open |

The measurements behind items 5 to 10 are in [week2_smoke.md](../week2_smoke.md), those behind items 11 to 15 in [p5_scoring.md](../p5_scoring.md), those behind items 16 and 17 in [llmops_record.md](../llmops_record.md), those behind items 18, 19 and 32 in [jobs_record.md](../jobs_record.md), those behind items 20 to 22 in [models_record.md](../models_record.md), those behind items 23 to 26 in [synthetic_record.md](../synthetic_record.md), and those behind items 27 to 31 in [analysis_record.md](../analysis_record.md). Gemma 3 is a real case of item 16.

# Analysis Skeleton Record (R2-Z3)

**Date:** 2026-12-24. **Built by:** Zeeshan. **Status:** built and tested on the synthetic data (H12). The Q aggregation and the P5 feature follow the decisions of 2027-01-02 ([DECISIONS.md](DECISIONS.md)). Since 2027-01-02 it also runs as the `analysis` job, see [jobs_record.md](jobs_record.md).

The analysis reads the Parquet exports, checks them, and computes the noise floor τ, the effect Δ of every unit, its label and interval. It writes `units.parquet` and `analysis_manifest.json` atomically. The rules are CT-5 §5.1 and the Implementation plan C2 and C3.

## Parts

| Part | File | What it does |
|---|---|---|
| Inputs | `hp_analysis/inputs.py` | Verifies each file's SHA-256 against the manifest before opening it, never opens `episode_turns.parquet`, re-runs the H12 record checks and the invariants. Any finding stops the analysis with `ANL_INPUT_INVALID` and lists every finding |
| Effects | `hp_analysis/effects.py` | τ, Δrepeat, `unit_effect` (Δ, 95% interval, `w`, `sign`, `label_reliable`) and `regret` |
| Features | `hp_analysis/features.py` | Unit features `f_p(u)` and the tokens behind ρ (`probe_tokens`, `rollout_tokens`) |
| Outputs | `hp_analysis/outputs.py` | Writes into `.tmp-<analysis_id>/` and renames to `<analysis_id>/` only when complete |
| Run | `hp_analysis/run.py` | The calibration and main analyses, and the manifest |
| Entry | `hp_analysis/__main__.py` | `python -m hp_analysis <config.json> [<analysis_id>]`. Exits 0, or 4 for an analysis error (CT-5 §5.3) |

## How an analysis runs

1. **Calibration analysis** (`kind: calibration`): for each (roster model, core world) cell, Δrepeat compares the two EXP-2 `H0` replicates, paired by task. τ = max(0.05, P90 of |Δrepeat|). The manifest records τ, which locks it. A missing or incomplete cell stops it with `ANL_INPUT_INVALID`.
2. **Main analysis** (`kind: main`): it names the calibration in `tau_analysis_id` and uses its τ. The analysis stops with `ANL_TAU_NOT_LOCKED` in four cases:
   - the name is missing;
   - no analysis has that ID;
   - that analysis is not a calibration;
   - its roster differs.
3. **Each unit**, a (model, core world, mechanism) triple:
   - **Pairing:** the `H0` and B arms are paired by `task_id` over the `eval` tasks, replicate 0.
   - **Effects:** `s_a = k_a/n`, `s_b = k_b/n`, `delta = (k_b − k_a)/n`. The 95% interval comes from 10,000 paired-task bootstrap draws.
   - **Labels:** `w`, `sign` and `label_reliable` follow CT-5.
4. **Incomplete data** (unfrozen only): a unit whose arms lack paired tasks, or whose features cannot be computed, is excluded and listed in `excluded_units`, and `partial` is `true`. A frozen dataset with an exclusion stops with `ANL_INPUT_INVALID`.
5. **Output:** `units.parquet` has exactly the CT-5 columns, sorted by key. `analysis_manifest.json` has every CT-5 field, including each output's SHA-256 and row count. A calibration writes only its manifest.

## Results on the synthetic data

- **Exact match:** all 72 units match `answers.json` exactly for `n_tasks`, `s_a`, `s_b`, `delta`, `w`, `sign`, `lineage` and `param_b`.
- **Features:** every feature matches, P5 included.
- **Reliable labels:** every one of the 59 units with an expected reliability label agrees.
- **τ:** 0.05, as expected.
- **Speed:** both analyses together take about 2 seconds.

## Choices (settled 2027-01-02)

These are items 27 to 31 in [Zeeshan/NEEDS_APPROVAL.md](Zeeshan/NEEDS_APPROVAL.md):

- **27, the analysis configuration and the τ lock.** CT-3 leaves the `analysis` job input open. The configuration has `kind`, `roster`, `dataset_location`, `freeze_manifest`, `analysis_root`, `tau_analysis_id`, `seed`, `bootstrap_draws`, `headline_m` and `splits`. Java passes the primary roster, because Python never reads `models.yaml` (CT-1 D-4). A calibration analysis locks its τ.
- **28, frozen detection.** The analysis reads `data/freeze/MANIFEST.json` too. The data is frozen when that file exists and lists the same SHA-256 for both Parquet files. Data changed after the freeze is therefore recorded as unfrozen.
- **29, features.** Q is the mean item value. The P5 feature is `f_p5_logprob_gap`; it is null, and `p5_available` is `false`, when the data has no P5 rows. `probe_tokens` counts the request that P1 to P4 share for one prefix and configuration once (CT-4 §4.1).
- **30, bootstrap details** (for `prereg.md`, Z-2):
  - the 95% interval is the 2.5th and 97.5th percentiles with linear interpolation;
  - each unit's random stream is seeded from 20261102 and its `unit_id`, so the result does not depend on unit order;
  - `label_reliable` needs the interval strictly above or strictly below τ.
- **31, headline m.** `headline_m` is 60, every prefix, until the rule in CT-5 §5.1 locks it. The subsets for smaller values are defined in CT-4 §4.1 and will be built with R4-Z4, so they are refused for now.

## Checks

`python/tests/test_ct5_analysis.py` has 23 tests:

- **CT5-T07:** τ, effects, labels and regret against the known answers, plus cases worked by hand.
- **CT5-T08:**
  - a failure mid-write leaves no directory;
  - a stale temporary directory is removed;
  - missing tasks and a missing probe family are excluded and listed;
  - a frozen dataset must be complete.
- **CT5-T09:** every manifest field, and every output and input checksum.
- **CT5-T17:** the same inputs give the same table checksums.
- **CT4-T09:** a broken `episode_turns.parquet` beside the data is never opened, and the code uses no database and no `configs/`.
- **Other checks:** locked τ, an incomplete calibration cell, a checksum mismatch, a record finding, the configuration rules, and the subprocess entry with its exit codes.

Removing the paired-task check on purpose made its test fail.

**Found while testing:** on Windows, a check for `MANIFEST.json` also finds `manifest.json`, because file names there are not case-sensitive. The analysis now compares exact names from the directory listing.

## Not yet done

- **Later tables (R4-Z4):** baselines, predictors, splits, `predictions.parquet`, `evaluations.parquet`, `interactions.parquet`, `cost_ablation.parquet`, the S4 units and `qa_summary.json`.

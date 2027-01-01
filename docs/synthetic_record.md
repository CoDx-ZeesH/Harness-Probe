# Synthetic Data Record (H12, Implementation plan Z-4)

**Date:** 2026-12-24. **Built by:** Zeeshan. **Status:** built and tested. Since 2027-01-02 the metric names and the feature formula follow the item definitions in CT-4 §4.1.

Python analysis needs Parquet data before any real experiment runs. This task builds a generator that writes CT-4-exact files with effects planted in them, plus a file of known answers. The analysis skeleton (R2-Z3) is tested against those answers. Sachin's real exports (handoff H12) must pass the same checks.

## What was built

| Part | File | What it does |
|---|---|---|
| Schema as data | `contracts/fixtures/ct4/schema.json` | The CT-4 tables (§4.1, §4.2, §4.4) as JSON: columns, logical types, nullability, enums, ID formats, keys, probe configurations, derived-row sources. Both languages can load it |
| Record checks | `python/src/hp_analysis/records.py` | Checks a table against the schema and the CT-4 record rules. Reports every failure in one pass, never repairs |
| Generator | `python/src/hp_analysis/synthetic.py` | Writes the dataset, manifest and known answers |
| Fixture | `contracts/fixtures/ct4/synthetic/` | The default dataset (seed 20261102), committed |
| Invalid cases | `contracts/fixtures/ct4/invalid_cases.json` | 23 edits to the valid data, each with the codes it must produce (CT4-T01) |

## The dataset

The complete core design, for 6 synthetic models across 5 lineages and the 4 core worlds:

| Experiment | Rows | Content |
|---|---|---|
| EXP-2 | 960 episodes | 20 `calib` tasks, `H0`, replicates 0 and 1 |
| EXP-3 | 4,800 episodes | 50 `eval` tasks × `H0`, `schema_B`, `parser_B`, `decoding_B` |
| EXP-4 | 1,200 episodes | 50 `eval` tasks × `inter_PB_DB` |
| EXP-5 | 16,560 probe rows | 60 prefixes, P1 to P6: 540 requests per model and world, plus 3 kinds of derived row |

It follows the CT-1 and CT-2 rules exactly:

- `task_seed`, `template_id`, tiers and task numbering follow CT-1 §4.5 and CT-2 §4.4.
- `episode_id` is the canonical hash of the episode key.
- Each world has 20 `early`, 25 `middle` and 15 `completion` prefixes, and every `prefix_id` ends in `p00`.
- Derived rows have zero tokens and point to their source row: P1 and P2 `parser_B` from their own `H0`, and P1 `schema_B` from P3.
- `failure_reason` is null exactly when `success` is true. Abnormal endings have `terminated_properly = false`.
- Files are Zstd Parquet sorted by logical key, with a manifest holding each file's SHA-256 (CT-4 §4.3, §4.5).

## Planted effects

- **Base success:** each (model, world) cell has a success chance between 25% and 75%.
- **Effects:** each unit gets a planted Δ: help (+0.18 to +0.32), neutral (0) or hurt (−0.18 to −0.32).
- **Pairing:** the arms share one random draw per task, so the same task tends to succeed or fail in both arms, as real paired data does.
- **Calibration:** replicate 1 equals replicate 0 with 4% of outcomes flipped. This sets the noise floor τ.
- **Interaction:** `inter_PB_DB` adds the parser and decoding effects plus a planted interaction between −0.10 and +0.10.
- **Probe features:** probe items follow the unit's planted Δ, scaled by `signal`. With `signal = 0` the features carry no information. CT-5 requires that case: no-signal data must not beat the baselines.

In the default dataset, realized Δ correlates with planted Δ at 0.97, and the P1 feature correlates with planted Δ at 0.80. The labels split as 29 help, 22 neutral and 21 hurt.

## Known answers (`answers.json`)

Every value is computed by direct counting over the written rows, independently of the analysis code that R2-Z3 will add:

- **τ:** max(0.05, P90 of |Δrepeat|) over the 24 cells, with linear interpolation for P90. It is 0.05 in the default data. A test also checks a case where P90 is above the floor.
- **Effects and labels:** `s_a`, `s_b`, `delta`, `w`, `sign`, and the regret of choosing A and of choosing B (CT-5 §5.1).
- **Reliable labels:** `label_reliable_expected` is set only where the answer does not depend on how the bootstrap is drawn. It is `true` when Δ is more than 2.6 standard errors from τ, `false` when it is within 1.3, and otherwise null. In the default data 59 units are `true` and 13 are null.
- **Interaction:** `interactions` holds the CT-5 derived rule 7.1 values.
- **Features:** `features` holds the unit features, with Q as the mean item value (CT-4 §4.1). P5 values are mean log-probabilities per token.
- **Not imitated:** in real data P1 to P4 share one reply for the same prefix and configuration. Here each family has its own outcomes and token counts.

All rates and differences are one division of integer counts, so the expected values are exact. A first version subtracted two rates, and τ came out as 0.050000000000000044.

## The record checks

| Check | Code |
|---|---|
| Missing provenance column, or null provenance | `REC_PROVENANCE_MISSING` |
| Missing other column, null in a mandatory column; `failure_reason` and `terminated_properly` rules | `REC_COLUMN_NULL` |
| Value outside its enum | `CFG_UNKNOWN_ENUM` |
| Identifier format wrong; `episode_id` not from its key | `REC_ID_INVALID` |
| Duplicate logical key | `REC_PK_DUPLICATE` |
| `config_id` not used by the family; `state` or `mechanism` disagree | `REC_CONFIG_ID_INVALID` |
| Probe row with an S4 world | `REC_S4_PROBE` |
| Derived row with tokens, a wrong source or no source row | `REC_REFERENCE_MISSING` |
| Mock rows; more than one `comparability_key`, `param_b` or `prompts_sha256` | `REC_MOCK_IN_COLLECTION`, `CMP_KEY_MISMATCH`, `REC_PARAM_B_CONFLICT`, `CMP_PROMPT_MISMATCH` |
| Unexpected column; wrong logical type; timestamp not UTC or not whole milliseconds | `ANL_INPUT_INVALID`, because CT-4 has no code for these (decided 2027-01-02: no new code) |

The checks that need configuration files stay in Java's `hp validate`: non-collectable profiles, completeness and reuse eligibility.

## Tests

`python/tests/test_ct4_synthetic.py` has 38 tests:

- **Fixture:** the committed files have exactly the CT-4 columns and pass every check, the manifest matches the files, and the generator reproduces the committed files byte for byte.
- **Design:** the design counts, with and without P5.
- **Answers:** the answers match the rows and follow the CT-5 rules, with and without signal.
- **Invalid fixtures:** the 23 invalid fixtures each produce exactly their codes.
- **Types:** wrong types, microsecond and naive timestamps, and dictionary-encoded enums are handled.
- **Parity:** the schema's formats and enums match `hp_inference.contract_types`.

Breaking one checker rule on purpose made the matching test fail.

## Choices (accepted 2027-01-02)

These are items 23 to 26 in [Zeeshan/NEEDS_APPROVAL.md](Zeeshan/NEEDS_APPROVAL.md):

- **Item 23:** no CT-4 code exists for an unexpected column or a wrong type.
- **Item 24:** a timestamp is accepted at any precision as long as it is UTC and its values are whole milliseconds.
- **Item 25:** the manifest field names are also used by the freeze manifest. Sachin's export must use them.
- **Item 26:** P90 uses linear interpolation. This belongs in `prereg.md` (Z-2).

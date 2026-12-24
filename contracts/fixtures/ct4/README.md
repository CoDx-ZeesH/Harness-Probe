# CT-4 Fixtures

These fixtures are shared by the Java export tests and the Python analysis tests (Implementation plan Z-4, handoff H12). If anything here disagrees with [CT-4](../../../docs/Contracts/CT-4_PROBE_AND_EXPERIMENT_DATA.md), CT-4 is right.

| File | What it is |
|---|---|
| `schema.json` | The CT-4 datasets as data: columns, logical types, nullability, enums, identifier formats, keys, probe configurations and derived-row sources |
| `synthetic/episodes.parquet`, `synthetic/probes.parquet` | A complete synthetic core dataset: 6 models × 4 worlds, with EXP-2, EXP-3, EXP-4 and EXP-5 |
| `synthetic/manifest.json` | The export manifest: file SHA-256 values and row counts, run IDs, `comparability_key` per model, `prompts_sha256`, execution modes |
| `synthetic/answers.json` | Known answers: τ, Δ, labels, regret, interaction and provisional features |
| `invalid_cases.json` | Invalid fixtures for CT4-T01, written as edits to the valid dataset, each with the codes it must produce |

## For Java (Sachin)

- **Export checks:** a real export should pass the same checks as `synthetic/`. Load `schema.json` and check the exported columns, nullability and enums against it.
- **Logical types:** types in `schema.json` are logical. Any integer type is an `integer`, and a `timestamp` is any UTC timestamp whose values are whole milliseconds, so DuckDB's microsecond timestamps pass.
- **Invalid fixtures:** each case in `invalid_cases.json` is one edit to a copy of a valid table. Apply it and expect exactly the listed codes.
- **Manifest field names:** these are implementer-defined (CT-4 §4.5). The names in `synthetic/manifest.json` are a proposal. If the Java export uses other names, tell Zeeshan and the generator will follow them.

## Regenerating

```
cd python
uv run python -m hp_analysis.synthetic ../contracts/fixtures/ct4/synthetic
```

The output is deterministic. A test fails if the committed files differ from what the generator produces.

## Not real data

Every row has `machine_id = synthetic` and a `git_commit` of 40 zeros. The rows say `execution_mode = real_inference` only so that analysis accepts them (CT-5 §5.1 rejects mock rows). Never merge them with collected data.

Probe `metric_name` values and item values are placeholders until the item scoring definitions exist (CT4-OP-2, Namrata).

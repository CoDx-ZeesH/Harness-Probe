"""Synthetic CT-4 data (H12) and the record checks (CT4-T01, T02, T03, T04 on synthetic data)."""

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from hp_analysis.records import check_invariants, check_table, codes, load_schema
from hp_analysis.synthetic import SyntheticSpec, generate

CT4 = Path(__file__).resolve().parents[2] / "contracts" / "fixtures" / "ct4"
FIXTURE = CT4 / "synthetic"
SCHEMA = load_schema()


def _tables(directory: Path) -> dict[str, pa.Table]:
    return {name: pq.read_table(directory / f"{name}.parquet") for name in ("episodes", "probes")}


@pytest.fixture(scope="module")
def tables() -> dict[str, pa.Table]:
    return _tables(FIXTURE)


@pytest.fixture(scope="module")
def answers() -> dict[str, Any]:
    result: dict[str, Any] = json.loads((FIXTURE / "answers.json").read_text(encoding="utf-8"))
    return result


def _rows(table: pa.Table, *columns: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = table.select(list(columns)).to_pylist()
    return rows


# CT4-T01: the valid fixture


def test_ct4_t01_fixture_has_exactly_the_contract_columns(tables: dict[str, pa.Table]) -> None:
    for name, table in tables.items():
        spec = SCHEMA["datasets"][name]
        expected = [c["name"] for c in spec["columns"]] + [c["name"] for c in SCHEMA["provenance"]]
        assert table.column_names == expected
        assert check_table(SCHEMA, name, table) == []
    assert check_invariants(tables) == []


def test_manifest_matches_the_files(tables: dict[str, pa.Table]) -> None:
    manifest = json.loads((FIXTURE / "manifest.json").read_text(encoding="utf-8"))
    for name, table in tables.items():
        entry = manifest["files"][f"{name}.parquet"]
        data = (FIXTURE / f"{name}.parquet").read_bytes()
        assert entry["sha256"] == hashlib.sha256(data).hexdigest()
        assert entry["rows"] == table.num_rows
    assert manifest["contract_version"] == 1
    assert manifest["execution_modes"] == ["real_inference"]
    assert len(manifest["prompts_sha256"]) == 1
    models = set(tables["episodes"].column("model_id").to_pylist())
    assert set(manifest["comparability_keys"]) == models


def test_generator_reproduces_the_committed_fixture(tmp_path: Path) -> None:
    manifest = generate(tmp_path)
    committed = json.loads((FIXTURE / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["files"] == committed["files"]
    assert json.loads((tmp_path / "answers.json").read_text(encoding="utf-8")) == json.loads(
        (FIXTURE / "answers.json").read_text(encoding="utf-8")
    )


def test_files_are_sorted_by_logical_key(tables: dict[str, pa.Table]) -> None:
    for name, table in tables.items():
        key = SCHEMA["datasets"][name]["key"]
        rows = [tuple(r.values()) for r in _rows(table, *key)]
        assert rows == sorted(rows)


# The design


def test_episode_design_counts(tables: dict[str, pa.Table]) -> None:
    rows = _rows(tables["episodes"], "exp_id", "split", "config_id", "replicate_id", "model_id")
    per_exp = Counter(r["exp_id"] for r in rows)
    assert per_exp == {"EXP-2": 960, "EXP-3": 4800, "EXP-4": 1200}
    assert {
        (r["split"], r["config_id"], r["replicate_id"]) for r in rows if r["exp_id"] == "EXP-2"
    } == {
        ("calib", "H0", 0),
        ("calib", "H0", 1),
    }
    assert {r["config_id"] for r in rows if r["exp_id"] == "EXP-4"} == {"inter_PB_DB"}
    assert len({r["model_id"] for r in rows}) == 6


def test_task_seeds_and_templates_follow_ct1_and_ct2(tables: dict[str, pa.Table]) -> None:
    base = {"calib": 1000, "probe": 2000, "eval": 3000}
    world = {"w1_files": 0, "w2_calendar": 1, "w3_inventory": 2, "w4_ledger": 3}
    for row in _rows(
        tables["episodes"], "slice_id", "split", "task_id", "task_seed", "template_id"
    ):
        index = int(row["task_id"][-3:])
        assert row["task_seed"] == base[row["split"]] + 100 * world[row["slice_id"]] + index
        assert row["template_id"] == f"{row['slice_id']}-t{index % 10:02d}"


def test_ct4_t04_probe_calls_and_derived_rows(tables: dict[str, pa.Table]) -> None:
    rows = _rows(
        tables["probes"],
        "model_id",
        "slice_id",
        "family",
        "config_id",
        "source_family",
        "tokens_in",
        "prefix_id",
        "prefix_kind",
    )
    cells = Counter((r["model_id"], r["slice_id"]) for r in rows if r["source_family"] is None)
    assert set(cells.values()) == {540}
    p1_calls = Counter(
        (r["model_id"], r["slice_id"])
        for r in rows
        if r["family"] == "P1" and r["source_family"] is None
    )
    assert set(p1_calls.values()) == {90}
    derived = Counter(
        (r["family"], r["config_id"], r["source_family"]) for r in rows if r["source_family"]
    )
    assert derived == {
        ("P1", "parser_B", "P1"): 1080,
        ("P2", "parser_B", "P2"): 1440,
        ("P1", "schema_B", "P3"): 1080,
    }
    assert all(r["prefix_id"].endswith("-p00") for r in rows)
    kinds = Counter(
        r["prefix_kind"]
        for r in rows
        if (r["model_id"], r["slice_id"], r["family"], r["config_id"])
        == ("syn_phi", "w1_files", "P2", "H0")
    )
    assert kinds == {"early": 20, "middle": 25, "completion": 15}


def test_without_p5_there_are_450_calls(tmp_path: Path) -> None:
    generate(tmp_path, SyntheticSpec(include_p5=False))
    probes = pq.read_table(tmp_path / "probes.parquet")
    rows = _rows(probes, "model_id", "slice_id", "family", "source_family")
    assert "P5" not in {r["family"] for r in rows}
    cells = Counter((r["model_id"], r["slice_id"]) for r in rows if r["source_family"] is None)
    assert set(cells.values()) == {450}
    answers = json.loads((tmp_path / "answers.json").read_text(encoding="utf-8"))
    assert all(u["features_provisional"]["f_p5_provisional"] is None for u in answers["units"])


# Known answers


def test_answers_match_the_rows(tables: dict[str, pa.Table], answers: dict[str, Any]) -> None:
    rows = _rows(
        tables["episodes"], "model_id", "slice_id", "split", "config_id", "replicate_id", "success"
    )
    wins = Counter(
        (r["model_id"], r["slice_id"], r["split"], r["config_id"], r["replicate_id"])
        for r in rows
        if r["success"]
    )
    configs = {"schema": "schema_B", "parser": "parser_B", "decoding": "decoding_B"}
    assert len(answers["units"]) == 72
    for unit in answers["units"]:
        cell = (unit["model_id"], unit["slice_id"], "eval")
        k_a, k_b = wins[(*cell, "H0", 0)], wins[(*cell, configs[unit["mechanism"]], 0)]
        assert (unit["s_a"], unit["s_b"], unit["delta"]) == (k_a / 50, k_b / 50, (k_b - k_a) / 50)
    repeats = sorted(
        abs(
            wins[(u["model_id"], u["slice_id"], "calib", "H0", 1)]
            - wins[(u["model_id"], u["slice_id"], "calib", "H0", 0)]
        )
        / 20
        for u in answers["units"]
        if u["mechanism"] == "schema"
    )
    assert answers["tau"]["value"] == max(0.05, float(np.percentile(repeats, 90)))


def test_ct5_rules_in_the_answers(answers: dict[str, Any]) -> None:
    tau = answers["tau"]["value"]
    for unit in answers["units"]:
        delta, s_a, s_b = unit["delta"], unit["s_a"], unit["s_b"]
        assert unit["w"] == int(delta > tau)
        assert unit["sign"] == ("help" if delta > tau else "hurt" if delta < -tau else "neutral")
        best = max(s_a, s_b - tau)
        assert unit["regret_A"] == pytest.approx(best - s_a)
        assert unit["regret_B"] == pytest.approx(best - (s_b - tau))
        assert min(unit["regret_A"], unit["regret_B"]) == pytest.approx(0)
    signs = Counter(u["sign"] for u in answers["units"])
    assert min(signs.values()) >= 10, "every label occurs often enough to test"
    for row in answers["interactions"]:
        assert row["interaction"] == pytest.approx(
            row["delta_inter"] - row["delta_parser"] - row["delta_decoding"]
        )


def test_planted_signal_and_no_signal(answers: dict[str, Any], tmp_path: Path) -> None:
    def correlation(units: list[dict[str, Any]], feature: str) -> float:
        pairs = [
            (u["planted_delta"], u["features_provisional"][feature])
            for u in units
            if u["features_provisional"][feature] is not None
        ]
        planted, values = zip(*pairs, strict=True)
        return float(np.corrcoef(planted, values)[0, 1])

    assert correlation(answers["units"], "f_p1_exact_gap") > 0.6
    generate(tmp_path, SyntheticSpec(signal=0.0))
    flat = json.loads((tmp_path / "answers.json").read_text(encoding="utf-8"))["units"]
    assert abs(correlation(flat, "f_p1_exact_gap")) < 0.35


def test_tau_above_the_floor(tmp_path: Path) -> None:
    generate(tmp_path, SyntheticSpec(repeat_flip=0.25))
    tau = json.loads((tmp_path / "answers.json").read_text(encoding="utf-8"))["tau"]
    assert tau["value"] == tau["p90_abs_delta_repeat"] > 0.05


# CT4-T01 invalid fixtures, CT4-T02 and T03


def _apply(table: pa.Table, case: dict[str, Any]) -> pa.Table:
    op = case["op"]
    if op == "drop_column":
        return table.drop_columns([case["column"]])
    if op == "add_column":
        return table.append_column(case["column"], pa.array(["x"] * table.num_rows))
    where: dict[str, Any] = case["where"]
    names = list(where)
    candidates: list[dict[str, Any]] = (
        table.select(names).to_pylist() if names else [{}] * table.num_rows
    )
    index = candidates.index(where)
    if op == "duplicate_row":
        return pa.concat_tables([table, table.slice(index, 1)])
    assert op == "set"
    column = table.column(case["column"]).to_pylist()
    column[index] = case["value"]
    position = table.column_names.index(case["column"])
    field = table.schema.field(position)
    return table.set_column(position, field, pa.array(column, type=field.type))


CASES = json.loads((CT4 / "invalid_cases.json").read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_ct4_t01_invalid_fixtures(tables: dict[str, pa.Table], case: dict[str, Any]) -> None:
    changed = dict(tables)
    changed[case["dataset"]] = _apply(tables[case["dataset"]], case)
    if case.get("invariant"):
        found = codes(check_invariants(changed))
    else:
        found = codes(check_table(SCHEMA, case["dataset"], changed[case["dataset"]]))
    assert found == set(case["expected_codes"])


def test_wrong_types_and_sub_millisecond_times(tables: dict[str, pa.Table]) -> None:
    episodes = tables["episodes"]
    position = episodes.column_names.index("steps")
    as_text = episodes.set_column(position, "steps", episodes.column("steps").cast(pa.string()))
    assert codes(check_table(SCHEMA, "episodes", as_text)) == {"ANL_INPUT_INVALID"}
    position = episodes.column_names.index("created_at")
    micro = episodes.column("created_at").cast(pa.timestamp("us", tz="UTC"))
    shifted = pa.compute.add(micro.cast(pa.int64()), 1).cast(pa.timestamp("us", tz="UTC"))
    assert check_table(SCHEMA, "episodes", episodes.set_column(position, "created_at", micro)) == []
    late = episodes.set_column(position, "created_at", shifted)
    assert codes(check_table(SCHEMA, "episodes", late)) == {"ANL_INPUT_INVALID"}
    naive = episodes.set_column(position, "created_at", micro.cast(pa.timestamp("us")))
    assert codes(check_table(SCHEMA, "episodes", naive)) == {"ANL_INPUT_INVALID"}


def test_dictionary_encoded_enums_are_accepted(tables: dict[str, pa.Table]) -> None:
    probes = tables["probes"]
    position = probes.column_names.index("family")
    encoded = probes.set_column(position, "family", probes.column("family").dictionary_encode())
    assert check_table(SCHEMA, "probes", encoded) == []


def test_schema_formats_match_the_python_contract_types() -> None:
    from typing import get_args

    from pydantic import TypeAdapter

    from hp_inference import contract_types as ct

    aliases: dict[str, Any] = {"task_id": ct.TaskId, "prefix_id": ct.PrefixId, "run_id": ct.RunId}
    for name, alias in aliases.items():
        schema = TypeAdapter[str](alias).json_schema()
        assert schema["pattern"] == SCHEMA["formats"][name]
    enums = {
        "split": ct.Split,
        "config_id": ct.ConfigId,
        "slice_id": ct.SliceId,
        "lineage": ct.Lineage,
    }
    for name, alias in enums.items():
        assert SCHEMA["enums"][name] == list(get_args(alias.__value__))

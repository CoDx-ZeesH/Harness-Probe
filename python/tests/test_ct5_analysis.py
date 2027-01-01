"""Analysis skeleton (R2-Z3): CT5-T07, T08, T09, T17 and CT4-T09 on the synthetic fixture."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import pytest

from hp_analysis import effects, features, location, outputs
from hp_analysis.inputs import AnalysisError
from hp_analysis.run import AnalysisConfig, AnalysisResult, run_analysis

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "contracts" / "fixtures" / "ct4" / "synthetic"
ROSTER = ("syn_gemma", "syn_llama", "syn_phi", "syn_qwen_large", "syn_qwen_small", "syn_smollm")
ANSWERS: dict[str, Any] = json.loads((FIXTURE / "answers.json").read_text(encoding="utf-8"))
MANIFEST_FIELDS = {
    "analysis_id",
    "source_run_ids",
    "dataset_location",
    "dataset_frozen",
    "input_checksums",
    "analysis_config",
    "analysis_code_version",
    "created_at",
    "contract_version",
    "tau",
    "partial",
    "excluded_units",
    "outputs",
    "p5_available",
}
VERSION = "a" * 40


def _freeze_manifest(data: Path) -> Path:
    return data.parent / "freeze" / "MANIFEST.json"


def _calibrate(data: Path, root: Path, roster: tuple[str, ...] = ROSTER) -> AnalysisResult:
    config = AnalysisConfig(
        kind="calibration",
        roster=roster,
        dataset_location=str(data),
        freeze_manifest=str(_freeze_manifest(data)),
        analysis_root=str(root),
    )
    return run_analysis(config, code_version=VERSION)


def _main(data: Path, root: Path, tau_id: str | None, **changes: Any) -> AnalysisResult:
    config = AnalysisConfig(
        kind="main",
        roster=changes.pop("roster", ROSTER),
        dataset_location=str(data),
        freeze_manifest=str(_freeze_manifest(data)),
        analysis_root=str(root),
        tau_analysis_id=tau_id,
    )
    return run_analysis(config, code_version=VERSION, **changes)


@pytest.fixture(scope="module")
def analysed(tmp_path_factory: pytest.TempPathFactory) -> tuple[AnalysisResult, AnalysisResult]:
    root = tmp_path_factory.mktemp("analysis")
    calibration = _calibrate(FIXTURE, root)
    return calibration, _main(FIXTURE, root, calibration.analysis_id)


def _units(result: AnalysisResult) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = pq.read_table(result.directory / "units.parquet").to_pylist()
    return rows


def _copy_dataset(tmp: Path, edit: dict[str, Any] | None = None, frozen: bool = False) -> Path:
    """A copy of the fixture, with optional row filters, re-listed in a fresh manifest."""
    target = tmp / "dataset"
    target.mkdir()
    manifest = json.loads((FIXTURE / "manifest.json").read_text(encoding="utf-8"))
    for name in ("episodes", "probes"):
        table = pq.read_table(FIXTURE / f"{name}.parquet")
        if edit and edit["dataset"] == name:
            table = edit["change"](table)
        path = target / f"{name}.parquet"
        pq.write_table(table, path, compression="zstd")
        entry = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "rows": table.num_rows}
        manifest["files"][f"{name}.parquet"] = entry
    (target / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    if frozen:
        _freeze_manifest(target).parent.mkdir()
        _freeze_manifest(target).write_text(json.dumps(manifest), encoding="utf-8")
    return target


def _drop(table: pa.Table, **match: str | int) -> pa.Table:
    """Remove the rows matching every given column value."""
    mask = None
    for column, value in match.items():
        hit = pc.equal(table.column(column), value)
        mask = hit if mask is None else pc.and_(mask, hit)
    return table.filter(pc.invert(mask))


# CT5-T07: effects and labels against the known answers


def test_ct5_t07_tau_from_calibration(analysed: tuple[AnalysisResult, AnalysisResult]) -> None:
    calibration, main = analysed
    assert calibration.manifest["tau"]["value"] == ANSWERS["tau"]["value"]
    assert calibration.manifest["tau"]["cells"] == 24
    assert calibration.manifest["outputs"] == []
    assert main.manifest["tau"] == {
        "value": ANSWERS["tau"]["value"],
        "analysis_id": calibration.analysis_id,
    }


def test_ct5_t07_effects_and_labels(analysed: tuple[AnalysisResult, AnalysisResult]) -> None:
    rows = {r["unit_id"]: r for r in _units(analysed[1])}
    assert len(rows) == 72
    checked = 0
    for answer in ANSWERS["units"]:
        row = rows[answer["unit_id"]]
        for column in ("n_tasks", "s_a", "s_b", "delta", "w", "sign", "lineage", "param_b"):
            assert row[column] == answer[column], (answer["unit_id"], column)
        assert row["ci_low"] <= row["delta"] <= row["ci_high"]
        if answer["label_reliable_expected"] is not None:
            assert row["label_reliable"] == answer["label_reliable_expected"]
            checked += 1
        assert row["label_reliable"] == (row["ci_low"] > row["tau"] or row["ci_high"] < row["tau"])
        for feature, value in answer["features"].items():
            if feature in row:
                assert (
                    row[feature] == pytest.approx(value)
                    if value is not None
                    else row[feature] is None
                )
        tau = row["tau"]
        assert effects.regret(row["s_a"], row["s_b"], tau, "A") == pytest.approx(answer["regret_A"])
        assert effects.regret(row["s_a"], row["s_b"], tau, "B") == pytest.approx(answer["regret_B"])
    assert checked >= 50


def test_unit_effect_by_hand() -> None:
    a = [True] * 5 + [False] * 5
    b = [True] * 9 + [False]
    effect = effects.unit_effect(a, b, 0.05, unit_id="m-w1_files-schema", draws=2000)
    assert (effect.s_a, effect.s_b, effect.delta, effect.w, effect.sign) == (
        0.5,
        0.9,
        0.4,
        1,
        "help",
    )
    assert effect.label_reliable and effect.ci_low > 0.05
    same = effects.unit_effect(a, a, 0.05, unit_id="m-w1_files-parser")
    assert (same.delta, same.ci_low, same.ci_high, same.sign) == (0.0, 0.0, 0.0, "neutral")
    assert same.label_reliable, "an interval of [0, 0] lies wholly below tau"
    worse = effects.unit_effect(b, a, 0.05, unit_id="m-w1_files-decoding", draws=2000)
    assert (worse.delta, worse.w, worse.sign) == (-0.4, 0, "hurt")
    with pytest.raises(ValueError):
        effects.unit_effect(a, b[:-1], 0.05, unit_id="x")


def test_noise_floor_and_regret_rules() -> None:
    assert effects.noise_floor([0.0, 0.05, -0.05]) == 0.05
    assert effects.noise_floor([0.1] * 9 + [0.3]) == pytest.approx(0.12)
    assert effects.repeat_delta([True, False], [True, True]) == 0.5
    assert effects.regret(0.6, 0.62, 0.05, "A") == 0
    assert effects.regret(0.6, 0.62, 0.05, "B") == pytest.approx(0.03)
    assert effects.regret(0.4, 0.8, 0.05, "B") == pytest.approx(0)
    assert effects.regret(0.4, 0.8, 0.05, "A") == pytest.approx(0.35)


# CT5-T09: manifest


def test_ct5_t09_manifest(analysed: tuple[AnalysisResult, AnalysisResult]) -> None:
    _, main = analysed
    manifest = main.manifest
    assert set(manifest) >= MANIFEST_FIELDS
    assert manifest["analysis_id"] == main.directory.name
    assert manifest["contract_version"] == 1
    assert manifest["dataset_frozen"] is False
    assert manifest["analysis_code_version"] == VERSION
    assert manifest["partial"] is False and manifest["excluded_units"] == []
    assert manifest["p5_available"] is True
    config = manifest["analysis_config"]
    assert config["seed"] == 20261102 and config["bootstrap_draws"] == 10_000
    assert config["headline_m"] == 60
    assert config["feature_sets"]["schema"] == [
        "f_p1_exact_gap", "f_p3_schema_gap", "f_p5_logprob_gap",
    ]  # fmt: skip
    for entry in manifest["outputs"]:
        path = main.directory / entry["file"]
        assert entry["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        assert entry["rows"] == pq.read_metadata(path).num_rows
    for name, digest in manifest["input_checksums"].items():
        assert digest == hashlib.sha256((FIXTURE / name).read_bytes()).hexdigest()
    assert "episode_turns.parquet" not in manifest["input_checksums"]
    files = {p.name for p in main.directory.iterdir()}
    assert files == {"analysis_manifest.json", "units.parquet"}


def test_units_table_columns(analysed: tuple[AnalysisResult, AnalysisResult]) -> None:
    table = pq.read_table(analysed[1].directory / "units.parquet")
    assert table.column_names == [
        "model_id", "slice_id", "mechanism", "unit_id", "lineage", "param_b", "n_tasks",
        "s_a", "s_b", "delta", "ci_low", "ci_high", "tau", "w", "sign", "label_reliable",
        "f_p1_exact_gap", "f_p2_repair_gap", "f_p3_schema_gap", "f_p4_suppress_gap",
        "f_p5_logprob_gap", "f_p6_fix_gap", "probe_tokens", "rollout_tokens",
    ]  # fmt: skip
    for row in table.to_pylist():
        assert (row["f_p2_repair_gap"] is None) == (row["mechanism"] != "parser")
        assert (row["f_p5_logprob_gap"] is None) == (row["mechanism"] != "schema")
        assert row["probe_tokens"] > 0 and row["rollout_tokens"] > 0


# CT5-T17: reproducibility


def test_ct5_t17_same_inputs_same_tables(
    analysed: tuple[AnalysisResult, AnalysisResult], tmp_path: Path
) -> None:
    calibration, main = analysed
    root = Path(main.directory).parent
    again = _main(FIXTURE, root, calibration.analysis_id)
    assert again.analysis_id != main.analysis_id
    assert again.manifest["outputs"] == main.manifest["outputs"]


# CT5-T08: output availability


def test_ct5_t08_failure_leaves_no_directory(
    analysed: tuple[AnalysisResult, AnalysisResult], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calibration = _calibrate(FIXTURE, tmp_path)

    def broken(self: outputs.OutputDir, name: str, table: pa.Table) -> None:
        (self.path / name).write_bytes(b"half")
        raise OSError("disk full")

    monkeypatch.setattr(outputs.OutputDir, "write_table", broken)
    with pytest.raises(OSError):
        _main(FIXTURE, tmp_path, calibration.analysis_id, analysis_id="an-20260101-000000-abcdef")
    assert sorted(p.name for p in tmp_path.iterdir()) == [calibration.analysis_id]


def test_ct5_t08_stale_temporary_directory_is_removed(tmp_path: Path) -> None:
    stale = tmp_path / ".tmp-an-20250101-000000-000000"
    stale.mkdir()
    (stale / "units.parquet").write_bytes(b"left by a killed process")
    result = _calibrate(FIXTURE, tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == [result.analysis_id]


def test_ct5_t08_unfrozen_incomplete_data_lists_exclusions(tmp_path: Path) -> None:
    def lose_tasks(table: pa.Table) -> pa.Table:
        table = _drop(
            table,
            model_id="syn_phi",
            slice_id="w2_calendar",
            config_id="parser_B",
            task_id="w2_calendar-eval-007",
        )
        return _drop(table, model_id="syn_llama", slice_id="w4_ledger", split="eval")

    data = _copy_dataset(tmp_path, {"dataset": "episodes", "change": lose_tasks})
    root = tmp_path / "analysis"
    result = _main(data, root, _calibrate(data, root).analysis_id)
    excluded = {e["unit_id"]: e["reason"] for e in result.manifest["excluded_units"]}
    assert result.manifest["partial"] is True
    assert set(excluded) == {
        "syn_phi-w2_calendar-parser",
        "syn_llama-w4_ledger-schema",
        "syn_llama-w4_ledger-parser",
        "syn_llama-w4_ledger-decoding",
    }
    assert set(excluded.values()) == {"paired tasks missing in an arm"}
    assert result.manifest["units_used"] == 68 == len(_units(result))


def test_ct5_t08_missing_probe_family_excludes_the_unit(tmp_path: Path) -> None:
    def lose_p4(table: pa.Table) -> pa.Table:
        return _drop(table, model_id="syn_gemma", slice_id="w1_files", family="P4")

    data = _copy_dataset(tmp_path, {"dataset": "probes", "change": lose_p4})
    root = tmp_path / "analysis"
    result = _main(data, root, _calibrate(data, root).analysis_id)
    assert result.manifest["excluded_units"] == [
        {"unit_id": "syn_gemma-w1_files-decoding", "reason": "probe features cannot be computed"}
    ]


def test_ct5_t08_frozen_dataset(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    complete = _copy_dataset(tmp_path / "a", frozen=True)
    root = tmp_path / "analysis"
    calibration = _calibrate(complete, root)
    result = _main(complete, root, calibration.analysis_id)
    assert result.manifest["dataset_frozen"] is True and result.manifest["excluded_units"] == []
    assert set(result.manifest["input_checksums"]) == {
        "episodes.parquet", "probes.parquet", "manifest.json", "freeze/MANIFEST.json",
    }  # fmt: skip

    def lose(table: pa.Table) -> pa.Table:
        return _drop(table, model_id="syn_phi", slice_id="w2_calendar", config_id="parser_B")

    (tmp_path / "b").mkdir()
    incomplete = _copy_dataset(tmp_path / "b", {"dataset": "episodes", "change": lose}, frozen=True)
    with pytest.raises(AnalysisError) as raised:
        _main(incomplete, root, calibration.analysis_id)
    assert raised.value.code == "ANL_INPUT_INVALID"


def test_ct5_t08_data_changed_after_the_freeze_is_not_frozen(tmp_path: Path) -> None:
    data = _copy_dataset(tmp_path, frozen=True)
    frozen = json.loads(_freeze_manifest(data).read_text(encoding="utf-8"))
    frozen["files"]["probes.parquet"]["sha256"] = "0" * 64
    _freeze_manifest(data).write_text(json.dumps(frozen), encoding="utf-8")
    result = _calibrate(data, tmp_path / "analysis")
    assert result.manifest["dataset_frozen"] is False
    assert "freeze/MANIFEST.json" not in result.manifest["input_checksums"]


# Features (CT-4 §4.1, probe item definitions)


def test_without_p5_rows_its_feature_is_null(tmp_path: Path) -> None:
    def cut_p5(table: pa.Table) -> pa.Table:
        return _drop(table, family="P5")

    data = _copy_dataset(tmp_path, {"dataset": "probes", "change": cut_p5})
    root = tmp_path / "analysis"
    result = _main(data, root, _calibrate(data, root).analysis_id)
    assert result.manifest["p5_available"] is False and result.manifest["excluded_units"] == []
    sets = result.manifest["analysis_config"]["feature_sets"]
    assert sets["schema"] == ["f_p1_exact_gap", "f_p3_schema_gap"]
    assert all(r["f_p5_logprob_gap"] is None for r in _units(result))


def test_probe_tokens_count_a_shared_request_once() -> None:
    def row(family: str, config: str, tokens: int, source: str | None = None) -> dict[str, Any]:
        return {
            "family": family, "config_id": config, "prefix_id": "p", "tokens_in": tokens,
            "tokens_out": 0, "source_family": source, "source_config_id": source and config,
        }  # fmt: skip

    rows = [
        row("P1", "H0", 100), row("P3", "H0", 100), row("P4", "H0", 100), row("P6", "H0", 7),
        row("P1", "decoding_B", 40), row("P4", "decoding_B", 40), row("P6", "decoding_B", 5),
        row("P3", "schema_B", 30), row("P1", "schema_B", 0, "P3"),
        row("P5", "H0", 3), row("P5", "schema_B", 2),
    ]  # fmt: skip
    assert features.probe_tokens(rows, "decoding") == 100 + 40 + 7 + 5
    assert features.probe_tokens(rows, "schema") == 100 + 30 + 3 + 2


# Locked tau


def test_main_analysis_needs_a_locked_tau(
    analysed: tuple[AnalysisResult, AnalysisResult], tmp_path: Path
) -> None:
    calibration, main = analysed
    root = calibration.directory.parent
    for tau_id in (None, "an-20990101-000000-000000", main.analysis_id):
        with pytest.raises(AnalysisError) as raised:
            _main(FIXTURE, root, tau_id)
        assert raised.value.code == "ANL_TAU_NOT_LOCKED"
    with pytest.raises(AnalysisError) as raised:
        _main(FIXTURE, root, calibration.analysis_id, roster=ROSTER[:5])
    assert raised.value.code == "ANL_TAU_NOT_LOCKED"


def test_incomplete_calibration_cell(tmp_path: Path) -> None:
    def lose(table: pa.Table) -> pa.Table:
        return _drop(
            table, model_id="syn_smollm", slice_id="w3_inventory", split="calib", replicate_id=1
        )

    data = _copy_dataset(tmp_path, {"dataset": "episodes", "change": lose})
    with pytest.raises(AnalysisError) as raised:
        _calibrate(data, tmp_path / "analysis")
    assert raised.value.code == "ANL_INPUT_INVALID"
    assert "syn_smollm/w3_inventory" in raised.value.message


# Input checks


def test_checksum_mismatch_stops_the_analysis(tmp_path: Path) -> None:
    data = _copy_dataset(tmp_path)
    manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
    manifest["files"]["probes.parquet"]["sha256"] = "0" * 64
    (data / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(AnalysisError) as raised:
        _calibrate(data, tmp_path / "analysis")
    assert raised.value.code == "ANL_INPUT_INVALID"
    assert [f.code for f in raised.value.findings] == ["MRG_CHECKSUM_MISMATCH"]
    assert not (tmp_path / "analysis").exists() or not any((tmp_path / "analysis").iterdir())


def test_record_findings_stop_the_analysis(tmp_path: Path) -> None:
    def mock(table: pa.Table) -> pa.Table:
        position = table.column_names.index("execution_mode")
        values = ["mock", *table.column("execution_mode").to_pylist()[1:]]
        return table.set_column(position, "execution_mode", pa.array(values))

    data = _copy_dataset(tmp_path, {"dataset": "probes", "change": mock})
    with pytest.raises(AnalysisError) as raised:
        _calibrate(data, tmp_path / "analysis")
    assert {f.code for f in raised.value.findings} == {"REC_MOCK_IN_COLLECTION"}


def test_ct4_t09_only_parquet_and_never_episode_turns(tmp_path: Path) -> None:
    data = _copy_dataset(tmp_path)
    (data / "episode_turns.parquet").write_bytes(b"not parquet: must never be opened")
    manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
    manifest["files"]["episode_turns.parquet"] = {"sha256": "0" * 64, "rows": 1}
    (data / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    result = _calibrate(data, tmp_path / "analysis")
    assert "episode_turns.parquet" not in result.manifest["input_checksums"]
    for path in (ROOT / "python" / "src" / "hp_analysis").glob("*.py"):
        source = path.read_text(encoding="utf-8")
        for forbidden in ("import sqlite3", "import duckdb", "configs/", '"models.yaml"'):
            assert forbidden not in source, (path.name, forbidden)


def test_configuration_rules(tmp_path: Path) -> None:
    for change in ({"seed": 1}, {"headline_m": 30}, {"roster": ()}, {"splits": ("S2",)}):
        config = AnalysisConfig(kind="main", roster=ROSTER, analysis_root=str(tmp_path))
        values = {**config.__dict__, **change}
        with pytest.raises(ValueError):
            AnalysisConfig(**values).check()


# Subprocess entry


def test_subprocess_entry(tmp_path: Path) -> None:
    config = {
        "kind": "calibration",
        "roster": list(ROSTER),
        "dataset_location": str(FIXTURE),
        "analysis_root": str(tmp_path / "analysis"),
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    command = [sys.executable, "-m", "hp_analysis", str(path)]
    done = subprocess.run(command, capture_output=True, text=True, cwd=ROOT, check=False)
    assert done.returncode == 0, done.stderr
    manifest = json.loads(done.stdout)
    assert manifest["tau"]["value"] == ANSWERS["tau"]["value"]
    assert len(manifest["analysis_code_version"]) == 40

    config["kind"] = "main"
    path.write_text(json.dumps(config), encoding="utf-8")
    done = subprocess.run(command, capture_output=True, text=True, cwd=ROOT, check=False)
    assert done.returncode == 4
    assert json.loads(done.stdout)["code"] == "ANL_TAU_NOT_LOCKED"

    path.write_text(json.dumps(config | {"typo": 1}), encoding="utf-8")
    done = subprocess.run(command, capture_output=True, text=True, cwd=ROOT, check=False)
    assert done.returncode == 2


def test_new_analysis_id_format() -> None:
    import re

    assert re.fullmatch(r"an-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}", location.new_analysis_id())

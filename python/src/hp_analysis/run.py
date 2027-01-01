"""One analysis run: calibration (locks τ) or main (Δ, labels and ``units.parquet``).

The configuration is implementer-defined (CT-3 leaves the ``analysis`` job input open):

``kind``
    ``calibration`` computes τ from the two EXP-2 ``H0`` replicates in every (roster model, core
    world) cell (CT-5 derived rule 7.2) and records it in its manifest, which locks it.
    ``main`` uses the τ of the calibration analysis named in ``tau_analysis_id``. Without one,
    or with one for another roster, it stops with ``ANL_TAU_NOT_LOCKED``.
``roster``
    The primary model IDs. Python never reads ``models.yaml`` (CT-1 D-4), so Java passes them.
``dataset_location``, ``freeze_manifest``, ``analysis_root``
    Normally ``data/parquet``, ``data/freeze/MANIFEST.json`` and ``data/analysis``.
``seed``, ``bootstrap_draws``, ``headline_m``
    Fixed at 20261102 and 10,000 (CT-5 §5.1). ``headline_m`` is 60, all prefixes, until it is
    locked. The prefix subsets for other values (CT-4 §4.1) are built with R4-Z4.
"""

import json
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

import pyarrow as pa

from hp_analysis import effects, features
from hp_analysis.inputs import CONTRACT_VERSION, AnalysisError, Dataset, load_dataset
from hp_analysis.location import MANIFEST, new_analysis_id
from hp_analysis.outputs import OutputDir, atomic_analysis_dir, timestamp
from hp_analysis.records import load_schema

CORE = ("w1_files", "w2_calendar", "w3_inventory", "w4_ledger")
MECHANISMS = ("schema", "parser", "decoding")
UNIT_COLUMNS = (
    ("model_id", pa.string()),
    ("slice_id", pa.string()),
    ("mechanism", pa.string()),
    ("unit_id", pa.string()),
    ("lineage", pa.string()),
    ("param_b", pa.float64()),
    ("n_tasks", pa.int64()),
    ("s_a", pa.float64()),
    ("s_b", pa.float64()),
    ("delta", pa.float64()),
    ("ci_low", pa.float64()),
    ("ci_high", pa.float64()),
    ("tau", pa.float64()),
    ("w", pa.int64()),
    ("sign", pa.string()),
    ("label_reliable", pa.bool_()),
    *((name, pa.float64()) for name in features.FEATURE_COLUMNS),
    ("probe_tokens", pa.int64()),
    ("rollout_tokens", pa.int64()),
)


@dataclass(frozen=True)
class AnalysisConfig:
    kind: Literal["calibration", "main"]
    roster: tuple[str, ...]
    dataset_location: str = "data/parquet"
    freeze_manifest: str = "data/freeze/MANIFEST.json"
    analysis_root: str = "data/analysis"
    tau_analysis_id: str | None = None
    seed: int = effects.SEED
    bootstrap_draws: int = effects.BOOTSTRAP_DRAWS
    headline_m: int = features.HEADLINE_M
    splits: tuple[str, ...] = field(default=())

    def check(self) -> None:
        if self.kind not in ("calibration", "main"):
            raise ValueError(f"unknown kind {self.kind}")
        if not self.roster or len(set(self.roster)) != len(self.roster):
            raise ValueError("roster must list distinct model IDs")
        if self.seed != effects.SEED:
            raise ValueError("the seed is fixed at 20261102 (CT-5 §5.1)")
        if self.headline_m != features.HEADLINE_M:
            raise ValueError("headline_m other than 60 needs the prefix subsets of R4-Z4")
        if self.splits:
            raise ValueError("splits are evaluated from R4-Z4 on")


@dataclass(frozen=True)
class AnalysisResult:
    analysis_id: str
    directory: Path
    manifest: dict[str, Any]


def _by(rows: list[dict[str, Any]], *keys: str) -> dict[tuple[Any, ...], list[dict[str, Any]]]:
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in keys)].append(row)
    return groups


def _calibration(data: Dataset, roster: tuple[str, ...]) -> dict[str, Any]:
    cells = _by(data.rows["episodes"], "model_id", "slice_id", "split", "config_id", "replicate_id")
    deltas, missing = [], []
    for model in roster:
        for world in CORE:
            reps = [
                {
                    r["task_id"]: r["success"]
                    for r in cells.get((model, world, "calib", "H0", i), [])
                }
                for i in (0, 1)
            ]
            if not reps[0] or reps[0].keys() != reps[1].keys():
                missing.append(f"{model}/{world}")
                continue
            tasks = sorted(reps[0])
            deltas.append(
                effects.repeat_delta([reps[0][t] for t in tasks], [reps[1][t] for t in tasks])
            )
    if missing:
        raise AnalysisError("ANL_INPUT_INVALID", f"incomplete calibration cells: {missing}")
    tau = effects.noise_floor(deltas)
    return {"value": tau, "cells": len(deltas), "abs_repeat_deltas": [abs(d) for d in deltas]}


def _locked_tau(config: AnalysisConfig) -> float:
    if config.tau_analysis_id is None:
        raise AnalysisError("ANL_TAU_NOT_LOCKED", "a main analysis needs tau_analysis_id")
    path = Path(config.analysis_root) / config.tau_analysis_id / MANIFEST
    if not path.is_file():
        raise AnalysisError("ANL_TAU_NOT_LOCKED", f"no analysis {config.tau_analysis_id}")
    source = json.loads(path.read_text(encoding="utf-8"))
    source_config = source.get("analysis_config", {})
    if source_config.get("kind") != "calibration":
        raise AnalysisError("ANL_TAU_NOT_LOCKED", f"{config.tau_analysis_id} is not a calibration")
    if tuple(source_config.get("roster", ())) != config.roster:
        raise AnalysisError("ANL_TAU_NOT_LOCKED", "tau was locked for a different roster")
    return float(source["tau"]["value"])


def _units(
    data: Dataset, config: AnalysisConfig, tau: float, p5: bool
) -> tuple[pa.Table, list[dict[str, str]]]:
    episodes = _by(
        data.rows["episodes"], "model_id", "slice_id", "split", "config_id", "replicate_id"
    )
    probes = _by(data.rows["probes"], "model_id", "slice_id")
    identity = {r["model_id"]: (r["lineage"], r["param_b"]) for r in data.rows["episodes"]}
    rows, excluded = [], []
    for model in config.roster:
        for world in CORE:
            for mechanism in MECHANISMS:
                unit_id = f"{model}-{world}-{mechanism}"
                a_rows = episodes.get((model, world, "eval", "H0", 0), [])
                b_rows = episodes.get((model, world, "eval", features.B_CONFIG[mechanism], 0), [])
                a = {r["task_id"]: r["success"] for r in a_rows}
                b = {r["task_id"]: r["success"] for r in b_rows}
                if not a or a.keys() != b.keys():
                    excluded.append(
                        {"unit_id": unit_id, "reason": "paired tasks missing in an arm"}
                    )
                    continue
                unit_probes = probes.get((model, world), [])
                values = features.unit_features(unit_probes, mechanism, p5=p5)
                if values is None:
                    excluded.append(
                        {"unit_id": unit_id, "reason": "probe features cannot be computed"}
                    )
                    continue
                tasks = sorted(a)
                effect = effects.unit_effect(
                    [a[t] for t in tasks],
                    [b[t] for t in tasks],
                    tau,
                    unit_id=unit_id,
                    seed=config.seed,
                    draws=config.bootstrap_draws,
                )
                lineage, param_b = identity[model]
                row = (
                    {
                        "model_id": model,
                        "slice_id": world,
                        "mechanism": mechanism,
                        "unit_id": unit_id,
                        "lineage": lineage,
                        "param_b": float(param_b),
                    }
                    | asdict(effect)
                    | values
                )
                row["probe_tokens"] = features.probe_tokens(unit_probes, mechanism)
                row["rollout_tokens"] = features.rollout_tokens(a_rows + b_rows)
                rows.append(row)
    schema = pa.schema([pa.field(n, t, nullable=n.startswith("f_")) for n, t in UNIT_COLUMNS])
    rows.sort(key=lambda r: (r["model_id"], r["slice_id"], r["mechanism"]))
    table = pa.Table.from_pylist([{n: r[n] for n, _ in UNIT_COLUMNS} for r in rows], schema=schema)
    return table, excluded


def run_analysis(
    config: AnalysisConfig, *, code_version: str, analysis_id: str | None = None
) -> AnalysisResult:
    config.check()
    data = load_dataset(Path(config.dataset_location), Path(config.freeze_manifest))
    analysis_id = analysis_id or new_analysis_id()
    p5 = any(r["family"] == "P5" for r in data.rows["probes"])
    tau_record: dict[str, Any]
    excluded: list[dict[str, str]] = []
    table: pa.Table | None = None
    if config.kind == "calibration":
        calibration = _calibration(data, config.roster)
        tau_record = {"value": calibration["value"], "analysis_id": analysis_id} | calibration
    else:
        tau = _locked_tau(config)
        tau_record = {"value": tau, "analysis_id": config.tau_analysis_id}
        table, excluded = _units(data, config, tau, p5)
        if data.frozen and excluded:
            raise AnalysisError("ANL_INPUT_INVALID", "a frozen dataset must be complete")

    run_ids = sorted({r["run_id"] for rows in data.rows.values() for r in rows})

    def manifest(out: OutputDir) -> dict[str, Any]:
        return {
            "analysis_id": analysis_id,
            "source_run_ids": run_ids,
            "dataset_location": str(config.dataset_location),
            "dataset_frozen": data.frozen,
            "input_checksums": data.checksums,
            "analysis_config": asdict(config)
            | {
                "feature_sets": {m: features.feature_set(m, p5=p5) for m in MECHANISMS},
                "q_aggregation": features.Q_AGGREGATION,
                "methods": effects.METHOD,
                "tau_sensitivity": list(effects.SENSITIVITY_TAUS),
                "schema_contract_version": load_schema()["contract_version"],
            },
            "analysis_code_version": code_version,
            "created_at": timestamp(),
            "contract_version": CONTRACT_VERSION,
            "tau": tau_record,
            "partial": bool(excluded),
            "excluded_units": excluded,
            "units_used": 0 if table is None else table.num_rows,
            "outputs": out.outputs,
            "p5_available": p5,
        }

    root = Path(config.analysis_root)
    with atomic_analysis_dir(root, analysis_id, manifest) as out:
        if table is not None:
            out.write_table("units.parquet", table)
    final = root / analysis_id
    return AnalysisResult(
        analysis_id, final, json.loads((final / MANIFEST).read_text(encoding="utf-8"))
    )

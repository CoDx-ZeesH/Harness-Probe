"""Synthetic CT-4 data with known answers (Implementation plan Z-4, handoff H12).

Writes ``episodes.parquet`` and ``probes.parquet`` with exactly the CT-4 columns, a
``manifest.json`` (CT-4 §4.5) and ``answers.json``: the expected τ, Δ, labels, regret,
interaction and features, computed by direct counting from the generated rows.

The design is the complete core design: EXP-2 calibration (20 ``calib`` tasks, ``H0``,
replicates 0 and 1), EXP-3 (50 ``eval`` tasks, 4 configurations), EXP-4 (``inter_PB_DB``) and
EXP-5 (60 prefixes, P1 to P6) for 6 models and 4 core worlds. The rows are labelled
``machine_id = synthetic`` and ``git_commit`` of zeros, so they can never pass for collected data.

Item metric names and values are placeholders until the item scoring definitions exist
(CT4-OP-2). Features in ``answers.json`` use the mean item value as Q, which is provisional.

Run: ``uv run python -m hp_analysis.synthetic <out_dir>``.
"""

import hashlib
import json
import math
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from hp_analysis.records import columns_of, load_schema
from hp_inference.canonical import (
    ComparabilityInputs,
    SamplingConfig,
    canonical_sha256,
    comparability_key,
    prompts_sha256,
)

SEED = 20261102
CORE = ("w1_files", "w2_calendar", "w3_inventory", "w4_ledger")
MECHANISMS = ("schema", "parser", "decoding")
B_CONFIG = {"schema": "schema_B", "parser": "parser_B", "decoding": "decoding_B"}
WORLD_INDEX = {name: index for index, name in enumerate(CORE)}
SEED_BASE = {"calib": 1000, "probe": 2000, "eval": 3000, "s4": 4000}
TEMPLATES = 10
TIER_OF_TEMPLATE = (1, 1, 1, 1, 2, 2, 2, 3, 3, 3)
N_CALIB, N_PROBE, N_EVAL = 20, 60, 50
RUN_IDS = {
    "EXP-2": "run-20260105-000000-000002",
    "EXP-3": "run-20260105-000000-000003",
    "EXP-4": "run-20260105-000000-000004",
    "EXP-5": "run-20260105-000000-000005",
}
METRIC = {"P1": "exact", "P2": "repair", "P3": "schema", "P4": "suppress", "P5": "logprob"}
METRIC["P6"] = "fix"
FEATURE = {
    "P1": "f_p1_exact_gap",
    "P2": "f_p2_repair_gap",
    "P3": "f_p3_schema_gap",
    "P4": "f_p4_suppress_gap",
    "P5": "f_p5_logprob_gap",
    "P6": "f_p6_fix_gap",
}
FAMILIES_OF = {"schema": ("P1", "P3", "P5"), "parser": ("P1", "P2"), "decoding": ("P1", "P4", "P6")}
CREATED = datetime(2026, 1, 5, tzinfo=UTC)


@dataclass(frozen=True)
class SyntheticModel:
    model_id: str
    lineage: str
    param_b: float


DEFAULT_MODELS = (
    SyntheticModel("syn_qwen_small", "qwen", 1.7),
    SyntheticModel("syn_qwen_large", "qwen", 4.0),
    SyntheticModel("syn_llama", "llama", 3.0),
    SyntheticModel("syn_gemma", "gemma", 1.0),
    SyntheticModel("syn_smollm", "smollm", 3.0),
    SyntheticModel("syn_phi", "phi", 3.8),
)


@dataclass(frozen=True)
class SyntheticSpec:
    """``signal`` scales how strongly probe features follow the planted Δ; 0 means no signal."""

    seed: int = SEED
    models: tuple[SyntheticModel, ...] = DEFAULT_MODELS
    signal: float = 1.0
    repeat_flip: float = 0.04
    include_p5: bool = True
    effect_size: tuple[float, float] = (0.18, 0.32)
    class_weights: tuple[float, float, float] = (0.35, 0.35, 0.30)
    interaction_size: float = 0.10
    worlds: tuple[str, ...] = field(default=CORE)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _task_id(world: str, split: str, index: int) -> str:
    return f"{world}-{split}-{index:03d}"


def _clip(p: float) -> float:
    return min(0.98, max(0.02, p))


class _Generator:
    def __init__(self, spec: SyntheticSpec) -> None:
        self.spec = spec
        self.rng = np.random.default_rng(spec.seed)
        self.prompts = prompts_sha256({"synthetic": "Harness-Probe synthetic data"})
        sampling = SamplingConfig(
            temperature=0.0, top_p=1.0, top_k=0, max_tokens=512, seed_policy="task_seed"
        )
        self.provenance: dict[str, dict[str, Any]] = {}
        for model in spec.models:
            key = comparability_key(
                ComparabilityInputs(
                    model_sha256=_sha(model.model_id),
                    prompts_sha256=self.prompts,
                    sampling=sampling,
                    llama_cpp_build="b13368",
                    ctx_per_slot=4096,
                    cache_type_k="q8_0",
                    cache_type_v="q8_0",
                    flash_attn=True,
                )
            )
            self.provenance[model.model_id] = {
                "llama_cpp_build": "b13368",
                "server_fingerprint": _sha("synthetic-fingerprint-" + model.model_id),
                "comparability_key": key,
                "ctx_per_slot": 4096,
                "slots": 2,
                "cache_type_k": "q8_0",
                "cache_type_v": "q8_0",
                "machine_id": "synthetic",
                "git_commit": "0" * 40,
                "contract_version": 1,
                "prompts_sha256": self.prompts,
                "execution_mode": "real_inference",
                "hardware_profile": "laptop_6gb",
                "runtime_profile": "laptop_6gb",
            }
        self.created = 0
        self.planted: dict[tuple[str, str], dict[str, float]] = {}
        self.episodes: list[dict[str, Any]] = []
        self.probes: list[dict[str, Any]] = []

    def _stamp(self) -> datetime:
        self.created += 1
        return CREATED + timedelta(milliseconds=self.created)

    def _common(self, model: SyntheticModel) -> dict[str, Any]:
        row = {"lineage": model.lineage, "param_b": model.param_b}
        row |= self.provenance[model.model_id]
        row["created_at"] = self._stamp()
        return row

    # Planted parameters

    def plant(self) -> None:
        low, high = self.spec.effect_size
        for model in self.spec.models:
            for world in self.spec.worlds:
                cell: dict[str, float] = {"p_a": float(self.rng.uniform(0.25, 0.75))}
                for mechanism in MECHANISMS:
                    kind = int(self.rng.choice(3, p=self.spec.class_weights))
                    size = float(self.rng.uniform(low, high))
                    cell[mechanism] = (size, 0.0, -size)[kind]
                size = self.spec.interaction_size
                cell["interaction"] = float(self.rng.uniform(-size, size))
                self.planted[(model.model_id, world)] = cell

    # Episodes

    def _episode(
        self,
        model: SyntheticModel,
        world: str,
        split: str,
        index: int,
        config: str,
        replicate: int,
        exp_id: str,
        success: bool,
    ) -> None:
        rng = self.rng
        template = index % TEMPLATES
        tier = TIER_OF_TEMPLATE[template]
        targets = tier
        gold_steps = (1, 3, 5)[tier - 1]
        reason: str | None = None
        if not success:
            reason = str(
                rng.choice(
                    [
                        "goal_unmet",
                        "side_effect",
                        "format_budget",
                        "step_limit",
                        "context_overflow",
                    ],
                    p=[0.5, 0.15, 0.15, 0.15, 0.05],
                )
            )
        abnormal = reason in ("format_budget", "step_limit", "context_overflow")
        matched = targets if reason in (None, "side_effect") else int(rng.integers(0, targets))
        if abnormal:
            matched = int(rng.integers(0, targets + 1))
        steps = {"step_limit": 8, "format_budget": int(rng.integers(2, 8))}.get(
            reason or "", gold_steps + 1 + int(rng.integers(0, 2))
        )
        steps = min(steps, 8)
        format_errors = 2 if reason == "format_budget" else int(rng.integers(0, 2))
        finish_length = 1 if reason == "context_overflow" else 0
        key = {
            "model_id": model.model_id,
            "slice_id": world,
            "split": split,
            "task_id": _task_id(world, split, index),
            "config_id": config,
            "replicate_id": replicate,
        }
        row = {"episode_id": canonical_sha256(key)} | key
        row |= {
            "run_id": RUN_IDS[exp_id],
            "exp_id": exp_id,
            "task_seed": SEED_BASE[split] + 100 * WORLD_INDEX[world] + index,
            "tier": tier,
            "template_id": f"{world}-t{template:02d}",
            "success": success,
            "failure_reason": reason,
            "terminated_properly": not abnormal,
            "targets_matched": matched,
            "targets_total": targets,
            "side_effect_count": 1 if reason == "side_effect" else 0,
            "steps": steps,
            "format_errors": format_errors,
            "tool_errors": int(rng.integers(0, 2)),
            "cache_hits": 0,
            "steps_on_gold_prefix": int(rng.integers(0, min(steps, gold_steps) + 1)),
            "finish_stop": steps - finish_length,
            "finish_length": finish_length,
            "prompt_tokens": steps * int(rng.integers(700, 1100)),
            "completion_tokens": steps * int(rng.integers(30, 90)),
            "wall_ms": steps * int(rng.integers(800, 2500)),
        }
        self.episodes.append(row | self._common(model))

    def episodes_for(self, model: SyntheticModel, world: str) -> None:
        cell = self.planted[(model.model_id, world)]
        p_a = cell["p_a"]
        latent = self.rng.uniform(size=N_CALIB)
        first = [bool(u < p_a) for u in latent]
        flips = self.rng.uniform(size=N_CALIB) < self.spec.repeat_flip
        second = [s != bool(f) for s, f in zip(first, flips, strict=True)]
        for replicate, outcomes in enumerate((first, second)):
            for index, success in enumerate(outcomes):
                self._episode(model, world, "calib", index, "H0", replicate, "EXP-2", success)
        probability = {"H0": p_a} | {B_CONFIG[m]: _clip(p_a + cell[m]) for m in MECHANISMS}
        probability["inter_PB_DB"] = _clip(
            p_a + cell["parser"] + cell["decoding"] + cell["interaction"]
        )
        latent = self.rng.uniform(size=N_EVAL)
        for config in ("H0", "schema_B", "parser_B", "decoding_B", "inter_PB_DB"):
            exp_id = "EXP-4" if config == "inter_PB_DB" else "EXP-3"
            for index in range(N_EVAL):
                success = bool(latent[index] < probability[config])
                self._episode(model, world, "eval", index, config, 0, exp_id, success)

    # Probes

    @staticmethod
    def prefix_kinds() -> list[str]:
        """20 early, 25 middle (tasks with 3 or more gold steps) and 15 completion prefixes."""
        tiers = [TIER_OF_TEMPLATE[i % TEMPLATES] for i in range(N_PROBE)]
        kinds = ["early"] * N_PROBE
        middle = [i for i in range(N_PROBE) if tiers[i] >= 2][:25]
        for i in middle:
            kinds[i] = "middle"
        rest = [i for i in range(N_PROBE) if kinds[i] == "early"]
        for i in rest[:15]:
            kinds[i] = "completion"
        return kinds

    def _probe(
        self,
        model: SyntheticModel,
        world: str,
        index: int,
        kind: str,
        family: str,
        config: str,
        value: float,
        parsed_ok: bool | None,
        matches_gold: bool | None,
        source: tuple[str, str] | None,
    ) -> None:
        rng = self.rng
        mechanism = {"H0": None} | {v: k for k, v in B_CONFIG.items()}
        task = _task_id(world, "probe", index)
        derived = source is not None
        scored = family == "P5"
        if derived:
            finish, tokens_in, tokens_out, reply = None, 0, 0, None
        elif scored:
            finish, reply = None, None
            tokens_in, tokens_out = int(rng.integers(500, 900)), int(rng.integers(12, 40))
        else:
            finish = "stop" if rng.uniform() > 0.02 else "length"
            tokens_in, tokens_out = int(rng.integers(500, 900)), int(rng.integers(15, 70))
            reply = (
                '{"type":"call","tool":"synthetic_tool","args":{}}'
                if parsed_ok
                else "synthetic unparseable reply"
            )
        row = {
            "model_id": model.model_id,
            "slice_id": world,
            "task_id": task,
            "prefix_id": f"{task}-p00",
            "family": family,
            "config_id": config,
            "replicate_id": 0,
            "run_id": RUN_IDS["EXP-5"],
            "prefix_kind": kind,
            "mechanism": mechanism[config],
            "state": "A" if config == "H0" else "B",
            "metric_name": METRIC[family],
            "value": value,
            "parsed_ok": parsed_ok,
            "matches_gold": matches_gold,
            "finish_reason": finish,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "from_cache": False,
            "raw_reply": reply,
            "source_family": source[0] if source else None,
            "source_config_id": source[1] if source else None,
        }
        self.probes.append(row | self._common(model))

    def probes_for(self, model: SyntheticModel, world: str) -> None:
        rng, cell, signal = self.rng, self.planted[(model.model_id, world)], self.spec.signal
        kinds = self.prefix_kinds()
        tool = [i for i in range(N_PROBE) if kinds[i] != "completion"]
        families = (
            ("P1", "P2", "P3", "P4", "P5", "P6")
            if self.spec.include_p5
            else ("P1", "P2", "P3", "P4", "P6")
        )

        def chance(family: str, mechanism: str | None, base: float) -> float:
            if mechanism is None:
                return base
            return _clip(base + signal * cell[mechanism] + float(rng.normal(0, 0.03)))

        for family in families:
            prefixes = tool if family in ("P1", "P3", "P5", "P6") else list(range(N_PROBE))
            base = float(rng.uniform(0.3, 0.8))
            latent = {i: float(rng.uniform()) for i in prefixes}
            if family == "P5":
                shift = signal * cell["schema"] * 0.4
                for i in prefixes:
                    # Mean log-probability per token, never above 0 (CT-4 §4.1).
                    a = -float(rng.uniform(0.5, 2.5))
                    b = min(a + shift + float(rng.normal(0, 0.05)), 0.0)
                    self._probe(model, world, i, kinds[i], "P5", "H0", a, None, None, None)
                    self._probe(model, world, i, kinds[i], "P5", "schema_B", b, None, None, None)
                continue
            configs = {
                "P1": ("H0", "decoding_B"),
                "P2": ("H0",),
                "P3": ("H0", "schema_B"),
                "P4": ("H0", "decoding_B"),
                "P6": ("H0", "decoding_B"),
            }[family]
            mech_of = {"H0": None, "schema_B": "schema", "decoding_B": "decoding"}
            for config in configs:
                p = chance(family, mech_of[config], base)
                for i in prefixes:
                    self._item(model, world, i, kinds[i], family, config, latent[i] < p, None)
            if family in ("P1", "P2"):
                p = chance(family, "parser", base)
                for i in prefixes:
                    source = (family, "H0")
                    self._item(model, world, i, kinds[i], family, "parser_B", latent[i] < p, source)
        # P1 schema_B reuses P3's schema_B request: the same reply, so the same outcome.
        reused = {
            r["task_id"]: r["matches_gold"]
            for r in self.probes
            if r["model_id"] == model.model_id
            and r["slice_id"] == world
            and r["family"] == "P3"
            and r["config_id"] == "schema_B"
        }
        for i in tool:
            hit = bool(reused[_task_id(world, "probe", i)])
            self._item(model, world, i, kinds[i], "P1", "schema_B", hit, ("P3", "schema_B"))

    def _item(
        self,
        model: SyntheticModel,
        world: str,
        index: int,
        kind: str,
        family: str,
        config: str,
        success: bool,
        source: tuple[str, str] | None,
    ) -> None:
        parsed_ok = success or bool(self.rng.uniform() < 0.6)
        matches = success if family in ("P1", "P3", "P6") else None
        if family == "P2":
            parsed_ok = success
        self._probe(
            model, world, index, kind, family, config, float(success), parsed_ok, matches, source
        )


def _table(schema: dict[str, Any], dataset: str, rows: list[dict[str, Any]]) -> pa.Table:
    arrow = {
        "string": pa.string(),
        "enum": pa.string(),
        "integer": pa.int64(),
        "number": pa.float64(),
        "boolean": pa.bool_(),
        "timestamp": pa.timestamp("ms", tz="UTC"),
    }
    columns = columns_of(schema, dataset)
    fields = [pa.field(c["name"], arrow[c["type"]], nullable=c["nullable"]) for c in columns]
    key = schema["datasets"][dataset]["key"]
    ordered = sorted(rows, key=lambda r: tuple(r[k] for k in key))
    return pa.Table.from_pylist(ordered, schema=pa.schema(fields))


def _wins(rows: Sequence[dict[str, Any]]) -> int:
    return sum(bool(r["success"]) for r in rows)


def known_answers(gen: _Generator) -> dict[str, Any]:
    """Expected results, by direct counting over the generated rows (CT-5 §5.1 rules)."""
    by_cell: dict[tuple[str, str, str, str, int], list[dict[str, Any]]] = {}
    for row in gen.episodes:
        cell = (
            row["model_id"],
            row["slice_id"],
            row["split"],
            row["config_id"],
            row["replicate_id"],
        )
        by_cell.setdefault(cell, []).append(row)
    spec = gen.spec
    # Every rate and difference is one division of integer counts, so the answers are exact.
    repeats = [
        abs(
            _wins(by_cell[(m.model_id, w, "calib", "H0", 1)])
            - _wins(by_cell[(m.model_id, w, "calib", "H0", 0)])
        )
        / N_CALIB
        for m in spec.models
        for w in spec.worlds
    ]
    p90 = float(np.percentile(repeats, 90, method="linear"))
    tau = max(0.05, p90)
    units, interactions = [], []
    for model in spec.models:
        for world in spec.worlds:
            arm = {
                c: sorted(
                    by_cell[(model.model_id, world, "eval", c, 0)], key=lambda r: r["task_id"]
                )
                for c in ("H0", "schema_B", "parser_B", "decoding_B", "inter_PB_DB")
            }
            wins = {c: _wins(rows) for c, rows in arm.items()}
            s_a = wins["H0"] / N_EVAL
            for mechanism in MECHANISMS:
                b_rows = arm[B_CONFIG[mechanism]]
                s_b = wins[B_CONFIG[mechanism]] / N_EVAL
                delta = (wins[B_CONFIG[mechanism]] - wins["H0"]) / N_EVAL
                diffs = [
                    int(b["success"]) - int(a["success"])
                    for a, b in zip(arm["H0"], b_rows, strict=True)
                ]
                se = float(np.std(diffs, ddof=1)) / math.sqrt(len(diffs))
                distance = abs(delta - tau)
                if se == 0:
                    reliable: bool | None = distance > 0
                elif distance > 2.6 * se:
                    reliable = True
                elif distance < 1.3 * se:
                    reliable = False
                else:
                    reliable = None
                sign = "help" if delta > tau else "hurt" if delta < -tau else "neutral"
                best = max(s_a, s_b - tau)
                units.append(
                    {
                        "unit_id": f"{model.model_id}-{world}-{mechanism}",
                        "model_id": model.model_id,
                        "slice_id": world,
                        "mechanism": mechanism,
                        "lineage": model.lineage,
                        "param_b": model.param_b,
                        "n_tasks": len(diffs),
                        "s_a": s_a,
                        "s_b": s_b,
                        "delta": delta,
                        "w": int(delta > tau),
                        "sign": sign,
                        "regret_A": best - s_a,
                        "regret_B": best - (s_b - tau),
                        "label_reliable_expected": reliable,
                        "planted_delta": gen.planted[(model.model_id, world)][mechanism],
                        "features": _features(gen.probes, model.model_id, world, mechanism),
                    }
                )
            k_a, k_p, k_d, k_i = (wins[c] for c in ("H0", "parser_B", "decoding_B", "inter_PB_DB"))
            s_p, s_d, s_i = k_p / N_EVAL, k_d / N_EVAL, k_i / N_EVAL
            interactions.append(
                {
                    "model_id": model.model_id,
                    "slice_id": world,
                    "s_a": s_a,
                    "s_parser": s_p,
                    "s_decoding": s_d,
                    "s_inter": s_i,
                    "delta_parser": (k_p - k_a) / N_EVAL,
                    "delta_decoding": (k_d - k_a) / N_EVAL,
                    "delta_inter": (k_i - k_a) / N_EVAL,
                    "interaction": (k_i - k_p - k_d + k_a) / N_EVAL,
                    "n_tasks": N_EVAL,
                }
            )
    return {
        "description": "Known answers for the synthetic dataset. Rules: CT-5 §5.1. "
        "label_reliable_expected is null where the bootstrap interval may fall either side "
        "of tau; features use the mean item value as Q (CT-4 §4.1).",
        "spec": asdict(spec),
        "tau": {
            "value": tau,
            "p90_abs_delta_repeat": p90,
            "cells": len(repeats),
            "percentile_method": "linear interpolation (numpy default)",
        },
        "units": units,
        "interactions": interactions,
    }


def _features(
    probes: list[dict[str, Any]], model: str, world: str, mechanism: str
) -> dict[str, float | None]:
    out: dict[str, float | None] = {}
    for family in ("P1", "P2", "P3", "P4", "P5", "P6"):
        rows = [
            r
            for r in probes
            if r["model_id"] == model and r["slice_id"] == world and r["family"] == family
        ]
        if family not in FAMILIES_OF[mechanism] or not rows:
            out[FEATURE[family]] = None
            continue
        a = [r["value"] for r in rows if r["config_id"] == "H0"]
        b = [r["value"] for r in rows if r["config_id"] == B_CONFIG[mechanism]]
        out[FEATURE[family]] = sum(b) / len(b) - sum(a) / len(a)
    return out


def generate(out_dir: Path, spec: SyntheticSpec | None = None) -> dict[str, Any]:
    """Write the dataset and return the manifest."""
    spec = spec or SyntheticSpec()
    schema = load_schema()
    gen = _Generator(spec)
    gen.plant()
    for model in spec.models:
        for world in spec.worlds:
            gen.episodes_for(model, world)
    for model in spec.models:
        for world in spec.worlds:
            gen.probes_for(model, world)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {}
    for dataset, rows in (("episodes", gen.episodes), ("probes", gen.probes)):
        name = schema["datasets"][dataset]["file"]
        path = out_dir / name
        pq.write_table(_table(schema, dataset, rows), path, compression="zstd")
        files[name] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "rows": len(rows)}
    rows = gen.episodes + gen.probes
    manifest = {
        "files": files,
        "contract_version": 1,
        "run_ids": sorted({r["run_id"] for r in rows}),
        "comparability_keys": {m: p["comparability_key"] for m, p in gen.provenance.items()},
        "prompts_sha256": sorted({r["prompts_sha256"] for r in rows}),
        "execution_modes": sorted({r["execution_mode"] for r in rows}),
        "created_at": CREATED.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "git_commit": "0" * 40,
        "synthetic": True,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    answers = known_answers(gen)
    (out_dir / "answers.json").write_text(json.dumps(answers, indent=1) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python -m hp_analysis.synthetic <out_dir>")
    print(json.dumps(generate(Path(sys.argv[1]))["files"], indent=2))

"""Record checks on CT-4 datasets, driven by ``contracts/fixtures/ct4/schema.json``.

The same schema file serves Sachin's export tests (Implementation plan Z-4). This module is the
Python side: the checks analysis repeats at start (CT-5 §5.1) and the record rules of
``hp validate`` that need no configuration file (CT-4 §4.5). It reports every failure in one pass
and never repairs data (CT-1 §13).

Codes are those of CT-1 §13, CT-4 §5 and CT-5 §6. Two failures have no code in the contracts, an
unexpected column and a column of the wrong logical type; they are reported as
``ANL_INPUT_INVALID``, the code analysis stops with.
"""

import json
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyarrow as pa

from hp_inference.canonical import canonical_sha256

SCHEMA_PATH = Path(__file__).resolve().parents[3] / "contracts" / "fixtures" / "ct4" / "schema.json"
_EXAMPLES = 3


@dataclass(frozen=True)
class Finding:
    code: str
    dataset: str
    detail: str


def load_schema(path: Path = SCHEMA_PATH) -> dict[str, Any]:
    schema: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return schema


def columns_of(schema: Mapping[str, Any], dataset: str) -> list[dict[str, Any]]:
    spec = schema["datasets"][dataset]
    columns: list[dict[str, Any]] = list(spec["columns"])
    if spec["provenance"]:
        columns += [dict(c, provenance=True) for c in schema["provenance"]]
    return columns


def _type_ok(kind: str, arrow: pa.DataType) -> bool:
    if pa.types.is_dictionary(arrow):
        arrow = arrow.value_type
    if kind in ("string", "enum"):
        return bool(pa.types.is_string(arrow) or pa.types.is_large_string(arrow))
    if kind == "integer":
        return bool(pa.types.is_integer(arrow))
    if kind == "number":
        return bool(pa.types.is_integer(arrow) or pa.types.is_floating(arrow))
    if kind == "boolean":
        return bool(pa.types.is_boolean(arrow))
    if kind == "timestamp":
        return bool(pa.types.is_timestamp(arrow)) and arrow.tz in ("UTC", "Etc/UTC", "+00:00")
    raise ValueError(f"unknown logical type {kind}")


def _whole_milliseconds(column: pa.ChunkedArray) -> bool:
    unit = column.type.unit
    per_ms = {"s": 0, "ms": 1, "us": 1_000, "ns": 1_000_000}[unit]
    if per_ms <= 1:
        return True
    ticks = column.cast(pa.int64()).to_pylist()
    return all(t % per_ms == 0 for t in ticks if t is not None)


class _Report:
    def __init__(self, dataset: str) -> None:
        self.dataset = dataset
        self.rows: dict[tuple[str, str], list[str]] = defaultdict(list)

    def add(self, code: str, what: str, example: object = None) -> None:
        self.rows[(code, what)].append("" if example is None else str(example))

    def findings(self) -> list[Finding]:
        out = []
        for (code, what), examples in self.rows.items():
            shown = [e for e in examples if e][:_EXAMPLES]
            detail = what if not shown else f"{what}: {len(examples)} rows, e.g. {shown}"
            out.append(Finding(code, self.dataset, detail))
        return out


def check_table(schema: Mapping[str, Any], dataset: str, table: pa.Table) -> list[Finding]:
    """Column set, types, nulls, enums, identifier formats, keys and the dataset's row rules."""
    report = _Report(dataset)
    columns = columns_of(schema, dataset)
    expected = {c["name"] for c in columns}
    for name in table.column_names:
        if name not in expected:
            report.add("ANL_INPUT_INVALID", f"unexpected column {name}")
    usable: set[str] = set()
    for column in columns:
        name, provenance = column["name"], column.get("provenance", False)
        null_code = "REC_PROVENANCE_MISSING" if provenance else "REC_COLUMN_NULL"
        if name not in table.column_names:
            report.add(null_code, f"missing column {name}")
            continue
        data = table.column(name)
        if not _type_ok(column["type"], data.type):
            report.add("ANL_INPUT_INVALID", f"column {name} is {data.type}, not {column['type']}")
            continue
        if not column["nullable"] and data.null_count:
            report.add(null_code, f"null in column {name}")
        if column["type"] == "timestamp" and not _whole_milliseconds(data):
            report.add("ANL_INPUT_INVALID", f"column {name} has sub-millisecond values")
        if column["type"] == "timestamp":
            continue
        usable.add(name)
        values = data.to_pylist()
        if column["type"] == "enum":
            allowed = set(schema["enums"][column["enum"]])
            for value in values:
                if value is not None and value not in allowed:
                    report.add("CFG_UNKNOWN_ENUM", f"column {name}", value)
        if "format" in column:
            pattern = re.compile(schema["formats"][column["format"]])
            for value in values:
                if value is not None and not pattern.match(value):
                    report.add("REC_ID_INVALID", f"column {name}", value)
    rows = table.select([c for c in table.column_names if c in usable]).to_pylist()
    key = schema["datasets"][dataset]["key"]
    if set(key) <= usable:
        seen: set[tuple[object, ...]] = set()
        for row in rows:
            value = tuple(row[k] for k in key)
            if value in seen:
                report.add("REC_PK_DUPLICATE", "duplicate logical key", value)
            seen.add(value)
    if dataset == "episodes":
        _episode_rules(schema, rows, usable, report)
    if dataset == "probes":
        _probe_rules(schema, rows, usable, report)
    return report.findings()


def _episode_rules(
    schema: Mapping[str, Any], rows: list[dict[str, Any]], usable: set[str], report: _Report
) -> None:
    key = schema["datasets"]["episodes"]["key"]
    if set(key) | {"episode_id"} <= usable:
        for row in rows:
            if row["episode_id"] != canonical_sha256({k: row[k] for k in key}):
                report.add("REC_ID_INVALID", "episode_id does not match its logical key", row)
    if {"success", "failure_reason", "terminated_properly"} <= usable:
        abnormal = set(schema["abnormal_failure_reasons"])
        for row in rows:
            if (row["failure_reason"] is None) != row["success"]:
                report.add(
                    "REC_COLUMN_NULL", "failure_reason must be null exactly when success is true"
                )
            if row["failure_reason"] in abnormal and row["terminated_properly"]:
                report.add(
                    "REC_COLUMN_NULL", "terminated_properly must be false after an abnormal end"
                )


def _probe_rules(
    schema: Mapping[str, Any], rows: list[dict[str, Any]], usable: set[str], report: _Report
) -> None:
    s4 = set(schema["s4_slices"])
    if "slice_id" in usable:
        for row in rows:
            if row["slice_id"] in s4:
                report.add("REC_S4_PROBE", "probe row with an S4 slice_id", row["slice_id"])
    if {"family", "config_id", "state", "mechanism"} <= usable:
        for row in rows:
            family, config = row["family"], row["config_id"]
            if config not in schema["probe_configs"].get(family, []):
                report.add("REC_CONFIG_ID_INVALID", f"{config} is not used by {family}")
                continue
            mapping = schema["config_mechanism"][config]
            if (row["state"], row["mechanism"]) != (mapping["state"], mapping["mechanism"]):
                report.add("REC_CONFIG_ID_INVALID", f"state or mechanism disagree with {config}")
    needed = {"source_family", "source_config_id", "tokens_in", "tokens_out", "from_cache"}
    identity = ["model_id", "slice_id", "task_id", "prefix_id", "replicate_id"]
    if needed | set(identity) | {"family", "config_id"} <= usable:
        present = {(*(r[k] for k in identity), r["family"], r["config_id"]) for r in rows}
        derived = {
            (d["family"], d["config_id"]): (d["source_family"], d["source_config_id"])
            for d in schema["derived_rows"]
        }
        for row in rows:
            source = (row["source_family"], row["source_config_id"])
            if source == (None, None):
                continue
            own = (row["family"], row["config_id"])
            if derived.get(own) != source:
                report.add("REC_REFERENCE_MISSING", f"{own} cannot be derived from {source}")
                continue
            if row["tokens_in"] or row["tokens_out"] or row["from_cache"]:
                report.add("REC_REFERENCE_MISSING", "derived row with tokens or from_cache = true")
            if (*(row[k] for k in identity), *source) not in present:
                report.add("REC_REFERENCE_MISSING", "derived row without its source row", own)


def check_invariants(tables: Mapping[str, pa.Table]) -> list[Finding]:
    """The invariants analysis re-verifies across ``episodes`` and ``probes`` (CT-5 §5.1)."""
    findings: list[Finding] = []
    per_model: dict[str, dict[str, set[object]]] = defaultdict(lambda: defaultdict(set))
    prompts: set[object] = set()
    for dataset, table in tables.items():
        names = set(table.column_names)
        if "execution_mode" in names:
            mock = sum(1 for v in table.column("execution_mode").to_pylist() if v == "mock")
            if mock:
                findings.append(Finding("REC_MOCK_IN_COLLECTION", dataset, f"{mock} mock rows"))
        if "prompts_sha256" in names:
            prompts.update(table.column("prompts_sha256").to_pylist())
        for field in ("comparability_key", "param_b"):
            if {"model_id", field} <= names:
                for model, value in zip(
                    table.column("model_id").to_pylist(),
                    table.column(field).to_pylist(),
                    strict=True,
                ):
                    per_model[field][model].add(value)
    codes = {"comparability_key": "CMP_KEY_MISMATCH", "param_b": "REC_PARAM_B_CONFLICT"}
    for field, models in per_model.items():
        for model, values in sorted(models.items()):
            if len(values) > 1:
                findings.append(Finding(codes[field], "episodes+probes", f"{model}: {field}"))
    if len(prompts) > 1:
        findings.append(Finding("CMP_PROMPT_MISMATCH", "episodes+probes", f"{len(prompts)} values"))
    return findings


def codes(findings: Iterable[Finding]) -> set[str]:
    return {f.code for f in findings}

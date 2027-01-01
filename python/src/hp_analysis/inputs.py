"""Loading analysis input (CT-5 §5.1, CT-4 §4.3).

Analysis reads only Parquet and its manifests. It opens a file only after its SHA-256 matches the
manifest, never opens ``episode_turns.parquet``, reads ``param_b`` and ``lineage`` only from the
data (CT-1 D-4), and re-verifies the record rules and invariants before computing anything. Any
failure stops the analysis with ``ANL_INPUT_INVALID`` and lists every finding.

An export holds ``manifest.json``. ``hp freeze`` writes ``data/freeze/MANIFEST.json`` (CT-4 §4.5).
The dataset is frozen when that file exists and lists the same SHA-256 for every file the analysis
reads (CT-5 §5.1). Both use the field names of ``contracts/fixtures/ct4/synthetic/manifest.json``.
"""

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from hp_analysis.records import Finding, check_invariants, check_table, load_schema

READS = ("episodes", "probes")
CONTRACT_VERSION = 1


class AnalysisError(Exception):
    def __init__(self, code: str, message: str, findings: list[Finding] | None = None) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.findings = findings or []


@dataclass
class Dataset:
    location: Path
    frozen: bool
    checksums: dict[str, str]
    tables: dict[str, pa.Table]
    rows: dict[str, list[dict[str, Any]]] = field(default_factory=dict)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _is_frozen(freeze_manifest: Path, checksums: dict[str, str]) -> bool:
    """Whether the freeze manifest exists and lists exactly the files that were read."""
    if not freeze_manifest.is_file():
        return False
    files = json.loads(freeze_manifest.read_text(encoding="utf-8")).get("files", {})
    return all(files.get(name, {}).get("sha256") == sha for name, sha in checksums.items())


def load_dataset(location: Path, freeze_manifest: Path) -> Dataset:
    manifest_path = location / "manifest.json"
    if not manifest_path.is_file():
        raise AnalysisError("ANL_INPUT_INVALID", f"no manifest in {location}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("contract_version") != CONTRACT_VERSION:
        raise AnalysisError("ANL_INPUT_INVALID", "unsupported contract_version in the manifest")
    schema = load_schema()
    findings: list[Finding] = []
    checksums: dict[str, str] = {}
    tables: dict[str, pa.Table] = {}
    for dataset in READS:
        name = schema["datasets"][dataset]["file"]
        entry = manifest.get("files", {}).get(name)
        path = location / name
        if entry is None or not path.is_file():
            findings.append(
                Finding("ANL_INPUT_INVALID", dataset, f"{name} missing or not in the manifest")
            )
            continue
        actual = _sha256(path)
        if actual != entry.get("sha256"):
            findings.append(Finding("MRG_CHECKSUM_MISMATCH", dataset, f"{name} SHA-256 differs"))
            continue
        checksums[name] = actual
        table = pq.read_table(path)
        if table.num_rows != entry.get("rows"):
            findings.append(
                Finding("ANL_INPUT_INVALID", dataset, f"{name} row count differs from the manifest")
            )
        tables[dataset] = table
        findings += check_table(schema, dataset, table)
    if not findings:
        findings += check_invariants(tables)
    if findings:
        raise AnalysisError("ANL_INPUT_INVALID", f"{len(findings)} input findings", findings)
    frozen = _is_frozen(freeze_manifest, checksums)
    checksums[manifest_path.name] = _sha256(manifest_path)
    if frozen:
        checksums["freeze/MANIFEST.json"] = _sha256(freeze_manifest)
    dataset_ = Dataset(location, frozen, checksums, tables)
    for name, table in tables.items():
        columns = [c for c in table.column_names if c != "created_at"]
        dataset_.rows[name] = table.select(columns).to_pylist()
    return dataset_

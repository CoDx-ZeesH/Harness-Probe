"""`configs/models.yaml` against CT-1 §11.1 (R0-Z8; the models.yaml part of CT1-T13).

Only this test reads the registry. The service and analysis never do (CT-1 D-4): Java owns the
file and passes the expected SHA-256 to the `model_verify` job.
"""

import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, get_args

import pytest
import yaml

from hp_inference.contract_types import Lineage

REGISTRY = Path(__file__).resolve().parents[2] / "configs" / "models.yaml"
FIELDS = {"model_id", "role", "gguf_file", "sha256", "lineage", "param_b"}
ROLES = {"primary", "reserve", "candidate"}
MODEL_ID = re.compile(r"^[a-z0-9_-]{1,64}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")


def registry_errors(document: Any, *, roster_lock: bool = False) -> list[tuple[str, str]]:
    """Every problem in one pass, as (code, detail), using the CT-1 §13 codes."""
    if not isinstance(document, dict) or document.get("schema_version") != 1:
        return [("CFG_SCHEMA_INVALID", "schema_version must be 1")]
    if set(document) != {"schema_version", "models"} or not isinstance(document["models"], list):
        return [("CFG_SCHEMA_INVALID", "the file has exactly schema_version and models")]
    errors: list[tuple[str, str]] = []
    for index, model in enumerate(document["models"]):
        where = f"models[{index}]"
        if not isinstance(model, dict) or set(model) != FIELDS:
            errors.append(("CFG_SCHEMA_INVALID", f"{where} must have exactly {sorted(FIELDS)}"))
            continue
        if not isinstance(model["model_id"], str) or not MODEL_ID.match(model["model_id"]):
            errors.append(("CFG_SCHEMA_INVALID", f"{where}.model_id"))
        if model["role"] not in ROLES:
            errors.append(("CFG_UNKNOWN_ENUM", f"{where}.role"))
        gguf = model["gguf_file"]
        if not isinstance(gguf, str) or not gguf or "/" in gguf or "\\" in gguf:
            errors.append(("CFG_SCHEMA_INVALID", f"{where}.gguf_file must be a bare file name"))
        if not isinstance(model["sha256"], str) or not SHA256.match(model["sha256"]):
            errors.append(("CFG_SCHEMA_INVALID", f"{where}.sha256"))
        if model["lineage"] not in get_args(Lineage.__value__):
            errors.append(("CFG_UNKNOWN_ENUM", f"{where}.lineage"))
        size = model["param_b"]
        if isinstance(size, bool) or not isinstance(size, int | float) or not math.isfinite(size):
            errors.append(("CFG_SCHEMA_INVALID", f"{where}.param_b must be a number"))
        elif size <= 0:
            errors.append(("CFG_SCHEMA_INVALID", f"{where}.param_b must be positive"))
    models = [m for m in document["models"] if isinstance(m, dict) and set(m) == FIELDS]
    for field in ("model_id", "sha256", "gguf_file"):
        for value, count in Counter(str(m[field]) for m in models).items():
            if count > 1:
                errors.append(("CFG_DUPLICATE_ID", f"{field} {value}"))
    if roster_lock:
        roles = Counter(m["role"] for m in models)
        if roles["primary"] != 6 or roles["reserve"] != 2 or roles["candidate"]:
            errors.append(("CFG_SCHEMA_INVALID", f"roster needs 6 primary, 2 reserve: {roles}"))
        if len({m["lineage"] for m in models}) < 4:
            errors.append(("CFG_SCHEMA_INVALID", "roster needs at least 4 lineages"))
    return errors


def _entry(n: int, **changes: Any) -> dict[str, Any]:
    entry = {
        "model_id": f"model_{n}",
        "role": "candidate",
        "gguf_file": f"model_{n}.gguf",
        "sha256": f"{n:064x}",
        "lineage": "qwen",
        "param_b": 1.5,
    }
    return entry | changes


def _codes(models: list[dict[str, Any]], **options: bool) -> list[str]:
    return [code for code, _ in registry_errors({"schema_version": 1, "models": models}, **options)]


def test_ct1_t13_committed_registry_is_valid_before_roster_lock() -> None:
    document = yaml.safe_load(REGISTRY.read_text(encoding="utf-8"))
    assert registry_errors(document) == []
    models = document["models"]
    assert {m["role"] for m in models} == {"candidate"}
    # Enough lineages for a roster of 6 + 2 across at least 4 (CT-1 §11).
    assert len({m["lineage"] for m in models}) >= 4
    assert len(models) >= 8


def test_ct1_t13_field_rules() -> None:
    assert _codes([_entry(1)]) == []
    assert _codes([_entry(1, role="spare")]) == ["CFG_UNKNOWN_ENUM"]
    assert _codes([_entry(1, lineage="mistral")]) == ["CFG_UNKNOWN_ENUM"]
    assert _codes([_entry(1, model_id="Model-A")]) == ["CFG_SCHEMA_INVALID"]
    assert _codes([_entry(1, sha256="AB" * 32)]) == ["CFG_SCHEMA_INVALID"]
    assert _codes([_entry(1, gguf_file="models/a.gguf")]) == ["CFG_SCHEMA_INVALID"]
    for size in (True, "1.5", 0, -1, float("nan")):
        assert _codes([_entry(1, param_b=size)]) == ["CFG_SCHEMA_INVALID"]
    extra = _entry(1) | {"repo": "x/y"}
    assert _codes([extra]) == ["CFG_SCHEMA_INVALID"]
    missing = _entry(1)
    del missing["sha256"]
    assert _codes([missing]) == ["CFG_SCHEMA_INVALID"]


@pytest.mark.parametrize(
    "document",
    [None, {"models": []}, {"schema_version": 2, "models": []}, {"schema_version": 1}],
)
def test_ct1_t13_file_level_rules(document: Any) -> None:
    assert [code for code, _ in registry_errors(document)] == ["CFG_SCHEMA_INVALID"]


def test_ct1_t13_duplicates_and_all_errors_in_one_pass() -> None:
    twin = _entry(2, model_id="model_1", sha256=_entry(1)["sha256"])
    assert _codes([_entry(1), twin]) == ["CFG_DUPLICATE_ID", "CFG_DUPLICATE_ID"]
    assert _codes([_entry(1, role="x", lineage="y")]) == ["CFG_UNKNOWN_ENUM", "CFG_UNKNOWN_ENUM"]


def test_roster_lock_rules() -> None:
    lineages = ["qwen", "llama", "gemma", "phi", "qwen", "llama", "gemma", "smollm"]
    roles = ["primary"] * 6 + ["reserve"] * 2
    roster = [
        _entry(n, role=r, lineage=lin)
        for n, (r, lin) in enumerate(zip(roles, lineages, strict=True))
    ]
    assert _codes(roster, roster_lock=True) == []
    assert _codes([*roster, _entry(9)], roster_lock=True) == ["CFG_SCHEMA_INVALID"]
    narrow = [m | {"lineage": "qwen" if n % 2 else "llama"} for n, m in enumerate(roster)]
    assert _codes(narrow, roster_lock=True) == ["CFG_SCHEMA_INVALID"]

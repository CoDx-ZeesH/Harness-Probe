"""CT1-T08, T10 and T15 hashing (Python side), against the shared golden vectors."""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from hp_inference.canonical import (
    ComparabilityInputs,
    EpisodeKey,
    canonical_decimal,
    canonical_json,
    canonical_sha256,
    comparability_key,
    episode_id,
    prompts_sha256,
)

FIXTURES = Path(__file__).parents[2] / "contracts" / "fixtures" / "ct1"
GOLDEN: dict[str, Any] = json.loads((FIXTURES / "golden_vectors.json").read_text("utf-8"))


def vectors(section: str) -> list[Any]:
    return [pytest.param(v, id=v["id"]) for v in GOLDEN[section]]


def base_inputs() -> dict[str, Any]:
    result: dict[str, Any] = json.loads(json.dumps(GOLDEN["comparability_key"][0]["input"]))
    return result


@pytest.mark.parametrize(
    "section", ["canonical_json", "prompts_sha256", "comparability_key", "episode_id"]
)
def test_golden_vectors_are_self_consistent(section: str) -> None:
    for vector in GOLDEN[section]:
        digest = hashlib.sha256(vector["canonical"].encode("utf-8")).hexdigest()
        assert vector["sha256"] == digest


@pytest.mark.parametrize("vector", vectors("canonical_json"))
def test_ct1_t10_canonical_json(vector: dict[str, Any]) -> None:
    assert canonical_json(vector["input"]) == vector["canonical"]
    assert canonical_sha256(vector["input"]) == vector["sha256"]


@pytest.mark.parametrize("value", [0.0, {"a": [1.5]}, {1: "a"}, (1,), "\ud800", {"\ud800": 1}])
def test_ct1_t10_canonical_json_rejects(value: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        canonical_json(value)


def test_ct1_t10_canonical_decimal() -> None:
    for vector in GOLDEN["canonical_decimal"]:
        assert canonical_decimal(vector["input"]) == vector["encoded"]
    for vector in GOLDEN["canonical_decimal_rejected"]:
        with pytest.raises(ValueError, match="six fractional digits"):
            canonical_decimal(vector["input"])
    with pytest.raises(ValueError, match="finite"):
        canonical_decimal(float("nan"))
    with pytest.raises(TypeError):
        canonical_decimal(True)


@pytest.mark.parametrize("vector", vectors("comparability_key"))
def test_ct1_t10_comparability_key(vector: dict[str, Any]) -> None:
    assert comparability_key(ComparabilityInputs(**vector["input"])) == vector["sha256"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("model_sha256", "c" * 64),
        ("prompts_sha256", "c" * 64),
        ("llama_cpp_build", "b0001"),
        ("ctx_per_slot", 1),
        ("cache_type_k", "f16"),
        ("cache_type_v", "f16"),
        ("flash_attn", False),
    ],
)
def test_ct1_t10_every_listed_input_changes_the_key(field: str, value: object) -> None:
    base = base_inputs()
    changed = comparability_key(ComparabilityInputs(**{**base, field: value}))
    assert changed != comparability_key(ComparabilityInputs(**base))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("temperature", 0.5),
        ("top_p", 0.5),
        ("top_k", 1),
        ("max_tokens", 1),
        ("seed_policy", "x"),
        ("extra", {"a": 1}),
    ],
)
def test_ct1_t10_every_sampling_field_changes_the_key(field: str, value: object) -> None:
    base = base_inputs()
    changed = {**base, "sampling": {**base["sampling"], field: value}}
    assert comparability_key(ComparabilityInputs(**changed)) != comparability_key(
        ComparabilityInputs(**base)
    )


@pytest.mark.parametrize(
    "field", ["slots", "gpu_layers", "machine_id", "hardware_profile", "runtime_profile"]
)
def test_ct1_t10_excluded_fields_cannot_reach_the_key(field: str) -> None:
    with pytest.raises(ValidationError):
        ComparabilityInputs(**{**base_inputs(), field: "x"})


def test_ct1_t10_unconfirmed_max_tokens_cannot_be_hashed() -> None:
    base = base_inputs()
    base["sampling"]["max_tokens"] = None
    with pytest.raises(ValidationError):
        ComparabilityInputs(**base)


@pytest.mark.parametrize("vector", vectors("prompts_sha256"))
def test_ct1_t08_prompts_hash(vector: dict[str, Any]) -> None:
    components = vector["input"]
    assert prompts_sha256(components) == vector["sha256"]
    assert prompts_sha256(dict(reversed(components.items()))) == vector["sha256"]
    for name in components:
        assert prompts_sha256({**components, name: "changed"}) != vector["sha256"]


@pytest.mark.parametrize("vector", vectors("episode_id"))
def test_ct1_t15_episode_id(vector: dict[str, Any]) -> None:
    assert episode_id(EpisodeKey(**vector["input"])) == vector["sha256"]

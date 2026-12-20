"""CT1-T01, T14 and T15 (Python side)."""

import json
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, TypeAliasType, get_args

import pytest
from pydantic import TypeAdapter, ValidationError

from hp_inference import contract_types as ct

FIXTURES = Path(__file__).parents[2] / "contracts" / "fixtures" / "ct1"
GOLDEN: dict[str, Any] = json.loads((FIXTURES / "golden_vectors.json").read_text("utf-8"))

ENUMS: dict[str, TypeAliasType] = {
    "split": ct.Split,
    "state": ct.State,
    "mechanism": ct.Mechanism,
    "config_id": ct.ConfigId,
    "execution_mode": ct.ExecutionMode,
    "slice_id": ct.SliceId,
    "lineage": ct.Lineage,
    "failure_reason": ct.FailureReason,
}
IDENTIFIERS: dict[str, TypeAliasType] = {
    "exp_id": ct.ExpId,
    "run_id": ct.RunId,
    "analysis_id": ct.AnalysisId,
    "task_id": ct.TaskId,
    "prefix_id": ct.PrefixId,
    "model_id": ct.ModelId,
    "unit_id": ct.UnitId,
    "episode_id": ct.EpisodeId,
}


def accepts(alias: TypeAliasType, value: object) -> bool:
    try:
        adapter: TypeAdapter[Any] = TypeAdapter(alias)  # type: ignore[arg-type]
        adapter.validate_python(value, strict=True)
    except ValidationError:
        return False
    return True


def test_ct1_t01_every_enum_is_covered() -> None:
    assert set(GOLDEN["enums"]) - {"status"} == set(ENUMS)
    assert set(GOLDEN["identifiers"]) - {"status"} == set(IDENTIFIERS)


@pytest.mark.parametrize("name", ENUMS)
def test_ct1_t01_enum_parity(name: str) -> None:
    assert list(get_args(ENUMS[name].__value__)) == GOLDEN["enums"][name]


@pytest.mark.parametrize("name", ENUMS)
def test_ct1_t01_enum_matching_is_exact(name: str) -> None:
    value = GOLDEN["enums"][name][0]
    assert accepts(ENUMS[name], value)
    assert not accepts(ENUMS[name], value.swapcase())
    assert not accepts(ENUMS[name], value + " ")
    assert not accepts(ENUMS[name], None)


@pytest.mark.parametrize("name", IDENTIFIERS)
def test_ct1_t15_identifier_formats(name: str) -> None:
    for value in GOLDEN["identifiers"][name]["valid"]:
        assert accepts(IDENTIFIERS[name], value), value
    for value in GOLDEN["identifiers"][name]["invalid"]:
        assert not accepts(IDENTIFIERS[name], value), value


def test_ct1_t14_timestamp_is_utc_with_milliseconds() -> None:
    moment = datetime(2026, 12, 18, 9, 30, 15, 123999, UTC)
    assert ct.format_timestamp(moment) == "2026-12-18T09:30:15.123Z"
    india = moment.astimezone(timezone(timedelta(hours=5, minutes=30)))
    assert ct.format_timestamp(india) == "2026-12-18T09:30:15.123Z"
    assert ct.format_timestamp(moment.replace(microsecond=0)).endswith(":15.000Z")
    assert accepts(ct.Timestamp, ct.now_timestamp())


def test_ct1_t14_naive_timestamp_is_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        ct.format_timestamp(datetime(2026, 12, 18))

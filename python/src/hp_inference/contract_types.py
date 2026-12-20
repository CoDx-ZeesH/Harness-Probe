"""CT-1 enums (section 5), identifier formats (4.1) and timestamps (3).

Values are matched exactly. Unknown values are rejected, never mapped or defaulted.
"""

from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

CONTRACT_VERSION = 1

type Split = Literal["calib", "probe", "eval", "s4"]
type State = Literal["A", "B"]
type Mechanism = Literal["schema", "parser", "decoding"]
type ConfigId = Literal["H0", "schema_B", "parser_B", "decoding_B", "inter_PB_DB"]
type ExecutionMode = Literal["mock", "real_inference"]
type SliceId = Literal[
    "w1_files",
    "w2_calendar",
    "w3_inventory",
    "w4_ledger",
    "ood_hospital",
    "ood_smarthome",
    "smoke_toy",
    "bfcl_mt",
]
type Lineage = Literal["qwen", "llama", "gemma", "smollm", "phi"]
type FailureReason = Literal[
    "format_budget", "step_limit", "context_overflow", "goal_unmet", "side_effect"
]

_SLICE = (
    "(w1_files|w2_calendar|w3_inventory|w4_ledger|ood_hospital|ood_smarthome|smoke_toy|bfcl_mt)"
)
_TASK = f"{_SLICE}-(calib|probe|eval|s4)-[0-9]{{3}}"
_STAMP = "[0-9]{8}-[0-9]{6}-[0-9a-f]{6}"

type ExpId = Annotated[str, Field(pattern="^EXP-[0-9]$")]
type RunId = Annotated[str, Field(pattern=f"^run-{_STAMP}$")]
type AnalysisId = Annotated[str, Field(pattern=f"^an-{_STAMP}$")]
type TaskId = Annotated[str, Field(pattern=f"^{_TASK}$")]
type PrefixId = Annotated[str, Field(pattern=f"^{_TASK}-p[0-9]{{2}}$")]
type ModelId = Annotated[str, Field(pattern="^[a-z0-9_-]{1,64}$")]
type UnitId = Annotated[
    str, Field(pattern=f"^[a-z0-9_-]{{1,64}}-{_SLICE}-(schema|parser|decoding)$")
]
type Sha256Hex = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
type EpisodeId = Sha256Hex
type Timestamp = Annotated[
    str,
    Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z$"),
]


class ContractModel(BaseModel):
    """Base for contract types: strict, immutable, unknown fields rejected (CT-1 section 14)."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class ResponseModel(BaseModel):
    """Base for responses. Their schema stays open: receivers ignore unknown response fields, so
    adding one is a compatible change (CT-3 section 4.3)."""

    model_config = ConfigDict(strict=True, extra="ignore", frozen=True, protected_namespaces=())


def format_timestamp(moment: datetime) -> str:
    """ISO-8601 UTC with a Z suffix and millisecond precision (truncated)."""
    if moment.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    utc = moment.astimezone(UTC).replace(tzinfo=None)
    return utc.isoformat(timespec="milliseconds") + "Z"


def now_timestamp() -> str:
    return format_timestamp(datetime.now(UTC))

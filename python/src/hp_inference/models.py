"""Request and response models (CT-3 sections 3.2 and 3.3). They generate ``inference.yaml``."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from hp_inference.contract_types import (
    ContractModel,
    ModelId,
    ResponseModel,
    Sha256Hex,
    Timestamp,
)

type RequestId = Annotated[
    str,
    Field(
        pattern="^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
        description="Java-generated UUID, echoed unchanged.",
    ),
]


class RequestModel(ContractModel):
    """Unknown request fields are rejected."""

    model_config = ConfigDict(
        strict=True, extra="forbid", frozen=True, allow_inf_nan=False, protected_namespaces=()
    )


# Runtime control


class LaunchFacts(BaseModel):
    """Facts of one concrete server. Exactly the fingerprint inputs (C3-D-1)."""

    model_sha256: Sha256Hex
    llama_cpp_build: str = Field(description="`release_tag` of `llama_cpp.lock`.")
    llama_cpp_version: str = Field(description="`version_string` of `llama_cpp.lock`.")
    slots: int = Field(ge=1)
    ctx_per_slot: int = Field(ge=1)
    cache_type_k: str
    cache_type_v: str
    flash_attn: bool
    gpu_layers: int | Literal["all"]


class AttachRequest(LaunchFacts, RequestModel):
    """Every fact is the value Java expects of the running server."""

    request_id: RequestId
    model_id: ModelId
    model_path: str = Field(min_length=1, description="Path of the GGUF file Java launched.")


class AttachResponse(LaunchFacts, ResponseModel):
    request_id: RequestId
    model_id: ModelId
    server_fingerprint: Sha256Hex
    unverified_settings: list[str] = Field(
        description=(
            "Request fields the running server does not expose. For these the values Java "
            "declared at launch were accepted."
        )
    )


class DetachRequest(RequestModel):
    request_id: RequestId


class DetachResponse(ResponseModel):
    request_id: RequestId


class HealthResponse(ResponseModel):
    request_id: RequestId
    status: Literal["ok"]
    contract_version: int
    timestamp: Timestamp


class AttachedServer(ResponseModel):
    model_id: ModelId
    server_fingerprint: Sha256Hex
    slots: int
    ctx_per_slot: int


class GpuMemory(ResponseModel):
    used_mb: int
    total_mb: int


class StatusResponse(ResponseModel):
    request_id: RequestId
    status: Literal["ok"]
    contract_version: int
    attached_server: AttachedServer | None
    busy_slots: int = Field(description="Generation calls this service has in flight.")
    tokens_per_second: float | None = Field(
        description="Generation rate of the last completed call on the attached server."
    )
    gpu_memory: GpuMemory | None = Field(description="Not measured in v0: always null.")


# Generation


class Message(RequestModel):
    role: Literal["system", "user", "assistant"]
    content: str


class NoConstraint(RequestModel):
    kind: Literal["none"]


class JsonSchemaConstraint(RequestModel):
    kind: Literal["json_schema"]
    json_schema: dict[str, Any]


class GbnfConstraint(RequestModel):
    kind: Literal["gbnf"]
    gbnf: str = Field(
        min_length=1,
        description="Not empty: `llama-server` would ignore it and reply without a constraint.",
    )


type Constraint = Annotated[
    NoConstraint | JsonSchemaConstraint | GbnfConstraint, Field(discriminator="kind")
]


class Sampling(RequestModel):
    temperature: float
    top_p: float
    top_k: int
    seed: int
    max_tokens: int = Field(ge=1)


class GenerateRequest(RequestModel):
    request_id: RequestId
    model_id: ModelId
    messages: list[Message] = Field(min_length=1)
    constraint: Constraint
    sampling: Sampling
    timeout_s: float | None = Field(
        default=None, gt=0, description="Defaults to the service setting (provisional: 120 s)."
    )


# Scoring


class ScoreSampling(RequestModel):
    seed: int | None = Field(
        default=None, description="Passed on as received. It does not change the values."
    )


class ScoreRequest(RequestModel):
    request_id: RequestId
    model_id: ModelId
    messages: list[Message] = Field(
        min_length=1, description="Post-fold messages up to where the answer would begin."
    )
    target_text: str = Field(
        min_length=1,
        description=(
            "The canonical gold call. Tokenised by the loaded model as plain text: text that "
            "looks like a special token is not one."
        ),
    )
    sampling: ScoreSampling | None = None


class ScoredToken(ResponseModel):
    token_id: int
    token: str = Field(description="Text piece of the token.")
    logprob: float = Field(description="Never null.")


class ScoreResponse(ResponseModel):
    request_id: RequestId
    tokens: list[ScoredToken] = Field(description="One entry per token of `target_text`, in order.")
    logprob_kind: Literal["unconstrained"]
    prompt_tokens: int
    server_fingerprint: Sha256Hex


class Timings(ResponseModel):
    """As reported by `llama-server`. Null when not reported."""

    prompt_ms: float | None
    prompt_per_second: float | None
    predicted_ms: float | None
    predicted_per_second: float | None


class GenerateResponse(ResponseModel):
    request_id: RequestId
    text: str = Field(description="The raw reply, unchanged. May be partial on `error`.")
    finish_reason: Literal["stop", "length", "error"]
    prompt_tokens: int | None = Field(description="Null only when `finish_reason` is `error`.")
    completion_tokens: int | None = Field(description="Null only when `finish_reason` is `error`.")
    timings: Timings
    server_fingerprint: Sha256Hex
    cached_prompt_tokens: int | None = Field(
        default=None, description="Absent when `llama-server` does not report it."
    )

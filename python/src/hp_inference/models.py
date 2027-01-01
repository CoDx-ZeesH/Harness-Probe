"""Request and response models (CT-3 sections 3.2 and 3.3). They generate ``inference.yaml``."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from hp_inference.contract_types import (
    AnalysisId,
    ContractModel,
    ModelId,
    ResponseModel,
    Sha256Hex,
    Timestamp,
)
from hp_inference.errors import AnalysisErrorCode, ErrorCode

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


class TurnReply(ResponseModel):
    """One model turn: the response of ``/v1/generate`` and the reply of a batch item."""

    text: str = Field(description="The raw reply, unchanged. May be partial on `error`.")
    finish_reason: Literal["stop", "length", "error"]
    prompt_tokens: int | None = Field(description="Null only when `finish_reason` is `error`.")
    completion_tokens: int | None = Field(description="Null only when `finish_reason` is `error`.")
    timings: Timings
    server_fingerprint: Sha256Hex
    cached_prompt_tokens: int | None = Field(
        default=None, description="Absent when `llama-server` does not report it."
    )


class GenerateResponse(TurnReply):
    request_id: RequestId


# Jobs (CT-3 section 3.4). Inputs and results are information in the contract: the field names
# here are implementer-defined unless CT-3 names them.

type JobType = Literal["generate_batch", "analysis", "model_verify", "model_smoke"]
type JobState = Literal["queued", "running", "succeeded", "failed", "cancelled"]
type CacheType = Literal["f32", "f16", "bf16", "q8_0", "q4_0", "q4_1", "iq4_nl", "q5_0", "q5_1"]


class BatchItem(RequestModel):
    item_key: str = Field(
        min_length=1, max_length=256, description="Java's key for the item, echoed in its result."
    )
    messages: list[Message] = Field(min_length=1)
    constraint: Constraint
    sampling: Sampling


class GenerateBatchJob(RequestModel):
    """Single-turn probe items (CT-4). Each item is executed like one `/v1/generate` call."""

    request_id: RequestId
    type: Literal["generate_batch"]
    model_id: ModelId
    items: list[BatchItem] = Field(min_length=1)
    item_timeout_s: float | None = Field(
        default=None,
        gt=0,
        description="The job's own timeout per item. Defaults to the service setting (120 s).",
    )

    @model_validator(mode="after")
    def _unique_keys(self) -> "GenerateBatchJob":
        keys = [item.item_key for item in self.items]
        if len(set(keys)) != len(keys):
            raise ValueError("item_key values must be unique within a job")
        return self


class ModelVerifyJob(RequestModel):
    """Verify a GGUF against the registry and the runtime profile (CT-3 section 3.4)."""

    request_id: RequestId
    type: Literal["model_verify"]
    model_id: ModelId
    model_path: str = Field(min_length=1, description="Absolute path of the GGUF file.")
    model_sha256: Sha256Hex = Field(description="The `sha256` of the model in `models.yaml`.")
    slots: int = Field(ge=1)
    ctx_per_slot: int = Field(ge=1)
    cache_type_k: CacheType
    cache_type_v: CacheType
    gpu_layers: int | Literal["all"]

    @field_validator("gpu_layers")
    @classmethod
    def _non_negative(cls, value: int | str) -> int | str:
        if isinstance(value, int) and value < 0:
            raise ValueError("gpu_layers must not be negative")
        return value


class ModelSmokeJob(RequestModel):
    """Readiness smoke of the attached server with the given model."""

    request_id: RequestId
    type: Literal["model_smoke"]
    model_id: ModelId


class AnalysisJob(RequestModel):
    """One `hp_analysis` run (CT-5 section 5.1). It reads `parquet/` and writes
    `analysis/<analysis_id>/`, both in the service's data directory. The seed (20261102), the
    bootstrap draws (10,000) and the headline m (60) are fixed and cannot be sent."""

    request_id: RequestId
    type: Literal["analysis"]
    kind: Literal["calibration", "main"] = Field(
        description="`calibration` computes and locks the noise floor; `main` uses it."
    )
    roster: list[ModelId] = Field(
        min_length=1,
        description="The primary model IDs, each once. Python never reads `models.yaml`.",
    )
    tau_analysis_id: AnalysisId | None = Field(
        default=None,
        description=(
            "`main` only: the calibration analysis that locked the noise floor, for the same "
            "roster. Without it the job fails with `ANL_TAU_NOT_LOCKED`."
        ),
    )

    @model_validator(mode="after")
    def _consistent(self) -> "AnalysisJob":
        if len(set(self.roster)) != len(self.roster):
            raise ValueError("roster lists a model twice")
        if self.kind == "calibration" and self.tau_analysis_id is not None:
            raise ValueError("tau_analysis_id is for a main analysis")
        return self


type JobRequest = Annotated[
    GenerateBatchJob | AnalysisJob | ModelVerifyJob | ModelSmokeJob, Field(discriminator="type")
]


class CancelJobRequest(RequestModel):
    request_id: RequestId


class JobError(ResponseModel):
    code: ErrorCode
    message: str


class JobFailure(ResponseModel):
    code: ErrorCode | AnalysisErrorCode = Field(
        description="An API code, or for an `analysis` job also an `ANL_*` code of CT-5."
    )
    message: str


class JobProgress(ResponseModel):
    done: int = Field(description="Batch: items attempted. Other jobs: steps finished.")
    total: int


class JobSubmitted(ResponseModel):
    request_id: RequestId
    job_id: str
    state: JobState
    created_at: Timestamp


class JobStatus(ResponseModel):
    request_id: RequestId
    job_id: str
    type: JobType
    state: JobState
    progress: JobProgress
    created_at: Timestamp
    started_at: Timestamp | None
    finished_at: Timestamp | None
    error: JobFailure | None = Field(description="Set only when `state` is `failed`.")


class BatchItemResult(ResponseModel):
    item_key: str
    status: Literal["completed", "failed"]
    reply: TurnReply | None = Field(description="Set when `status` is `completed`.")
    error: JobError | None = Field(description="Set when `status` is `failed`.")


class GenerateBatchResult(ResponseModel):
    type: Literal["generate_batch"]
    total_items: int = Field(description="Items submitted.")
    reported_items: int = Field(
        description="Items attempted. A failed or cancelled job reports fewer than it was given."
    )
    offset: int
    next_offset: int | None = Field(description="Offset of the next page. Null on the last page.")
    items: list[BatchItemResult] = Field(description="In submission order.")


class GgufInfo(ResponseModel):
    n_layers: int
    n_kv_heads: int
    head_dim: int
    n_ctx_train: int
    chat_template: str | None


class VramEstimate(ResponseModel):
    """Provisional until the Week-6 benchmark (R3-Z1)."""

    weights_bytes: int
    kv_cache_bytes: int
    overhead_bytes: int
    total_bytes: int


class SmokeCheck(ResponseModel):
    name: str
    passed: bool
    detail: str


class ModelVerifyResult(ResponseModel):
    type: Literal["model_verify"]
    model_id: ModelId
    model_sha256: Sha256Hex = Field(description="SHA-256 of the file as read.")
    sha256_matches: bool = Field(description="False means `MODEL_HASH_MISMATCH` (CT-1).")
    metadata: GgufInfo
    supports_system_role: bool | None = Field(
        description="Null when the GGUF has no chat template or it cannot be rendered."
    )
    vram_estimate: VramEstimate
    readiness: list[SmokeCheck] = Field(
        description="Readiness smoke of the attached server. Passed when every check passed."
    )


class ModelSmokeResult(ResponseModel):
    type: Literal["model_smoke"]
    model_id: ModelId
    passed: bool
    checks: list[SmokeCheck]


class AnalysisResult(ResponseModel):
    type: Literal["analysis"]
    analysis_id: AnalysisId = Field(description="Names the directory with the tables.")
    manifest: dict[str, Any] = Field(
        description="The content of `analysis_manifest.json` (CT-5 section 5.1)."
    )


type JobResult = Annotated[
    GenerateBatchResult | AnalysisResult | ModelVerifyResult | ModelSmokeResult,
    Field(discriminator="type"),
]


class JobResultResponse(ResponseModel):
    request_id: RequestId
    job_id: str
    state: JobState
    result: JobResult

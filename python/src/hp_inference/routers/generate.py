"""One model turn and P5 scoring (CT-3 section 3.3)."""

from fastapi import APIRouter

from hp_inference.models import GenerateRequest, GenerateResponse, ScoreRequest, ScoreResponse
from hp_inference.routers import RuntimeDep, error_responses

router = APIRouter(tags=["inference"])


@router.post(
    "/v1/generate",
    operation_id="generate",
    response_model_exclude_unset=True,
    responses=error_responses(
        "ATTACH_MISMATCH",
        "CONTEXT_OVERFLOW",
        "CONSTRAINT_REJECTED",
        "BUSY",
        "SERVER_UNREACHABLE",
        "TIMEOUT",
    ),
)
async def generate(body: GenerateRequest, runtime: RuntimeDep) -> GenerateResponse:
    """Execute one model turn. No parsing, caching, queueing or retries."""
    return await runtime.generate(body)


@router.post(
    "/v1/score",
    operation_id="score",
    responses=error_responses(
        "ATTACH_MISMATCH", "CONTEXT_OVERFLOW", "BUSY", "SERVER_UNREACHABLE", "TIMEOUT"
    ),
)
async def score(body: ScoreRequest, runtime: RuntimeDep) -> ScoreResponse:
    """Unconstrained log-probability of each token of `target_text` (probe P5).

    `CONTEXT_OVERFLOW` when the prompt and the target together exceed `ctx_per_slot`.
    `INTERNAL_ERROR` when a token gets no value: never null (P5 check T1). With build b13368 this
    happens when `target_text` contains a character split across tokens. The service timeout
    applies (provisional: 120 s).
    """
    return await runtime.score(body)

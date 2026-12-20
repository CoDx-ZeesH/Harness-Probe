"""One model turn (CT-3 section 3.3)."""

from fastapi import APIRouter

from hp_inference.models import GenerateRequest, GenerateResponse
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

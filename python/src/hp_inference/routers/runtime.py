"""Health, status, attach and detach (CT-3 section 3.2)."""

from fastapi import APIRouter

from hp_inference.contract_types import CONTRACT_VERSION, now_timestamp
from hp_inference.models import (
    AttachRequest,
    AttachResponse,
    DetachRequest,
    DetachResponse,
    HealthResponse,
    StatusResponse,
)
from hp_inference.routers import RequestIdQuery, RuntimeDep, error_responses

router = APIRouter(tags=["runtime"])


@router.get("/v1/health", operation_id="getHealth", responses=error_responses())
async def health(request_id: RequestIdQuery) -> HealthResponse:
    """Liveness and contract version of this service."""
    return HealthResponse(
        request_id=request_id,
        status="ok",
        contract_version=CONTRACT_VERSION,
        timestamp=now_timestamp(),
    )


@router.get("/v1/runtime/status", operation_id="getRuntimeStatus", responses=error_responses())
async def status(request_id: RequestIdQuery, runtime: RuntimeDep) -> StatusResponse:
    """Attached server and telemetry. Makes no call to `llama-server`."""
    return StatusResponse(
        request_id=request_id,
        status="ok",
        contract_version=CONTRACT_VERSION,
        attached_server=runtime.attached,
        busy_slots=runtime.in_flight,
        tokens_per_second=runtime.tokens_per_second,
        gpu_memory=None,
    )


@router.post(
    "/v1/runtime/attach",
    operation_id="attachRuntime",
    responses=error_responses("ATTACH_MISMATCH", "SERVER_UNREACHABLE"),
)
async def attach(body: AttachRequest, runtime: RuntimeDep) -> AttachResponse:
    """Wait for `llama-server`, verify it and return its fingerprint.

    A failed attach leaves no server attached. The readiness wait is 60 s (provisional) and does
    not include hashing the model file.
    """
    return await runtime.attach(body)


@router.post("/v1/runtime/detach", operation_id="detachRuntime", responses=error_responses())
async def detach(body: DetachRequest, runtime: RuntimeDep) -> DetachResponse:
    """Mark no server attached. Idempotent."""
    await runtime.detach()
    return DetachResponse(request_id=body.request_id)

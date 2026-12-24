"""Jobs (CT-3 section 3.4)."""

import json
from collections.abc import AsyncIterator
from typing import Annotated, cast

from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import StreamingResponse

from hp_inference.jobs import JobRunner, result_page
from hp_inference.models import (
    CancelJobRequest,
    JobRequest,
    JobResultResponse,
    JobStatus,
    JobSubmitted,
)
from hp_inference.routers import RequestIdQuery, error_responses

router = APIRouter(tags=["jobs"])


def _runner(request: Request) -> JobRunner:
    return cast(JobRunner, request.app.state.jobs)


@router.post("/v1/jobs", operation_id="submitJob", responses=error_responses())
async def submit(body: JobRequest, request: Request) -> JobSubmitted:
    """Submit a job. One job runs at a time, in submission order; the others wait in `queued`.

    A retried submit may create a second job (derived rule 6.2).
    """
    job = await _runner(request).submit(body)
    return JobSubmitted(
        request_id=body.request_id, job_id=job.job_id, state=job.state, created_at=job.created_at
    )


@router.get("/v1/jobs/{job_id}", operation_id="getJob", responses=error_responses("NOT_FOUND"))
async def status(job_id: str, request_id: RequestIdQuery, request: Request) -> JobStatus:
    """State, progress, timestamps and any error. Jobs are kept while the service runs."""
    return _runner(request).get(job_id).status(request_id)


@router.get(
    "/v1/jobs/{job_id}/events",
    operation_id="getJobEvents",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": (
                "`text/event-stream`. Each event has `id:` (its sequence number, increasing from "
                "1), `event:` (`state`, `progress` or `log`) and `data:` (JSON with `seq`, "
                "`timestamp`, `type` and `payload`). The first event is the `queued` state. "
                "Payloads: state `{state, error?}`, progress `{done, total}`, log `{message}`. "
                "Every event is kept while the job exists. The stream ends after the final state "
                "event."
            ),
            "content": {"text/event-stream": {"schema": {"type": "string"}}},
        },
        **error_responses("NOT_FOUND"),
    },
)
async def events(
    job_id: str,
    request_id: RequestIdQuery,
    request: Request,
    last_event_id: Annotated[
        int | None,
        Header(ge=0, description="Resume after this sequence number (CT-5 derived 7.10)."),
    ] = None,
) -> StreamingResponse:
    job = _runner(request).get(job_id)

    async def stream() -> AsyncIterator[str]:
        async for event in job.stream(last_event_id or 0):
            data = {
                "seq": event.seq,
                "timestamp": event.timestamp,
                "type": event.type,
                "payload": event.payload,
            }
            yield f"id: {event.seq}\nevent: {event.type}\ndata: {json.dumps(data)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@router.get(
    "/v1/jobs/{job_id}/result",
    operation_id="getJobResult",
    response_model_exclude_unset=True,
    responses=error_responses("NOT_FOUND"),
)
async def result(
    job_id: str,
    request_id: RequestIdQuery,
    request: Request,
    offset: Annotated[int, Query(ge=0, description="`generate_batch` only.")] = 0,
    limit: Annotated[int, Query(ge=1, le=1000, description="`generate_batch` only.")] = 100,
) -> JobResultResponse:
    """The result of a finished job. `BAD_REQUEST` while it is unfinished, and for a
    `model_verify` or `model_smoke` job that failed or was cancelled: see its `error`.

    `generate_batch` results come in pages of items, in submission order. A failed or cancelled
    batch reports the items attempted before it ended.
    """
    job = _runner(request).get(job_id)
    page = result_page(job, offset, limit)
    return JobResultResponse(request_id=request_id, job_id=job.job_id, state=job.state, result=page)


@router.post(
    "/v1/jobs/{job_id}/cancel", operation_id="cancelJob", responses=error_responses("NOT_FOUND")
)
async def cancel(job_id: str, body: CancelJobRequest, request: Request) -> JobStatus:
    """`queued` or `running` becomes `cancelled`. A finished job keeps its final state."""
    runner = _runner(request)
    job = runner.get(job_id)
    await runner.cancel(job)
    return job.status(body.request_id)

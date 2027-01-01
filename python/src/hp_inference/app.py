"""FastAPI application: common rules of CT-3 section 3.1 and the routers."""

import hmac
import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers, QueryParams
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from hp_inference.contract_types import CONTRACT_VERSION
from hp_inference.errors import ApiError
from hp_inference.jobs import JobRunner
from hp_inference.routers import documented_headers, generate, jobs, runtime
from hp_inference.runtime import Runtime
from hp_inference.settings import Settings

log = logging.getLogger("hp_inference")

API_VERSION = "0.1.0"
DESCRIPTION = """\
Java to Python API of Harness-Probe (CT-3). OpenAPI v0, not yet frozen.

- `/v1/score` is kept provisionally (decided 2027-01-02): P5 checks T1, T3 and T5 are met, T2 and
  T4 are not run yet. If P5 is cut, the path is removed from this file. Send its requests one at a
  time, with no other request on the server.
- Jobs: `generate_batch`, `analysis`, `model_verify` and `model_smoke` are implemented.
  `bfcl_pilot` is added with `hp_bfcl`. One job runs at a time; job records and events are kept
  in memory while the service runs.
- Prediction and BFCL endpoints are added when they are implemented.
- The token is checked before the contract version, and both before the request itself.
- A missing or malformed `request_id`, or an unknown request field, is `BAD_REQUEST`.
- An unknown path, or a method a path does not support, is `NOT_FOUND`.
"""


def _error_response(error: ApiError, request_id: str | None) -> JSONResponse:
    return JSONResponse(error.envelope(request_id).model_dump(), status_code=error.http_status)


def _find_request_id(scope: Scope, body: bytes) -> str | None:
    """Best effort, so that even a rejected request gets its ``request_id`` echoed."""
    if scope["method"] == "GET":
        return QueryParams(scope["query_string"]).get("request_id")
    try:
        value = json.loads(body).get("request_id")
        value.encode("utf-8")
    except (ValueError, AttributeError, RecursionError):
        return None
    return value if isinstance(value, str) else None


class CommonRules:
    """Authentication, contract version, ``request_id`` and logging for every path."""

    def __init__(self, app: ASGIApp, api_token: str) -> None:
        self._app = app
        self._expected = f"Bearer {api_token}".encode()

    def _check(self, headers: Headers) -> ApiError | None:
        supplied = headers.get("authorization", "").encode("latin-1")
        if not hmac.compare_digest(supplied, self._expected):
            return ApiError("UNAUTHORIZED", "Missing or wrong bearer token")
        if headers.get("x-hp-contract") != str(CONTRACT_VERSION):
            return ApiError("CONTRACT_MISMATCH", f"X-HP-Contract must be {CONTRACT_VERSION}")
        return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        body = b""
        more = True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body += message.get("body", b"")
            more = message.get("more_body", False)

        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if replayed:
                return await receive()
            replayed = True
            return {"type": "http.request", "body": body, "more_body": False}

        status: int | None = None

        async def tracked_send(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        request_id = _find_request_id(scope, body)
        scope.setdefault("state", {})["request_id"] = request_id
        error = self._check(Headers(scope=scope))
        if error is not None:
            await _error_response(error, request_id)(scope, replay, tracked_send)
        else:
            try:
                await self._app(scope, replay, tracked_send)
            except Exception:
                log.exception("request_id=%r unexpected defect", request_id)
                if status is not None:
                    raise
                defect = ApiError("INTERNAL_ERROR", "Unexpected defect in the Python service")
                await _error_response(defect, request_id)(scope, replay, tracked_send)
        log.info("request_id=%r %s %r %s", request_id, scope["method"], scope["path"], status)


async def _on_api_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    request_id = request.state.request_id
    log.info("request_id=%r %s: %s", request_id, exc.code, exc.message)
    return _error_response(exc, request_id)


async def _on_invalid_request(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    errors = [
        {"location": ".".join(str(part) for part in e["loc"]), "message": e["msg"]}
        for e in exc.errors()
    ]
    error = ApiError("BAD_REQUEST", "The request violates the schema", {"errors": errors})
    return _error_response(error, request.state.request_id)


async def _on_http_exception(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, HTTPException)
    if exc.status_code in (404, 405):
        error = ApiError("NOT_FOUND", "No such endpoint")
    else:
        error = ApiError("BAD_REQUEST", "Malformed request")
    return _error_response(error, request.state.request_id)


class HpApp(FastAPI):
    def openapi(self) -> dict[str, Any]:
        """FastAPI documents its own 422 body, which this service never sends."""
        if self.openapi_schema is None:
            schema = super().openapi()
            for path in schema["paths"].values():
                for operation in path.values():
                    responses = operation["responses"]
                    if "HTTPValidationError" in json.dumps(responses.get("422", {})):
                        del responses["422"]
            for unused in ("HTTPValidationError", "ValidationError"):
                schema["components"]["schemas"].pop(unused, None)
            self.openapi_schema = schema
        return self.openapi_schema


def create_app(settings: Settings) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.runtime = Runtime(settings)
        app.state.jobs = JobRunner(app.state.runtime, settings)
        yield
        await app.state.jobs.aclose()
        await app.state.runtime.aclose()

    app = HpApp(
        title="hp-python inference API",
        version=API_VERSION,
        description=DESCRIPTION,
        lifespan=lifespan,
        # /openapi.json and the docs pages are not part of the contract.
        openapi_url=None,
        redirect_slashes=False,
        dependencies=[Depends(documented_headers)],
    )
    app.add_middleware(CommonRules, api_token=settings.api_token)
    app.add_exception_handler(ApiError, _on_api_error)
    app.add_exception_handler(RequestValidationError, _on_invalid_request)
    app.add_exception_handler(HTTPException, _on_http_exception)
    app.include_router(runtime.router)
    app.include_router(generate.router)
    app.include_router(jobs.router)
    return app

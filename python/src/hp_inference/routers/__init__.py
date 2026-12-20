"""HTTP routers and the pieces their declarations share."""

from typing import Annotated, Any, cast

from fastapi import Depends, Header, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from hp_inference.errors import ERROR_SPECS, ErrorCode, ErrorEnvelope
from hp_inference.models import RequestId
from hp_inference.runtime import Runtime


def get_runtime(request: Request) -> Runtime:
    return cast(Runtime, request.app.state.runtime)


def documented_headers(
    _token: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))],
    x_hp_contract: Annotated[str, Header(description="Contract major version: `1`.")],
) -> None:
    """Puts the required headers in the OpenAPI file. ``CommonRules`` in app.py enforces them."""


def error_responses(*codes: ErrorCode) -> dict[int | str, dict[str, Any]]:
    """Responses for the codes of one endpoint plus those every endpoint can return."""
    common: tuple[ErrorCode, ...] = (
        "BAD_REQUEST",
        "UNAUTHORIZED",
        "CONTRACT_MISMATCH",
        "INTERNAL_ERROR",
    )
    by_status: dict[int, list[str]] = {}
    for code in (*common, *codes):
        by_status.setdefault(ERROR_SPECS[code].http_status, []).append(f"`{code}`")
    return {
        status: {"model": ErrorEnvelope, "description": ", ".join(names)}
        for status, names in sorted(by_status.items())
    }


RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
RequestIdQuery = Annotated[RequestId, Query()]

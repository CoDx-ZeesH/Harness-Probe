"""The 11 API error codes and the error envelope (CT-3 section 3.1)."""

from typing import Any, Literal, NamedTuple

from pydantic import Field

from hp_inference.contract_types import ResponseModel

type ErrorCode = Literal[
    "BAD_REQUEST",
    "ATTACH_MISMATCH",
    "CONTEXT_OVERFLOW",
    "CONSTRAINT_REJECTED",
    "BUSY",
    "SERVER_UNREACHABLE",
    "TIMEOUT",
    "UNAUTHORIZED",
    "CONTRACT_MISMATCH",
    "NOT_FOUND",
    "INTERNAL_ERROR",
]

# Codes of a failed `analysis` job (CT-5 section 6). Never the code of an HTTP error response.
type AnalysisErrorCode = Literal["ANL_INPUT_INVALID", "ANL_TAU_NOT_LOCKED"]


class ErrorSpec(NamedTuple):
    http_status: int
    retryable: bool


ERROR_SPECS: dict[ErrorCode, ErrorSpec] = {
    "BAD_REQUEST": ErrorSpec(400, False),
    "ATTACH_MISMATCH": ErrorSpec(409, False),
    "CONTEXT_OVERFLOW": ErrorSpec(422, False),
    "CONSTRAINT_REJECTED": ErrorSpec(422, False),
    "BUSY": ErrorSpec(429, True),
    "SERVER_UNREACHABLE": ErrorSpec(503, True),
    "TIMEOUT": ErrorSpec(504, True),
    "UNAUTHORIZED": ErrorSpec(401, False),
    "CONTRACT_MISMATCH": ErrorSpec(400, False),
    "NOT_FOUND": ErrorSpec(404, False),
    "INTERNAL_ERROR": ErrorSpec(500, False),
}


class ErrorBody(ResponseModel):
    code: ErrorCode
    message: str
    retryable: bool
    details: dict[str, Any] = Field(
        description=(
            "BAD_REQUEST: `errors`, a list of {location, message} (absent when not applicable). "
            "ATTACH_MISMATCH: `mismatches`, a list of {field, expected, actual}; `actual` is null "
            "when the model file cannot be read. Every other code: empty."
        )
    )


class ErrorEnvelope(ResponseModel):
    request_id: str | None = Field(description="Echo of the request's. Null if it had none.")
    error: ErrorBody


class ApiError(Exception):
    def __init__(
        self, code: ErrorCode, message: str, details: dict[str, Any] | None = None
    ) -> None:
        super().__init__(message)
        self.code: ErrorCode = code
        self.message = message
        self.details = details or {}

    @property
    def http_status(self) -> int:
        return ERROR_SPECS[self.code].http_status

    def envelope(self, request_id: str | None) -> ErrorEnvelope:
        return ErrorEnvelope(
            request_id=request_id,
            error=ErrorBody(
                code=self.code,
                message=self.message,
                retryable=ERROR_SPECS[self.code].retryable,
                details=self.details,
            ),
        )


def attach_mismatch(message: str, mismatches: list[tuple[str, object, object]]) -> ApiError:
    return ApiError(
        "ATTACH_MISMATCH",
        message,
        {
            "mismatches": [
                {"field": name, "expected": expected, "actual": actual}
                for name, expected, actual in mismatches
            ]
        },
    )

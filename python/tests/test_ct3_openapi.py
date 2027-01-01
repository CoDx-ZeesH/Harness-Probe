"""CT3-T01 OpenApiDriftTest (Python side). The Java DTO half is Sachin's."""

from typing import Any

import yaml
from update_openapi import OPENAPI_FILE, generated_schema

COMMITTED: dict[str, Any] = yaml.safe_load(OPENAPI_FILE.read_text("utf-8"))


def operations() -> dict[str, Any]:
    return {
        f"{method.upper()} {path}": operation
        for path, methods in COMMITTED["paths"].items()
        for method, operation in methods.items()
    }


def test_ct3_t01_generated_schema_equals_the_committed_file() -> None:
    assert generated_schema() == COMMITTED, (
        "inference.yaml differs from the service. If the change is intended and reviewed, "
        "run: uv run tests/update_openapi.py"
    )


def test_ct3_t01_version_and_endpoints() -> None:
    assert COMMITTED["openapi"].startswith("3.1.")
    assert set(operations()) == {
        "GET /v1/health",
        "GET /v1/runtime/status",
        "POST /v1/runtime/attach",
        "POST /v1/runtime/detach",
        "POST /v1/generate",
        # Present until the P5 decision: removed if P5ScoringTest fails (CT-3 section 3.3).
        "POST /v1/score",
        "POST /v1/jobs",
        "GET /v1/jobs/{job_id}",
        "GET /v1/jobs/{job_id}/events",
        "GET /v1/jobs/{job_id}/result",
        "POST /v1/jobs/{job_id}/cancel",
    }


def test_ct3_t01_every_operation_documents_the_common_rules() -> None:
    for name, operation in operations().items():
        assert operation["security"] == [{"HTTPBearer": []}], name
        headers = {p["name"]: p["required"] for p in operation["parameters"] if p["in"] == "header"}
        expected = {"x-hp-contract": True}
        if name == "GET /v1/jobs/{job_id}/events":
            expected["last-event-id"] = False
        assert headers == expected, name
        for status, response in operation["responses"].items():
            if status != "200":
                (content,) = response["content"].values()
                assert content["schema"]["$ref"].endswith("/ErrorEnvelope"), (name, status)


def test_ct3_t01_no_framework_error_schema_leaks() -> None:
    assert "ValidationError" not in OPENAPI_FILE.read_text("utf-8")


def test_ct3_t01_references_resolve() -> None:
    def walk(node: object) -> None:
        if isinstance(node, dict):
            if isinstance(ref := node.get("$ref"), str):
                assert (
                    ref.removeprefix("#/components/schemas/") in COMMITTED["components"]["schemas"]
                )
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(COMMITTED)


def test_ct3_t01_requests_are_closed_and_responses_are_open() -> None:
    """Section 4.3: receivers ignore unknown response fields, so adding one is compatible."""
    schemas = COMMITTED["components"]["schemas"]
    closed = {name for name, s in schemas.items() if s.get("additionalProperties") is False}
    assert closed == {
        "AttachRequest",
        "DetachRequest",
        "GenerateRequest",
        "Message",
        "Sampling",
        "NoConstraint",
        "JsonSchemaConstraint",
        "GbnfConstraint",
        "ScoreRequest",
        "ScoreSampling",
        "GenerateBatchJob",
        "BatchItem",
        "AnalysisJob",
        "ModelVerifyJob",
        "ModelSmokeJob",
        "CancelJobRequest",
    }

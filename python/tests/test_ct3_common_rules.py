"""CT3-T02 CommonRulesTest, and the entry point."""

import itertools
import json
import logging
import os
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any, get_args

import httpx
import pytest
from conftest import HEADERS, TOKEN, Service
from pydantic import TypeAdapter

from hp_inference import contract_types, errors

RID = "6f1c2a3e-8c1d-4a52-9b7e-0d2f4b1a9c10"

ENDPOINTS = [
    ("GET", "/v1/health"),
    ("GET", "/v1/runtime/status"),
    ("POST", "/v1/runtime/attach"),
    ("POST", "/v1/runtime/detach"),
    ("POST", "/v1/generate"),
    ("GET", "/v1/unknown"),
]

# CT-3 section 3.1, written out so the test does not repeat the implementation.
CONTRACT_CODES = {
    "BAD_REQUEST": (400, False),
    "ATTACH_MISMATCH": (409, False),
    "CONTEXT_OVERFLOW": (422, False),
    "CONSTRAINT_REJECTED": (422, False),
    "BUSY": (429, True),
    "SERVER_UNREACHABLE": (503, True),
    "TIMEOUT": (504, True),
    "UNAUTHORIZED": (401, False),
    "CONTRACT_MISMATCH": (400, False),
    "NOT_FOUND": (404, False),
    "INTERNAL_ERROR": (500, False),
}


def send(
    service: Service, method: str, path: str, headers: dict[str, str], request_id: str = RID
) -> httpx.Response:
    with httpx.Client(base_url=service.http.base_url, verify=False) as bare:
        if method == "GET":
            return bare.get(path, params={"request_id": request_id}, headers=headers)
        return bare.post(path, json={"request_id": request_id}, headers=headers)


def assert_error(response: httpx.Response, code: str, request_id: str | None = RID) -> Any:
    status, retryable = CONTRACT_CODES[code]
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"request_id", "error"}
    assert body["request_id"] == request_id
    assert set(body["error"]) == {"code", "message", "retryable", "details"}
    assert body["error"]["code"] == code
    assert body["error"]["retryable"] is retryable
    assert isinstance(body["error"]["details"], dict)
    return body["error"]


def test_ct3_t02_the_eleven_codes() -> None:
    assert set(get_args(errors.ErrorCode.__value__)) == set(CONTRACT_CODES)
    assert {c: tuple(s) for c, s in errors.ERROR_SPECS.items()} == CONTRACT_CODES


def test_ct3_t02_unauthorized(service: Service) -> None:
    wrong = [None, "", TOKEN, f"Basic {TOKEN}", "Bearer wrong", f"Bearer {TOKEN}x"]
    for (method, path), authorization in itertools.product(ENDPOINTS, wrong):
        headers = {"X-HP-Contract": "1"}
        if authorization is not None:
            headers["Authorization"] = authorization
        assert_error(send(service, method, path, headers), "UNAUTHORIZED")


def test_ct3_t02_contract_mismatch(service: Service) -> None:
    for (method, path), version in itertools.product(ENDPOINTS, [None, "2", "1.0", ""]):
        headers = {"Authorization": f"Bearer {TOKEN}"}
        if version is not None:
            headers["X-HP-Contract"] = version
        assert_error(send(service, method, path, headers), "CONTRACT_MISMATCH")


def test_ct3_t02_token_is_checked_before_contract(service: Service) -> None:
    assert_error(send(service, "GET", "/v1/health", {}), "UNAUTHORIZED")


def test_ct3_t02_health(service: Service) -> None:
    body = send(service, "GET", "/v1/health", HEADERS).json()
    timestamp = body.pop("timestamp")
    assert body == {"request_id": RID, "status": "ok", "contract_version": 1}
    adapter: TypeAdapter[str] = TypeAdapter(contract_types.Timestamp)
    adapter.validate_python(timestamp)


def test_ct3_t02_request_id_is_echoed_on_success(attached: Service) -> None:
    for method, path in [("GET", "/v1/runtime/status"), ("POST", "/v1/runtime/detach")]:
        assert send(attached, method, path, HEADERS).json()["request_id"] == RID


def test_ct3_t02_missing_request_id_is_null_in_the_envelope(service: Service) -> None:
    assert_error(service.http.get("/v1/health"), "BAD_REQUEST", None)
    assert_error(service.http.post("/v1/runtime/detach", json={}), "BAD_REQUEST", None)
    # On POST the query parameter does not count: request_id is a body field (rule 6.1).
    response = service.http.post("/v1/runtime/detach", params={"request_id": RID}, json={})
    assert_error(response, "BAD_REQUEST", None)


def test_ct3_t02_malformed_request_id_is_echoed(service: Service) -> None:
    assert_error(send(service, "GET", "/v1/health", HEADERS, "x"), "BAD_REQUEST", "x")
    assert_error(send(service, "POST", "/v1/runtime/detach", HEADERS, "x"), "BAD_REQUEST", "x")


def test_ct3_t02_malformed_bodies(service: Service) -> None:
    headers = {"Content-Type": "application/json"}
    for body in (b"", b"{", b"[]", b"null", b"\xff", b'{"request_id": 1}'):
        response = service.http.post("/v1/runtime/detach", content=body, headers=headers)
        assert_error(response, "BAD_REQUEST", None)


def test_ct3_t02_unknown_fields_are_rejected_without_echoing_values(service: Service) -> None:
    body = {"request_id": RID, "extra": "secret-value"}
    response = service.http.post("/v1/runtime/detach", json=body)
    error = assert_error(response, "BAD_REQUEST")
    assert error["details"]["errors"][0]["location"] == "body.extra"
    assert "secret-value" not in response.text


def test_ct3_t02_unknown_paths_and_methods(service: Service) -> None:
    for method, path in [
        ("GET", "/v1/unknown"),
        ("POST", "/v1/score"),
        ("GET", "/openapi.json"),
        ("GET", "/docs"),
        ("GET", "/v1/generate"),
        ("GET", "/v1/health/"),
    ]:
        assert_error(send(service, method, path, HEADERS), "NOT_FOUND")


def test_ct3_t02_unexpected_defect(service: Service, monkeypatch: pytest.MonkeyPatch) -> None:
    async def broken() -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr(service.app.state.runtime, "detach", broken)
    response = send(service, "POST", "/v1/runtime/detach", HEADERS)
    assert_error(response, "INTERNAL_ERROR")
    assert "secret detail" not in response.text


def test_request_id_is_logged_and_token_is_not(
    service: Service, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        send(service, "GET", "/v1/health", HEADERS)
        send(service, "GET", "/v1/health", {"Authorization": f"Bearer {TOKEN}x"})
    assert caplog.text.count(RID) >= 2
    assert TOKEN not in caplog.text


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


def test_entry_point_serves_and_never_prints_the_token(tmp_path: Path) -> None:
    port = free_port()
    command = [sys.executable, "-m", "hp_inference", "--port", str(port), "--data-dir"]
    log = tmp_path / "service.log"
    with log.open("wb") as output:
        process = subprocess.Popen(
            [*command, str(tmp_path)],
            env={**os.environ, "HP_API_TOKEN": TOKEN},
            stdout=output,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 30
            while True:
                try:
                    response = httpx.get(
                        f"http://127.0.0.1:{port}/v1/health",
                        params={"request_id": RID},
                        headers=HEADERS,
                        trust_env=False,
                    )
                    break
                except httpx.ConnectError:
                    assert process.poll() is None and time.monotonic() < deadline
                    time.sleep(0.05)
            assert response.status_code == 200
        finally:
            process.terminate()
            process.wait(timeout=10)
    printed = log.read_text("utf-8")
    assert RID in printed
    assert TOKEN not in printed
    assert [p.name for p in tmp_path.iterdir()] == ["service.log"]


def test_entry_point_refuses_to_start_without_a_token(tmp_path: Path) -> None:
    env = {k: v for k, v in os.environ.items() if k != "HP_API_TOKEN"}
    result = subprocess.run(
        [sys.executable, "-m", "hp_inference", "--data-dir", str(tmp_path)],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode != 0
    assert "HP_API_TOKEN is not set" in result.stderr


def test_only_llama_client_makes_http_calls() -> None:
    """Python side of CT3-T14: Python never connects to Java."""
    source = Path(__file__).parents[1] / "src"
    importers = [p.name for p in source.rglob("*.py") if "import httpx" in p.read_text("utf-8")]
    assert importers == ["llama_client.py"]
    assert "9090" not in "".join(p.read_text("utf-8") for p in source.rglob("*.py"))


def test_error_examples_are_json_serialisable() -> None:
    error = errors.attach_mismatch("m", [("slots", 2, 4)])
    assert json.loads(error.envelope(str(uuid.UUID(RID))).model_dump_json())["request_id"] == RID

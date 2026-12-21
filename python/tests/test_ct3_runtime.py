"""Attach, detach and status against the mock.

``mock`` versions of CT3-T06: the contract test itself is in test_real_server.py.
"""

import hashlib
from typing import Any

import pytest
from conftest import Service, StartService
from test_ct3_common_rules import assert_error

BUILD = "build 0000, commit 0abc123"


def mismatched(service: Service, **changes: object) -> dict[str, Any]:
    body = service.attach_body(**changes)
    response = service.http.post("/v1/runtime/attach", json=body)
    error = assert_error(response, "ATTACH_MISMATCH", body["request_id"])
    return {m["field"]: (m["expected"], m["actual"]) for m in error["details"]["mismatches"]}


def test_ct3_t06_mock_matching_server_gives_the_contract_fingerprint(service: Service) -> None:
    request = service.attach_body()
    body = service.http.post("/v1/runtime/attach", json=request).json()
    # The C3-D-1 object, canonicalised by hand.
    canonical = (
        '{"cache_type_k":"q8_0","cache_type_v":"q8_0","ctx_per_slot":4096,"flash_attn":true,'
        '"gpu_layers":"all","llama_cpp_build":"b0000",'
        '"llama_cpp_version":"version: 0.0.0-dev (build 0000, commit 0abc123)",'
        f'"model_sha256":"{request["model_sha256"]}","slots":2}}'
    )
    assert body["server_fingerprint"] == hashlib.sha256(canonical.encode()).hexdigest()
    assert body["unverified_settings"] == [
        "cache_type_k",
        "cache_type_v",
        "flash_attn",
        "gpu_layers",
    ]
    for name in set(request) - {"model_path"}:
        assert body[name] == request[name]


@pytest.mark.parametrize(
    ("field", "value", "actual"),
    [
        ("llama_cpp_build", "b0001", "b0000"),
        ("llama_cpp_version", "version: 0.0.0-dev (build 0000, commit f)", BUILD),
        ("slots", 4, 2),
        ("ctx_per_slot", 2048, 4096),
    ],
)
def test_ct3_t06_mock_each_readable_mismatch_is_listed(
    service: Service, field: str, value: object, actual: object
) -> None:
    assert mismatched(service, **{field: value}) == {field: (value, actual)}
    assert service.status()["attached_server"] is None


def test_ct3_t06_mock_model_mismatches(service: Service) -> None:
    good = service.attach_body()["model_sha256"]
    assert mismatched(service, model_sha256="0" * 64) == {"model_sha256": ("0" * 64, good)}
    missing = service.mock.model_path + ".missing"
    found = mismatched(service, model_path=missing)
    assert found["model_sha256"] == (good, None)
    assert found["model_path"] == (missing, service.mock.model_path)


def test_ct3_t06_mock_every_mismatch_is_reported_together(service: Service) -> None:
    assert set(mismatched(service, slots=4, ctx_per_slot=1)) == {"slots", "ctx_per_slot"}


def test_ct3_t06_mock_unparsable_build_is_a_mismatch(service: Service) -> None:
    service.mock.build_info = "custom"
    assert mismatched(service) == {
        "llama_cpp_build": ("b0000", "custom"),
        "llama_cpp_version": (f"version: 0.0.0-dev ({BUILD})", "custom"),
    }


def test_ct3_t06_mock_same_fingerprint_after_restart(start_service: StartService) -> None:
    first = start_service().attach().json()["server_fingerprint"]
    restarted = start_service()
    assert restarted.status()["attached_server"] is None
    assert restarted.attach().json()["server_fingerprint"] == first


@pytest.mark.parametrize(
    ("field", "value"),
    [("cache_type_k", "f16"), ("cache_type_v", "f16"), ("flash_attn", False), ("gpu_layers", 0)],
)
def test_ct3_t06_mock_changed_setting_changes_fingerprint(
    service: Service, field: str, value: object
) -> None:
    before = service.attach().json()["server_fingerprint"]
    assert service.attach(**{field: value}).json()["server_fingerprint"] != before


def test_attach_waits_for_readiness(service: Service) -> None:
    service.mock.not_ready_polls = 3
    assert service.attach().status_code == 200


def test_attach_readiness_timeout(service: Service) -> None:
    service.mock.not_ready_polls = 10**9
    body = service.attach_body()
    response = service.http.post("/v1/runtime/attach", json=body)
    assert_error(response, "SERVER_UNREACHABLE", body["request_id"])


def test_failed_attach_leaves_no_server_attached(attached: Service) -> None:
    assert attached.attach(slots=4).status_code == 409
    assert attached.status()["attached_server"] is None
    assert attached.generate().status_code == 503


@pytest.mark.parametrize("field", ["slots", "gpu_layers", "flash_attn", "model_path"])
def test_attach_requires_every_expected_item(service: Service, field: str) -> None:
    body = service.attach_body()
    del body[field]
    response = service.http.post("/v1/runtime/attach", json=body)
    assert_error(response, "BAD_REQUEST", body["request_id"])


def test_attach_does_not_coerce_types(service: Service) -> None:
    for change in ({"slots": "2"}, {"flash_attn": 1}, {"gpu_layers": "some"}, {"slots": True}):
        assert service.attach(**change).status_code == 400, change


def test_detach_is_idempotent(attached: Service) -> None:
    request_id = attached.attach_body()["request_id"]
    for _ in range(2):
        response = attached.http.post("/v1/runtime/detach", json={"request_id": request_id})
        assert (response.status_code, response.json()) == (200, {"request_id": request_id})
    body = attached.generate_body()
    response = attached.http.post("/v1/generate", json=body)
    assert_error(response, "SERVER_UNREACHABLE", body["request_id"])


def test_status_without_and_with_a_server(service: Service) -> None:
    body = service.status()
    del body["request_id"]
    assert body == {
        "status": "ok",
        "contract_version": 1,
        "attached_server": None,
        "busy_slots": 0,
        "tokens_per_second": None,
        "gpu_memory": None,
    }
    fingerprint = service.attach().json()["server_fingerprint"]
    assert service.generate().status_code == 200
    body = service.status()
    assert body["attached_server"] == {
        "model_id": "model_a",
        "server_fingerprint": fingerprint,
        "slots": 2,
        "ctx_per_slot": 4096,
    }
    assert body["tokens_per_second"] == 50.0

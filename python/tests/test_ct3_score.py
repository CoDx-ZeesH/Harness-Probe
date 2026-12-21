"""``/v1/score`` against the mock: the service side of CT3-T12 (P5 checks T1 and T5).

The real-server checks are in test_real_server.py.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from conftest import Service
from mock_llama_server import Reply, logprob, pieces, token_id
from test_ct3_common_rules import assert_error

TARGET = '{"name": "list_files",  "arguments": {}}'
MESSAGES = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]


def body(**changes: object) -> dict[str, Any]:
    return {
        "request_id": "6f1c2a3e-8c1d-4a52-9b7e-0d2f4b1a9c10",
        "model_id": "model_a",
        "messages": MESSAGES,
        "target_text": TARGET,
        **changes,
    }


def score(service: Service, **changes: object) -> Any:
    return service.http.post("/v1/score", json=body(**changes))


def expect_error(service: Service, code: str, **changes: object) -> Any:
    request = body(**changes)
    return assert_error(service.http.post("/v1/score", json=request), code, request["request_id"])


def test_ct3_t12_one_value_per_token_in_order(attached: Service) -> None:
    fingerprint = attached.status()["attached_server"]["server_fingerprint"]
    response = score(attached)
    assert response.status_code == 200, response.text
    result = response.json()
    expected = [token_id(p) for p in pieces(TARGET)]
    assert [t["token_id"] for t in result["tokens"]] == expected
    assert [t["logprob"] for t in result["tokens"]] == [logprob(t) for t in expected]
    assert [t["token"] for t in result["tokens"]] == [f"t{t}" for t in expected]
    assert result["logprob_kind"] == "unconstrained"
    assert result["prompt_tokens"] == 10
    assert result["server_fingerprint"] == fingerprint
    assert result["request_id"] == body()["request_id"]


def test_ct3_t12_upstream_request(attached: Service) -> None:
    assert score(attached, sampling={"seed": 7}).status_code == 200
    tokenize = next(r.body for r in attached.mock.requests if r.path == "/tokenize")
    assert tokenize == {"content": TARGET, "with_pieces": True, "parse_special": False}
    (sent,) = attached.mock.chat_requests()
    expected = [token_id(p) for p in pieces(TARGET)]
    assert sent["messages"] == MESSAGES
    assert sent["grammar"] == "root ::= " + " ".join(f"<[{t}]>" for t in expected)
    assert sent["max_tokens"] == len(expected)
    assert sent["seed"] == 7
    assert sent["logprobs"] is True
    assert "json_schema" not in sent


def test_seed_is_optional(attached: Service) -> None:
    options: list[dict[str, object]] = [{}, {"sampling": {}}, {"sampling": {"seed": None}}]
    for changes in options:
        assert score(attached, **changes).status_code == 200
    assert all("seed" not in sent for sent in attached.mock.chat_requests())


@pytest.mark.parametrize("fault", ["merged_tokens", "no_logprob"])
def test_ct3_t12_missing_value_is_internal_error(attached: Service, fault: Any) -> None:
    attached.mock.script(Reply(fault=fault))
    expect_error(attached, "INTERNAL_ERROR")
    assert len(attached.mock.chat_requests()) == 1


def test_context_overflow(attached: Service) -> None:
    attached.mock.script(Reply(fault="context_overflow"))
    expect_error(attached, "CONTEXT_OVERFLOW")
    # The prompt fits, but not the prompt and the target together.
    attached.mock.script(Reply(prompt_tokens=attached.mock.ctx_per_slot - 2))
    expect_error(attached, "CONTEXT_OVERFLOW")
    attached.mock.script(Reply(prompt_tokens=attached.mock.ctx_per_slot - len(pieces(TARGET))))
    assert score(attached).status_code == 200


def test_upstream_failures(attached: Service) -> None:
    attached.mock.script(Reply(fault="server_error"))
    expect_error(attached, "SERVER_UNREACHABLE")
    attached.mock.stop()
    expect_error(attached, "SERVER_UNREACHABLE")


def test_invalid_requests(attached: Service) -> None:
    invalid: list[dict[str, object]] = [
        {"target_text": ""},
        {"target_text": None},
        {"messages": []},
        {"constraint": {"kind": "none"}},
        {"sampling": {"seed": 1, "temperature": 0.0}},
        {"sampling": {"seed": "1"}},
    ]
    for changes in invalid:
        expect_error(attached, "BAD_REQUEST", **changes)
    assert attached.mock.chat_requests() == []


def test_attachment_and_slots(service: Service) -> None:
    expect_error(service, "SERVER_UNREACHABLE")
    assert service.attach().status_code == 200
    expect_error(service, "ATTACH_MISMATCH", model_id="model_b")
    service.mock.script(Reply(delay_s=1), Reply(delay_s=1))
    with ThreadPoolExecutor(2) as pool:
        calls = [pool.submit(score, service) for _ in range(2)]
        deadline = time.monotonic() + 5
        while service.mock.active < 2:
            assert time.monotonic() < deadline
            time.sleep(0.005)
        expect_error(service, "BUSY")
        assert [call.result().status_code for call in calls] == [200, 200]

"""CT3-T03 and CT3-T04, and ``mock`` versions of CT3-T07 to T09.

The contract's own T07 to T09 are in test_real_server.py.
"""

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from conftest import Service
from mock_llama_server import Reply
from test_ct3_common_rules import assert_error

SCHEMA = {"zeta": 1, "oneOf": [{"type": "object", "b": 1.5, "a": None}], "alpha": "é"}
GRAMMAR = 'root ::= "a" | "\\n"\n'


def expect_error(service: Service, code: str, **changes: object) -> Any:
    body = service.generate_body(**changes)
    response = service.http.post("/v1/generate", json=body)
    return assert_error(response, code, body["request_id"])


# CT3-T03 ConstraintExclusivityTest


def test_ct3_t03_both_constraints_are_rejected(attached: Service) -> None:
    for kind in ("none", "json_schema", "gbnf"):
        constraint = {"kind": kind, "json_schema": SCHEMA, "gbnf": GRAMMAR}
        expect_error(attached, "BAD_REQUEST", constraint=constraint)
    assert attached.mock.chat_requests() == []


def test_ct3_t03_kind_and_content_must_agree(attached: Service) -> None:
    for constraint in (
        {"kind": "none", "gbnf": GRAMMAR},
        {"kind": "none", "json_schema": SCHEMA},
        {"kind": "json_schema"},
        {"kind": "json_schema", "gbnf": GRAMMAR},
        {"kind": "json_schema", "json_schema": "{}"},
        {"kind": "gbnf"},
        {"kind": "gbnf", "gbnf": {}},
        {"kind": "gbnf", "gbnf": ""},
        {"kind": "other"},
        {},
        None,
    ):
        expect_error(attached, "BAD_REQUEST", constraint=constraint)
    assert attached.mock.chat_requests() == []


def test_ct3_t03_json_schema_passes_through_unchanged(attached: Service) -> None:
    constraint = {"kind": "json_schema", "json_schema": SCHEMA}
    assert attached.generate(constraint=constraint).status_code == 200
    (sent,) = attached.mock.chat_requests()
    # Compared as text, so that key order counts too.
    assert json.dumps(sent["json_schema"]) == json.dumps(SCHEMA)
    assert "grammar" not in sent


def test_ct3_t03_gbnf_passes_through_unchanged(attached: Service) -> None:
    assert attached.generate(constraint={"kind": "gbnf", "gbnf": GRAMMAR}).status_code == 200
    (sent,) = attached.mock.chat_requests()
    assert sent["grammar"] == GRAMMAR
    assert "json_schema" not in sent


def test_ct3_t03_none_sends_no_constraint(attached: Service) -> None:
    assert attached.generate().status_code == 200
    (sent,) = attached.mock.chat_requests()
    assert not {"grammar", "json_schema", "response_format"} & set(sent)


# CT3-T04 GenerateContractTest


def test_ct3_t04_raw_text_is_unchanged(attached: Service) -> None:
    chunks = ("  ```json\n", '{"a": tru', "e,}\u2028\x85\r\n", "नमस्ते 😀 ", "\t\n")
    attached.mock.script(Reply(chunks=chunks))
    assert attached.generate().json()["text"] == "".join(chunks)


def test_ct3_t04_response_fields(attached: Service) -> None:
    attached.mock.script(Reply(prompt_tokens=412, completion_tokens=18))
    body = attached.generate_body()
    response = attached.http.post("/v1/generate", json=body)
    assert response.status_code == 200
    assert response.json() == {
        "request_id": body["request_id"],
        "text": "ok",
        "finish_reason": "stop",
        "prompt_tokens": 412,
        "completion_tokens": 18,
        "timings": {
            "prompt_ms": 20.0,
            "prompt_per_second": 500.0,
            "predicted_ms": 40.0,
            "predicted_per_second": 50.0,
        },
        "server_fingerprint": attached.status()["attached_server"]["server_fingerprint"],
    }


def test_ct3_t04_cached_prompt_tokens_when_reported(attached: Service) -> None:
    attached.mock.script(Reply(cached_prompt_tokens=0))
    assert attached.generate().json()["cached_prompt_tokens"] == 0


def test_ct3_t04_length_and_empty_reply(attached: Service) -> None:
    attached.mock.script(Reply(finish_reason="length"), Reply(chunks=()))
    assert attached.generate().json()["finish_reason"] == "length"
    empty = attached.generate().json()
    assert (empty["text"], empty["finish_reason"]) == ("", "stop")


def test_ct3_t04_messages_and_sampling_are_sent_as_received(attached: Service) -> None:
    body = attached.generate_body(
        messages=[
            {"role": "system", "content": " s "},
            {"role": "user", "content": "u\u2028é"},
            {"role": "assistant", "content": ""},
        ]
    )
    assert attached.http.post("/v1/generate", json=body).status_code == 200
    (sent,) = attached.mock.chat_requests()
    assert sent["messages"] == body["messages"]
    for name, value in body["sampling"].items():
        assert sent[name] == value
    assert sent["top_k"] == 0
    assert sent["reasoning_format"] == "none"


@pytest.mark.parametrize("fault", ["drop_mid_reply", "error_mid_reply"])
def test_ct3_t04_partial_reply_is_finish_reason_error(attached: Service, fault: Any) -> None:
    attached.mock.script(Reply(chunks=("par", "tial"), fault=fault))
    response = attached.generate()
    assert response.status_code == 200
    body = response.json()
    assert (body["text"], body["finish_reason"]) == ("partial", "error")
    assert body["prompt_tokens"] is None
    assert body["completion_tokens"] is None
    assert len(attached.mock.chat_requests()) == 1


@pytest.mark.parametrize(
    ("reply", "constraint", "code"),
    [
        (Reply(fault="drop_before_reply"), {"kind": "none"}, "SERVER_UNREACHABLE"),
        (Reply(fault="server_error"), {"kind": "none"}, "SERVER_UNREACHABLE"),
        (Reply(fault="error_mid_reply", chunks=()), {"kind": "none"}, "SERVER_UNREACHABLE"),
        (Reply(fault="drop_mid_reply", chunks=()), {"kind": "none"}, "SERVER_UNREACHABLE"),
        (
            Reply(fault="grammar_rejected"),
            {"kind": "gbnf", "gbnf": "bad"},
            "CONSTRAINT_REJECTED",
        ),
        (Reply(fault="context_overflow"), {"kind": "none"}, "CONTEXT_OVERFLOW"),
        (
            Reply(fault="context_overflow"),
            {"kind": "gbnf", "gbnf": "ok"},
            "CONTEXT_OVERFLOW",
        ),
    ],
)
def test_ct3_t04_upstream_errors_are_mapped_and_never_retried(
    attached: Service, reply: Reply, constraint: object, code: str
) -> None:
    attached.mock.script(reply)
    expect_error(attached, code, constraint=constraint)
    assert len(attached.mock.chat_requests()) == 1
    assert attached.status()["busy_slots"] == 0


def test_ct3_t04_stopped_server_is_unreachable(attached: Service) -> None:
    attached.mock.stop()
    expect_error(attached, "SERVER_UNREACHABLE")


def test_ct3_t04_identical_requests_are_not_cached(attached: Service) -> None:
    attached.mock.script(Reply(chunks=("one",)), Reply(chunks=("two",)))
    body = attached.generate_body()
    texts = [attached.http.post("/v1/generate", json=body).json()["text"] for _ in range(2)]
    assert texts == ["one", "two"]


def test_ct3_t04_max_tokens_null_is_rejected(attached: Service) -> None:
    sampling = attached.generate_body()["sampling"]
    expect_error(attached, "BAD_REQUEST", sampling={**sampling, "max_tokens": None})
    del sampling["max_tokens"]
    expect_error(attached, "BAD_REQUEST", sampling=sampling)
    assert attached.mock.chat_requests() == []


def test_ct3_t04_invalid_requests(attached: Service) -> None:
    changes: list[dict[str, Any]] = [
        {"messages": []},
        {"messages": [{"role": "tool", "content": "x"}]},
        {"messages": [{"role": "user", "content": None}]},
        {"timeout_s": 0},
        {"unknown": 1},
    ]
    for change in changes:
        expect_error(attached, "BAD_REQUEST", **change)


def test_ct3_t04_wrong_model_is_attach_mismatch(attached: Service) -> None:
    error = expect_error(attached, "ATTACH_MISMATCH", model_id="model_b")
    assert error["details"]["mismatches"] == [
        {"field": "model_id", "expected": "model_b", "actual": "model_a"}
    ]
    assert attached.mock.chat_requests() == []


# Mock versions of the real-server tests


def test_ct3_t08_mock_busy_immediately_and_never_above_slots(attached: Service) -> None:
    attached.mock.default_reply = Reply(delay_s=1.0)
    with ThreadPoolExecutor(2) as pool:
        running = [pool.submit(attached.generate) for _ in range(2)]
        deadline = time.monotonic() + 5
        while attached.status()["busy_slots"] < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        started = time.monotonic()
        expect_error(attached, "BUSY")
        assert time.monotonic() - started < 0.5
        assert [f.result().status_code for f in running] == [200, 200]
    assert attached.mock.max_active == 2
    assert len(attached.mock.chat_requests()) == 2
    assert attached.status()["busy_slots"] == 0


@pytest.mark.parametrize(
    "reply", [Reply(delay_s=30), Reply(chunks=("a",) * 1000, chunk_delay_s=0.05)]
)
def test_ct3_t09_mock_timeout_aborts_upstream(attached: Service, reply: Reply) -> None:
    attached.mock.script(reply)
    started = time.monotonic()
    expect_error(attached, "TIMEOUT", timeout_s=0.2)
    assert time.monotonic() - started < 2
    assert attached.mock.wait_idle()
    assert attached.mock.aborted == 1
    assert attached.generate().status_code == 200


def test_health_answers_while_generating(attached: Service) -> None:
    attached.mock.script(Reply(delay_s=1.0))
    thread = threading.Thread(target=attached.generate)
    thread.start()
    started = time.monotonic()
    attached.status()
    assert time.monotonic() - started < 0.8
    thread.join()

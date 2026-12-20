"""R0-Z4: the test double behaves as scripted."""

import json
from typing import Any

import httpx
import pytest
from mock_llama_server import MockLlamaServer, Reply

CHAT = "/v1/chat/completions"


def events(response: httpx.Response) -> list[Any]:
    lines = [line.removeprefix("data: ") for line in response.text.splitlines() if line]
    assert lines[-1] == "[DONE]"
    return [json.loads(line) for line in lines[:-1]]


def test_chat_reply_is_streamed_as_scripted(mock: MockLlamaServer) -> None:
    mock.script(Reply(chunks=(" a", "\n b "), finish_reason="length", cached_prompt_tokens=4))
    received = events(httpx.post(mock.url + CHAT, json={"messages": []}))
    text = "".join(e["choices"][0]["delta"].get("content") or "" for e in received if e["choices"])
    assert text == " a\n b "
    assert received[-2]["choices"][0]["finish_reason"] == "length"
    assert received[-1]["usage"]["prompt_tokens_details"] == {"cached_tokens": 4}
    assert mock.chat_requests() == [{"messages": []}]


def test_readiness_properties_and_slots(mock: MockLlamaServer) -> None:
    mock.not_ready_polls = 1
    assert httpx.get(mock.url + "/health").status_code == 503
    assert httpx.get(mock.url + "/health").status_code == 200
    props = httpx.get(mock.url + "/props").json()
    assert props["total_slots"] == 2
    assert props["default_generation_settings"]["n_ctx"] == 4096
    slots = httpx.get(mock.url + "/slots").json()
    assert [s["is_processing"] for s in slots] == [False, False]


def test_tokenize_and_log_probabilities_align(mock: MockLlamaServer) -> None:
    tokens = httpx.post(mock.url + "/tokenize", json={"content": "one two three"}).json()["tokens"]
    scored = httpx.post(mock.url + "/completion", json={"prompt": "one two three"}).json()
    assert [p["id"] for p in scored["completion_probabilities"]] == tokens
    assert len(tokens) == 3


@pytest.mark.parametrize(
    ("fault", "status", "kind"),
    [
        ("grammar_rejected", 400, "invalid_request_error"),
        ("context_overflow", 400, "exceed_context_size_error"),
        ("server_error", 500, "server_error"),
    ],
)
def test_error_faults(mock: MockLlamaServer, fault: Any, status: int, kind: str) -> None:
    mock.script(Reply(fault=fault))
    response = httpx.post(mock.url + CHAT, json={})
    assert response.status_code == status
    assert response.json()["error"]["type"] == kind


@pytest.mark.parametrize("fault", ["drop_before_reply", "drop_mid_reply"])
def test_dropped_connections(mock: MockLlamaServer, fault: Any) -> None:
    mock.script(Reply(fault=fault))
    with pytest.raises(httpx.TransportError):
        httpx.post(mock.url + CHAT, json={})
    assert mock.wait_idle()


def test_client_disconnect_frees_the_slot(mock: MockLlamaServer) -> None:
    mock.script(Reply(delay_s=30))
    with pytest.raises(httpx.ReadTimeout):
        httpx.post(mock.url + CHAT, json={}, timeout=0.1)
    assert mock.wait_idle()
    assert mock.aborted == 1


def test_stopped_server_is_unreachable() -> None:
    with MockLlamaServer() as server:
        url = server.url
    with pytest.raises(httpx.ConnectError):
        httpx.get(url + "/health")

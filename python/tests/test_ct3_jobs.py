"""Jobs against the mock: CT3-T10 (service side) and the batch rules of CT-3 section 3.4."""

import hashlib
import itertools
import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from conftest import Service
from gguf_writer import qwen_like, write_gguf
from mock_llama_server import Reply
from test_ct3_common_rules import assert_error

FINISHED = {"succeeded", "failed", "cancelled"}


def rid() -> str:
    return str(uuid.uuid4())


def batch(count: int, **changes: object) -> dict[str, Any]:
    item = {
        "messages": [{"role": "user", "content": "hi"}],
        "constraint": {"kind": "none"},
        "sampling": {"temperature": 0.0, "top_p": 1.0, "top_k": 0, "seed": 1, "max_tokens": 8},
    }
    return {
        "request_id": rid(),
        "type": "generate_batch",
        "model_id": "model_a",
        "items": [{"item_key": f"k{i}", **item} for i in range(count)],
        **changes,
    }


def submit(service: Service, body: dict[str, Any]) -> str:
    response = service.http.post("/v1/jobs", json=body)
    assert response.status_code == 200, response.text
    submitted = response.json()
    assert submitted["request_id"] == body["request_id"]
    assert submitted["state"] == "queued"
    job_id: str = submitted["job_id"]
    return job_id


def status(service: Service, job_id: str) -> Any:
    response = service.http.get(f"/v1/jobs/{job_id}", params={"request_id": rid()})
    assert response.status_code == 200, response.text
    return response.json()


def wait(service: Service, job_id: str, states: set[str] = FINISHED, timeout_s: float = 10) -> Any:
    deadline = time.monotonic() + timeout_s
    while (current := status(service, job_id))["state"] not in states:
        assert time.monotonic() < deadline, current
        time.sleep(0.01)
    return current


def result(service: Service, job_id: str, **params: int) -> Any:
    response = service.http.get(f"/v1/jobs/{job_id}/result", params={"request_id": rid(), **params})
    assert response.status_code == 200, response.text
    return response.json()


def events(service: Service, job_id: str, last_event_id: int | None = None) -> list[Any]:
    headers = {} if last_event_id is None else {"Last-Event-ID": str(last_event_id)}
    response = service.http.get(
        f"/v1/jobs/{job_id}/events", params={"request_id": rid()}, headers=headers
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    found = []
    for block in response.text.split("\n\n"):
        if not block:
            continue
        fields = dict(line.split(": ", 1) for line in block.split("\n"))
        data = json.loads(fields["data"])
        assert int(fields["id"]) == data["seq"]
        assert fields["event"] == data["type"]
        found.append(data)
    return found


def cancel(service: Service, job_id: str) -> Any:
    response = service.http.post(f"/v1/jobs/{job_id}/cancel", json={"request_id": rid()})
    assert response.status_code == 200, response.text
    return response.json()


# CT3-T10 JobsTest


def test_ct3_t10_batch_runs_to_success(attached: Service) -> None:
    job_id = submit(attached, batch(3))
    final = wait(attached, job_id)
    assert final["state"] == "succeeded"
    assert final["type"] == "generate_batch"
    assert final["progress"] == {"done": 3, "total": 3}
    assert final["error"] is None
    assert final["created_at"] <= final["started_at"] <= final["finished_at"]

    body = result(attached, job_id)
    assert body["state"] == "succeeded"
    page = body["result"]
    assert (page["total_items"], page["reported_items"], page["next_offset"]) == (3, 3, None)
    assert [item["item_key"] for item in page["items"]] == ["k0", "k1", "k2"]
    for item in page["items"]:
        assert item["status"] == "completed"
        assert item["error"] is None
        assert item["reply"]["text"] == "ok"
        assert item["reply"]["finish_reason"] == "stop"
        assert "cached_prompt_tokens" not in item["reply"]
    assert len(attached.mock.chat_requests()) == 3


def test_ct3_t10_events_are_ordered_and_end_with_the_final_state(attached: Service) -> None:
    job_id = submit(attached, batch(2))
    found = events(attached, job_id)
    assert [e["seq"] for e in found] == list(range(1, len(found) + 1))
    states = [e["payload"]["state"] for e in found if e["type"] == "state"]
    assert states == ["queued", "running", "succeeded"]
    assert found[-1]["payload"] == {"state": "succeeded"}
    progress = [e["payload"] for e in found if e["type"] == "progress"]
    assert progress == [{"done": 1, "total": 2}, {"done": 2, "total": 2}]
    # Resume after the second event: the rest, the same events.
    assert events(attached, job_id, last_event_id=2) == found[2:]
    assert events(attached, job_id, last_event_id=len(found)) == []


def test_ct3_t10_result_pages(attached: Service) -> None:
    job_id = submit(attached, batch(5))
    wait(attached, job_id)
    first = result(attached, job_id, limit=2)["result"]
    assert [i["item_key"] for i in first["items"]] == ["k0", "k1"]
    assert (first["offset"], first["next_offset"]) == (0, 2)
    last = result(attached, job_id, offset=4, limit=2)["result"]
    assert [i["item_key"] for i in last["items"]] == ["k4"]
    assert last["next_offset"] is None
    assert result(attached, job_id, offset=9)["result"]["items"] == []
    for bad in ({"limit": 0}, {"limit": 1001}, {"offset": -1}):
        response = attached.http.get(
            f"/v1/jobs/{job_id}/result", params={"request_id": rid(), **bad}
        )
        assert response.status_code == 400


def test_ct3_t10_cancel_running_queued_and_finished(attached: Service) -> None:
    attached.mock.default_reply = Reply(delay_s=0.3)
    running = submit(attached, batch(6))
    queued = submit(attached, batch(1))
    wait(attached, running, {"running"})
    # One job at a time: the second waits.
    assert status(attached, queued)["state"] == "queued"
    assert cancel(attached, queued)["state"] == "cancelled"
    assert cancel(attached, running)["state"] == "cancelled"
    assert attached.mock.wait_idle()
    partial = result(attached, running)["result"]
    assert partial["total_items"] == 6
    assert partial["reported_items"] < 6
    assert all(item["status"] == "completed" for item in partial["items"])
    # Finished: no effect, and the final state stays.
    assert cancel(attached, running)["state"] == "cancelled"
    assert events(attached, queued)[-1]["payload"] == {"state": "cancelled"}
    assert [e["payload"]["state"] for e in events(attached, running) if e["type"] == "state"] == [
        "queued",
        "running",
        "cancelled",
    ]
    assert len(attached.mock.chat_requests()) < 6


def test_ct3_t10_result_of_unfinished_job_is_bad_request(attached: Service) -> None:
    attached.mock.default_reply = Reply(delay_s=0.5)
    job_id = submit(attached, batch(1))
    response = attached.http.get(f"/v1/jobs/{job_id}/result", params={"request_id": "x" * 36})
    assert response.status_code == 400
    body = {"request_id": rid()}
    response = attached.http.get(f"/v1/jobs/{job_id}/result", params=body)
    assert_error(response, "BAD_REQUEST", body["request_id"])


def test_unknown_job_is_not_found(attached: Service) -> None:
    request_id = rid()
    for method, path in [
        ("GET", "/v1/jobs/nope"),
        ("GET", "/v1/jobs/nope/events"),
        ("GET", "/v1/jobs/nope/result"),
        ("POST", "/v1/jobs/nope/cancel"),
    ]:
        if method == "GET":
            response = attached.http.get(path, params={"request_id": request_id})
        else:
            response = attached.http.post(path, json={"request_id": request_id})
        assert_error(response, "NOT_FOUND", request_id)


def test_invalid_submits(attached: Service) -> None:
    good = batch(2)
    duplicate = batch(2)
    duplicate["items"][1]["item_key"] = "k0"
    for body in (
        {**good, "type": "analysis"},
        {**good, "type": "unknown"},
        {**good, "items": []},
        {**good, "item_timeout_s": 0},
        {**good, "extra": 1},
        duplicate,
        {**verify_body("/m.gguf", "0" * 64), "cache_type_k": "q9"},
        {**verify_body("/m.gguf", "0" * 64), "gpu_layers": -1},
        {**verify_body("/m.gguf", "0" * 64), "model_sha256": "ABC"},
    ):
        response = attached.http.post("/v1/jobs", json=body)
        assert_error(response, "BAD_REQUEST", body["request_id"])


# Batch execution rules (CT-3 section 3.4)


def test_never_more_in_flight_than_slots_and_sync_calls_stay_busy(attached: Service) -> None:
    attached.mock.default_reply = Reply(delay_s=0.2)
    job_id = submit(attached, batch(6))
    wait(attached, job_id, {"running"})
    deadline = time.monotonic() + 5
    while attached.mock.active < 2:
        assert time.monotonic() < deadline
        time.sleep(0.005)
    # A synchronous call never waits for the batch: BUSY at once.
    started = time.monotonic()
    assert attached.generate().status_code == 429
    assert time.monotonic() - started < 0.15
    assert wait(attached, job_id)["state"] == "succeeded"
    assert attached.mock.max_active == 2


def test_failed_items_are_reported_and_the_job_succeeds(attached: Service) -> None:
    attached.mock.script(Reply(), Reply(fault="context_overflow"), Reply())
    job_id = submit(attached, {**batch(3), "item_timeout_s": 5})
    assert wait(attached, job_id)["state"] == "succeeded"
    items = result(attached, job_id)["result"]["items"]
    statuses = sorted(item["status"] for item in items)
    assert statuses == ["completed", "completed", "failed"]
    (failed,) = [item for item in items if item["status"] == "failed"]
    assert failed["reply"] is None
    assert failed["error"]["code"] == "CONTEXT_OVERFLOW"
    assert any(e["type"] == "log" for e in events(attached, job_id))


def test_item_timeout_fails_the_item(attached: Service) -> None:
    attached.mock.script(Reply(delay_s=2))
    job_id = submit(attached, {**batch(1), "item_timeout_s": 0.2})
    assert wait(attached, job_id)["state"] == "succeeded"
    (item,) = result(attached, job_id)["result"]["items"]
    assert item["error"]["code"] == "TIMEOUT"
    assert attached.mock.wait_idle()
    assert attached.mock.aborted == 1


def test_unreachable_server_fails_the_job_and_keeps_completed_items(attached: Service) -> None:
    attached.mock.default_reply = Reply(delay_s=0.2)
    job_id = submit(attached, batch(8))
    deadline = time.monotonic() + 5
    while status(attached, job_id)["progress"]["done"] < 2:
        assert time.monotonic() < deadline
        time.sleep(0.01)
    attached.mock.stop()
    final = wait(attached, job_id)
    assert final["state"] == "failed"
    assert final["error"]["code"] == "SERVER_UNREACHABLE"
    partial = result(attached, job_id)["result"]
    assert 2 <= partial["reported_items"] < 8
    assert all(item["status"] == "completed" for item in partial["items"])
    state = events(attached, job_id)[-1]["payload"]
    assert state["state"] == "failed"
    assert state["error"]["code"] == "SERVER_UNREACHABLE"


def test_batch_without_the_right_server_fails(service: Service) -> None:
    job_id = submit(service, batch(1))
    assert wait(service, job_id)["error"]["code"] == "SERVER_UNREACHABLE"
    assert service.attach().status_code == 200
    job_id = submit(service, batch(1, model_id="model_b"))
    assert wait(service, job_id)["error"]["code"] == "ATTACH_MISMATCH"
    assert service.mock.chat_requests() == []


def test_constraints_and_sampling_reach_the_server_unchanged(attached: Service) -> None:
    body = batch(1)
    body["items"][0]["constraint"] = {"kind": "gbnf", "gbnf": 'root ::= "a"'}
    body["items"][0]["sampling"]["top_k"] = 0
    wait(attached, submit(attached, body))
    (sent,) = attached.mock.chat_requests()
    assert sent["grammar"] == 'root ::= "a"'
    assert sent["top_k"] == 0
    assert sent["messages"] == body["items"][0]["messages"]


# model_verify and model_smoke


def verify_body(path: str, sha256: str, **changes: object) -> dict[str, Any]:
    return {
        "request_id": rid(),
        "type": "model_verify",
        "model_id": "model_a",
        "model_path": path,
        "model_sha256": sha256,
        "slots": 2,
        "ctx_per_slot": 4096,
        "cache_type_k": "q8_0",
        "cache_type_v": "q8_0",
        "gpu_layers": "all",
        **changes,
    }


@pytest.fixture
def gguf_file(tmp_path: Path) -> tuple[str, str]:
    path = write_gguf(tmp_path / "verify.gguf", qwen_like())
    return str(path), hashlib.sha256(path.read_bytes()).hexdigest()


def test_model_verify(attached: Service, gguf_file: tuple[str, str]) -> None:
    path, sha256 = gguf_file
    job_id = submit(attached, verify_body(path, sha256))
    assert wait(attached, job_id)["state"] == "succeeded"
    report = result(attached, job_id)["result"]
    assert report["type"] == "model_verify"
    assert (report["model_sha256"], report["sha256_matches"]) == (sha256, True)
    metadata = report["metadata"]
    assert (metadata["n_layers"], metadata["n_kv_heads"], metadata["head_dim"]) == (24, 2, 64)
    assert metadata["n_ctx_train"] == 32768
    assert report["supports_system_role"] is True
    estimate = report["vram_estimate"]
    assert estimate["kv_cache_bytes"] == 2 * 24 * 2 * 64 * 4096 * 2 * 34 // 32
    assert estimate["total_bytes"] == (
        estimate["weights_bytes"] + estimate["kv_cache_bytes"] + estimate["overhead_bytes"]
    )
    assert [c["name"] for c in report["readiness"]] == ["attached", "ready", "settings", "reply"]
    assert all(c["passed"] for c in report["readiness"])


def test_model_verify_reports_a_hash_mismatch(
    attached: Service, gguf_file: tuple[str, str]
) -> None:
    path, sha256 = gguf_file
    job_id = submit(attached, verify_body(path, "0" * 64))
    assert wait(attached, job_id)["state"] == "succeeded"
    report = result(attached, job_id)["result"]
    assert (report["model_sha256"], report["sha256_matches"]) == (sha256, False)
    logs = [e["payload"]["message"] for e in events(attached, job_id) if e["type"] == "log"]
    assert any("MODEL_HASH_MISMATCH" in message for message in logs)


def test_model_verify_without_the_model_attached(
    service: Service, gguf_file: tuple[str, str]
) -> None:
    path, sha256 = gguf_file
    job_id = submit(service, verify_body(path, sha256))
    assert wait(service, job_id)["state"] == "succeeded"
    (check,) = result(service, job_id)["result"]["readiness"]
    assert (check["name"], check["passed"]) == ("attached", False)
    assert check["detail"].startswith("SERVER_UNREACHABLE")


def test_model_verify_of_an_unreadable_file_fails(service: Service, tmp_path: Path) -> None:
    (tmp_path / "bad.gguf").write_bytes(b"not a model")
    for path in (str(tmp_path / "missing.gguf"), str(tmp_path / "bad.gguf")):
        job_id = submit(service, verify_body(path, "0" * 64))
        final = wait(service, job_id)
        assert (final["state"], final["error"]["code"]) == ("failed", "BAD_REQUEST")
        response = service.http.get(f"/v1/jobs/{job_id}/result", params={"request_id": rid()})
        assert response.status_code == 400


def test_model_smoke(attached: Service) -> None:
    job_id = submit(attached, {"request_id": rid(), "type": "model_smoke", "model_id": "model_a"})
    assert wait(attached, job_id)["state"] == "succeeded"
    report = result(attached, job_id)["result"]
    assert (report["type"], report["passed"]) == ("model_smoke", True)
    other = submit(attached, {"request_id": rid(), "type": "model_smoke", "model_id": "model_b"})
    wait(attached, other)
    report = result(attached, other)["result"]
    assert report["passed"] is False
    assert report["checks"][0]["detail"].startswith("ATTACH_MISMATCH")


def test_jobs_run_one_at_a_time(attached: Service, gguf_file: tuple[str, str]) -> None:
    attached.mock.default_reply = Reply(delay_s=0.1)
    path, sha256 = gguf_file
    with ThreadPoolExecutor(3) as pool:
        bodies = [batch(2), verify_body(path, sha256), batch(2)]
        ids = list(pool.map(lambda body: submit(attached, body), bodies))
    finals = [wait(attached, job_id) for job_id in ids]
    assert all(final["state"] == "succeeded" for final in finals)
    spans = sorted((f["started_at"], f["finished_at"]) for f in finals)
    for (_, end), (start, _) in itertools.pairwise(spans):
        assert end <= start

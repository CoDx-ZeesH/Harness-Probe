"""CT3-T06 to T09, T12 (service side), T13 and hp_llmops, against a real ``llama-server``
and a small model.

Skipped unless both variables are set:

    HP_REAL_LLAMA_SERVER  path of the llama-server binary
    HP_REAL_MODEL         path of a GGUF file

``HP_REAL_CPU=1`` uses the ``cpu_smoke`` settings instead of ``laptop_6gb``.
"""

import asyncio
import hashlib
import json
import os
import socket
import subprocess
import time
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pytest
from conftest import TOKEN, serve
from test_ct3_common_rules import assert_error

from hp_inference.app import create_app
from hp_inference.llama_client import LlamaClient
from hp_inference.settings import Settings
from hp_llmops.gguf import read_metadata
from hp_llmops.sha import file_sha256
from hp_llmops.smoke import SmokeResult, run_smoke
from hp_llmops.system_role import supports_system_role

BINARY = os.environ.get("HP_REAL_LLAMA_SERVER")
MODEL = os.environ.get("HP_REAL_MODEL")
CPU = os.environ.get("HP_REAL_CPU") == "1"

pytestmark = pytest.mark.skipif(
    not (BINARY and MODEL), reason="HP_REAL_LLAMA_SERVER and HP_REAL_MODEL are not set"
)

PROFILE: dict[str, Any] = (
    {
        "slots": 1,
        "ctx_per_slot": 2048,
        "cache_type_k": "f16",
        "cache_type_v": "f16",
        "flash_attn": False,
        "gpu_layers": 0,
    }
    if CPU
    else {
        "slots": 2,
        "ctx_per_slot": 4096,
        "cache_type_k": "q8_0",
        "cache_type_v": "q8_0",
        "flash_attn": True,
        "gpu_layers": "all",
    }
)
STORY = [{"role": "user", "content": "Write a long story about a lighthouse keeper."}]


@dataclass
class RealServer:
    url: str
    facts: dict[str, Any]
    http: httpx.Client

    def busy(self) -> int:
        return sum(slot["is_processing"] for slot in self.http.get("/slots").json())


@contextmanager
def launch(log: Path, *extra: str) -> Iterator[RealServer]:
    assert BINARY and MODEL
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    model = Path(MODEL).resolve()
    version = subprocess.run([BINARY, "--version"], capture_output=True, text=True, check=True)
    first_line = version.stderr.splitlines()[0]
    command = [
        BINARY,
        *("--model", str(model), "--host", "127.0.0.1", "--port", str(port)),
        *("--parallel", str(PROFILE["slots"])),
        # --ctx-size is the total over all slots.
        *("--ctx-size", str(PROFILE["slots"] * PROFILE["ctx_per_slot"])),
        *("--cache-type-k", PROFILE["cache_type_k"], "--cache-type-v", PROFILE["cache_type_v"]),
        *("--flash-attn", "on" if PROFILE["flash_attn"] else "off"),
        *("--gpu-layers", str(PROFILE["gpu_layers"])),
        *extra,
    ]
    with (
        log.open("wb") as output,
        subprocess.Popen(command, stdout=output, stderr=output) as process,
        httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=60, trust_env=False) as http,
    ):
        try:
            with model.open("rb") as file:
                sha256 = hashlib.file_digest(file, "sha256").hexdigest()
            facts = {
                "model_id": "model_a",
                "model_path": str(model),
                "model_sha256": sha256,
                "llama_cpp_build": "b" + first_line.split("build ")[1].split(",")[0],
                "llama_cpp_version": first_line,
                **PROFILE,
            }
            deadline = time.monotonic() + 60
            while not _ready(http):
                assert process.poll() is None and time.monotonic() < deadline, "not ready"
                time.sleep(0.1)
            yield RealServer(f"http://127.0.0.1:{port}", facts, http)
        finally:
            process.terminate()


def _ready(http: httpx.Client) -> bool:
    try:
        return http.get("/health").status_code == 200
    except httpx.TransportError:
        return False


@dataclass
class Client:
    http: httpx.Client
    server: RealServer

    def attach(self, **changes: object) -> httpx.Response:
        body = {"request_id": str(uuid.uuid4()), **self.server.facts, **changes}
        return self.http.post("/v1/runtime/attach", json=body)

    def generate(
        self,
        messages: list[dict[str, str]] = STORY,
        constraint: object = None,
        timeout_s: float | None = None,
        **sampling: object,
    ) -> httpx.Response:
        body = {
            "request_id": str(uuid.uuid4()),
            "model_id": "model_a",
            "messages": messages,
            "constraint": constraint or {"kind": "none"},
            "sampling": {
                "temperature": 0.0,
                "top_p": 1.0,
                "top_k": 0,
                "seed": 3042,
                "max_tokens": 64,
                **sampling,
            },
            "timeout_s": timeout_s,
        }
        return self.http.post("/v1/generate", json=body)


@contextmanager
def service_for(
    server: RealServer, data_dir: Path, generate_timeout_s: float = 120
) -> Iterator[Client]:
    settings = Settings(
        api_token=TOKEN,
        data_dir=data_dir,
        llama_url=server.url,
        generate_timeout_s=generate_timeout_s,
    )
    with serve(create_app(settings), client_timeout_s=130) as http:
        yield Client(http, server)


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Client]:
    folder = tmp_path_factory.mktemp("real")
    with (
        launch(folder / "server.log", "--no-cache-prompt") as server,
        service_for(server, folder) as running,
    ):
        yield running


@pytest.fixture
def attached(client: Client) -> Client:
    response = client.attach()
    assert response.status_code == 200, response.text
    return client


def expect_error(response: httpx.Response, code: str) -> Any:
    request_id = json.loads(response.request.content)["request_id"]
    return assert_error(response, code, request_id)


def words(count: int) -> list[dict[str, str]]:
    return [{"role": "user", "content": "word " * count}]


def wait_until(condition: Callable[[], bool], timeout_s: float = 10) -> float:
    start = time.monotonic()
    while not condition():
        assert time.monotonic() - start < timeout_s
        time.sleep(0.005)
    return time.monotonic() - start


def test_ct3_t06_matching_server_is_attached(client: Client) -> None:
    response = client.attach()
    assert response.status_code == 200, response.text
    # Measured: the server exposes none of these, so a mismatch in them cannot be detected.
    assert response.json()["unverified_settings"] == [
        "cache_type_k",
        "cache_type_v",
        "flash_attn",
        "gpu_layers",
    ]


def test_ct3_t06_readable_mismatches_are_listed(client: Client) -> None:
    for field, value in {
        "model_sha256": "0" * 64,
        "llama_cpp_build": "b1",
        "llama_cpp_version": "version: 1.2.0-dev (build 1, commit abc)",
        "slots": 7,
        "ctx_per_slot": 1024,
    }.items():
        error = expect_error(client.attach(**{field: value}), "ATTACH_MISMATCH")
        assert [m["field"] for m in error["details"]["mismatches"]] == [field]


def test_ct3_t06_same_fingerprint_after_restart(client: Client, tmp_path: Path) -> None:
    before = client.attach().json()["server_fingerprint"]
    with (
        launch(tmp_path / "server.log", "--no-cache-prompt") as server,
        service_for(server, tmp_path) as restarted,
    ):
        assert restarted.attach().json()["server_fingerprint"] == before


def test_ct3_t07_context_limit_counts_the_prompt_only(attached: Client) -> None:
    limit = PROFILE["ctx_per_slot"]
    used = attached.generate(words(100), max_tokens=1).json()["prompt_tokens"]
    overhead = used - 100
    # The largest prompt leaves room for one token, whatever max_tokens asks for.
    body = attached.generate(words(limit - 1 - overhead), max_tokens=500).json()
    assert body["prompt_tokens"] == limit - 1
    assert (body["finish_reason"], body["completion_tokens"]) == ("length", 1)
    expect_error(attached.generate(words(limit - overhead), max_tokens=1), "CONTEXT_OVERFLOW")


@pytest.mark.skipif(CPU, reason="slow on CPU")
def test_ct3_t08_busy_immediately_and_never_above_slots(attached: Client) -> None:
    slots = PROFILE["slots"]
    with ThreadPoolExecutor(slots) as pool:
        calls = [pool.submit(attached.generate, max_tokens=1500) for _ in range(slots)]
        wait_until(lambda: attached.server.busy() == slots)
        start = time.monotonic()
        expect_error(attached.generate(), "BUSY")
        assert time.monotonic() - start < 1
        assert [call.result().status_code for call in calls] == [200] * slots


def test_ct3_t09_timeout_frees_the_slot(attached: Client) -> None:
    expect_error(attached.generate(max_tokens=1900, timeout_s=0.5), "TIMEOUT")
    assert wait_until(lambda: attached.server.busy() == 0) < 2


def test_ct3_t13_top_k_zero_is_disabled(attached: Client) -> None:
    def candidates(top_k: int) -> int:
        body = {
            "prompt": "Once upon a time, there was a",
            "n_predict": 1,
            "temperature": 1.0,
            "top_p": 1.0,
            "top_k": top_k,
            "min_p": 0.0,
            "n_probs": 1000,
            "post_sampling_probs": True,
        }
        reply = attached.server.http.post("/completion", json=body).json()
        return len(reply["completion_probabilities"][0]["top_probs"])

    assert candidates(40) == 40
    assert candidates(0) == 1000


def test_ct3_t13_same_seed_same_reply_one_at_a_time(attached: Client) -> None:
    """Holds only with ``--no-cache-prompt`` and without parallel calls (week2_smoke.md)."""
    for temperature in (0.0, 0.8):
        replies = {attached.generate(temperature=temperature).json()["text"] for _ in range(5)}
        assert len(replies) == 1


def test_constraints_are_enforced_or_rejected(attached: Client) -> None:
    schema = {
        "type": "object",
        "properties": {"a": {"enum": ["x"]}},
        "required": ["a"],
        "additionalProperties": False,
    }
    good = attached.generate(constraint={"kind": "json_schema", "json_schema": schema}).json()
    assert "".join(good["text"].split()) == '{"a":"x"}'
    good = attached.generate(constraint={"kind": "gbnf", "gbnf": 'root ::= "yes"'}).json()
    assert (good["text"], good["finish_reason"]) == ("yes", "stop")
    for bad in (
        {"kind": "json_schema", "json_schema": {"type": "nonsense"}},
        {"kind": "gbnf", "gbnf": "root ::= ((("},
    ):
        expect_error(attached.generate(constraint=bad), "CONSTRAINT_REJECTED")


def test_thinking_text_stays_in_the_reply(tmp_path: Path) -> None:
    template = tmp_path / "thinking.jinja"
    template.write_text(
        "{% for m in messages %}<|im_start|>{{ m.role }}\n"
        "{% if m.reasoning_content %}<think>\n{{ m.reasoning_content }}\n</think>\n\n{% endif %}"
        "{{ m.content }}<|im_end|>\n{% endfor %}"
        "{% if add_generation_prompt %}<|im_start|>assistant\n{% endif %}",
        encoding="utf-8",
    )
    grammar = 'root ::= "<think>\\nplan\\n</think>\\n\\nanswer"'
    with (
        launch(tmp_path / "server.log", "--chat-template-file", str(template)) as server,
        service_for(server, tmp_path) as running,
    ):
        assert running.attach().status_code == 200
        # The template really makes this build split the reply when it is not told otherwise.
        direct = {"messages": STORY, "grammar": grammar, "max_tokens": 40}
        reply = server.http.post("/v1/chat/completions", json=direct).json()
        assert reply["choices"][0]["message"]["content"] == "answer"
        text = running.generate(constraint={"kind": "gbnf", "gbnf": grammar}).json()["text"]
        assert text == "<think>\nplan\n</think>\n\nanswer"


# /v1/score (CT3-T12, service side: P5 checks T1, T3 one call at a time, T5)

GOLD = '{"name": "list_files", "arguments": {"path": "/home"}}'
ASK = [
    {"role": "system", "content": "Reply with a JSON tool call."},
    {"role": "user", "content": "List the files in /home."},
]


def score(client: Client, target: str = GOLD, **changes: object) -> httpx.Response:
    body = {
        "request_id": str(uuid.uuid4()),
        "model_id": "model_a",
        "messages": ASK,
        "target_text": target,
        **changes,
    }
    return client.http.post("/v1/score", json=body)


def test_ct3_t12_one_value_per_token(attached: Client) -> None:
    response = score(attached)
    assert response.status_code == 200, response.text
    result = response.json()
    tokens = attached.server.http.post(
        "/tokenize", json={"content": GOLD, "with_pieces": True, "parse_special": False}
    ).json()["tokens"]
    assert [t["token_id"] for t in result["tokens"]] == [t["id"] for t in tokens]
    assert [t["token"] for t in result["tokens"]] == [t["piece"] for t in tokens]
    assert all(t["logprob"] <= 0 for t in result["tokens"])
    assert result["logprob_kind"] == "unconstrained"


def test_ct3_t12_values_are_unconstrained(attached: Client) -> None:
    """The first value equals the model's own probability of that token, without any grammar."""
    first = score(attached).json()["tokens"][0]
    template = attached.server.http.post("/apply-template", json={"messages": ASK}).json()
    free = attached.server.http.post(
        "/completion",
        json={"prompt": template["prompt"], "n_predict": 1, "n_probs": 200, "temperature": 0},
    ).json()
    candidates = free["completion_probabilities"][0]["top_logprobs"]
    # Not what the model would choose: forcing really happened.
    assert candidates[0]["id"] != first["token_id"]
    (match,) = [c for c in candidates if c["id"] == first["token_id"]]
    assert match["logprob"] == pytest.approx(first["logprob"], abs=1e-6)


def test_ct3_t12_repeats_one_at_a_time_are_identical(attached: Client) -> None:
    runs = [score(attached, sampling={"seed": seed}).json()["tokens"] for seed in (1, 2, 3)]
    assert runs[0] == runs[1] == runs[2]


def test_score_character_split_across_tokens_is_internal_error(attached: Client) -> None:
    # Both characters are tokenised as two or more byte pieces by Qwen2.5.
    expect_error(score(attached, target="\U0001f9ec \U00020000"), "INTERNAL_ERROR")


def test_score_context_overflow(attached: Client) -> None:
    expect_error(score(attached, target="word " * PROFILE["ctx_per_slot"]), "CONTEXT_OVERFLOW")
    assert attached.server.busy() == 0


def test_score_timeout_frees_the_slot(client: Client, tmp_path: Path) -> None:
    with service_for(client.server, tmp_path, generate_timeout_s=0.5) as short:
        assert short.attach().status_code == 200
        expect_error(score(short, target="word " * 3000), "TIMEOUT")
        assert wait_until(lambda: client.server.busy() == 0) < 2


# hp_llmops against the real model and server


def test_llmops_reads_what_the_server_reports(client: Client) -> None:
    assert MODEL
    metadata = read_metadata(MODEL)
    models = client.server.http.get("/v1/models").json()
    assert "data" in models, models
    model = models["data"][0]["meta"]
    assert metadata.n_ctx_train == model["n_ctx_train"]
    props = client.server.http.get("/props").json()
    assert metadata.chat_template is not None
    # The server drops the template's final newline; the reader keeps the file's exact text.
    assert metadata.chat_template.rstrip("\n") == props["chat_template"]
    assert (
        supports_system_role(metadata.chat_template)
        is (props["chat_template_caps"]["supports_system_role"])
    )
    assert file_sha256(MODEL) == client.server.facts["model_sha256"]


def test_llmops_readiness_smoke(client: Client) -> None:
    async def run() -> SmokeResult:
        llama = LlamaClient(client.server.url)
        try:
            return await run_smoke(
                llama, "model_a", PROFILE["slots"], PROFILE["ctx_per_slot"], timeout_s=60
            )
        finally:
            await llama.aclose()

    result = asyncio.run(run())
    assert result.passed, result.checks


# Jobs (CT3-T10, service side) against the real server


def run_job(client: Client, body: dict[str, Any], watch: Callable[[], None] | None = None) -> Any:
    response = client.http.post("/v1/jobs", json={"request_id": str(uuid.uuid4()), **body})
    assert response.status_code == 200, response.text
    job_id = response.json()["job_id"]
    deadline = time.monotonic() + 120
    while True:
        status = client.http.get(f"/v1/jobs/{job_id}", params={"request_id": str(uuid.uuid4())})
        if status.json()["state"] in ("succeeded", "failed", "cancelled"):
            break
        if watch is not None:
            watch()
        assert time.monotonic() < deadline
        time.sleep(0.02)
    result = client.http.get(f"/v1/jobs/{job_id}/result", params={"request_id": str(uuid.uuid4())})
    return status.json(), result.json()


def test_jobs_batch_stays_within_the_slots(attached: Client) -> None:
    item = {
        "messages": STORY,
        "constraint": {"kind": "none"},
        "sampling": {"temperature": 0.0, "top_p": 1.0, "top_k": 0, "seed": 1, "max_tokens": 64},
    }
    items = [{"item_key": f"k{i}", **item} for i in range(6)]
    busiest: list[int] = []
    status, result = run_job(
        attached,
        {"type": "generate_batch", "model_id": "model_a", "items": items},
        watch=lambda: busiest.append(attached.server.busy()),
    )
    assert status["state"] == "succeeded", status
    assert max(busiest) <= PROFILE["slots"]
    replies = [i["reply"] for i in result["result"]["items"]]
    assert [i["item_key"] for i in result["result"]["items"]] == [f"k{i}" for i in range(6)]
    assert all(r["completion_tokens"] > 0 for r in replies)


def test_jobs_model_verify_on_the_real_file(attached: Client) -> None:
    facts = attached.server.facts
    body = {
        "type": "model_verify",
        "model_id": "model_a",
        "model_sha256": facts["model_sha256"],
        **{k: facts[k] for k in ("model_path", "slots", "ctx_per_slot", "gpu_layers")},
        **{k: facts[k] for k in ("cache_type_k", "cache_type_v")},
    }
    status, result = run_job(attached, body)
    assert status["state"] == "succeeded", status
    report = result["result"]
    assert report["sha256_matches"] is True
    assert report["supports_system_role"] is True
    assert report["metadata"]["n_layers"] == 24
    assert all(check["passed"] for check in report["readiness"]), report["readiness"]

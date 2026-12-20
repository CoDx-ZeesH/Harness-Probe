"""CT3-T06 to T09 and CT3-T13 against a real ``llama-server`` and a small model.

Skipped unless both variables are set:

    HP_REAL_LLAMA_SERVER  path of the llama-server binary
    HP_REAL_MODEL         path of a GGUF file

``HP_REAL_CPU=1`` uses the ``cpu_smoke`` settings instead of ``laptop_6gb``.
"""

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
from hp_inference.settings import Settings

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
            yield RealServer(f"http://127.0.0.1:{port}", facts, http)
        finally:
            process.terminate()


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
def service_for(server: RealServer, data_dir: Path) -> Iterator[Client]:
    settings = Settings(api_token=TOKEN, data_dir=data_dir, llama_url=server.url)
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

import hashlib
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from fastapi import FastAPI
from mock_llama_server import MockLlamaServer

from hp_inference.app import create_app
from hp_inference.settings import Settings

TOKEN = "test-token-3f9a"
HEADERS = {"Authorization": f"Bearer {TOKEN}", "X-HP-Contract": "1"}


@pytest.fixture
def mock(tmp_path: Path) -> Iterator[MockLlamaServer]:
    gguf = tmp_path / "model.gguf"
    gguf.write_bytes(b"GGUF test weights")
    with MockLlamaServer(model_path=str(gguf)) as server:
        yield server


@dataclass
class Service:
    """A running service with a client that sends the required headers."""

    app: FastAPI
    http: httpx.Client
    mock: MockLlamaServer

    def attach_body(self, **changes: object) -> dict[str, Any]:
        weights = Path(self.mock.model_path).read_bytes()
        return {
            "request_id": str(uuid.uuid4()),
            "model_id": "model_a",
            "model_path": self.mock.model_path,
            "model_sha256": hashlib.sha256(weights).hexdigest(),
            "llama_cpp_build": "b0000",
            "llama_cpp_version": "version: 0.0.0-dev (build 0000, commit 0abc123)",
            "slots": 2,
            "ctx_per_slot": 4096,
            "cache_type_k": "q8_0",
            "cache_type_v": "q8_0",
            "flash_attn": True,
            "gpu_layers": "all",
            **changes,
        }

    def attach(self, **changes: object) -> httpx.Response:
        return self.http.post("/v1/runtime/attach", json=self.attach_body(**changes))

    def generate_body(self, **changes: object) -> dict[str, Any]:
        return {
            "request_id": str(uuid.uuid4()),
            "model_id": "model_a",
            "messages": [{"role": "user", "content": "hi"}],
            "constraint": {"kind": "none"},
            "sampling": {
                "temperature": 0.0,
                "top_p": 1.0,
                "top_k": 0,
                "seed": 3042,
                "max_tokens": 64,
            },
            **changes,
        }

    def generate(self, **changes: object) -> httpx.Response:
        return self.http.post("/v1/generate", json=self.generate_body(**changes))

    def status(self) -> dict[str, Any]:
        response = self.http.get("/v1/runtime/status", params={"request_id": str(uuid.uuid4())})
        result: dict[str, Any] = response.json()
        return result


type StartService = Callable[[], Service]


@contextmanager
def serve(app: FastAPI, client_timeout_s: float = 10) -> Iterator[httpx.Client]:
    """Run the app on a free port and yield a client that sends the required headers."""
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_config=None, access_log=False)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert thread.is_alive() and time.monotonic() < deadline, "service did not start"
        time.sleep(0.005)
    port = server.servers[0].sockets[0].getsockname()[1]
    # verify=False: plain HTTP, and building a TLS context per test is slow.
    with httpx.Client(
        base_url=f"http://127.0.0.1:{port}", headers=HEADERS, timeout=client_timeout_s, verify=False
    ) as http:
        yield http
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture
def start_service(mock: MockLlamaServer, tmp_path: Path) -> Iterator[StartService]:
    with ExitStack() as running:

        def start() -> Service:
            settings = Settings(
                api_token=TOKEN,
                data_dir=tmp_path,
                llama_url=mock.url,
                generate_timeout_s=10,
                attach_timeout_s=0.5,
                ready_poll_s=0.01,
            )
            app = create_app(settings)
            return Service(app, running.enter_context(serve(app)), mock)

        yield start


@pytest.fixture
def service(start_service: StartService) -> Service:
    return start_service()


@pytest.fixture
def attached(service: Service) -> Service:
    response = service.attach()
    assert response.status_code == 200, response.text
    return service

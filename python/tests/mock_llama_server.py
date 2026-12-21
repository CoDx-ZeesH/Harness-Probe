"""MockLlamaServer: CPU-only test double for ``llama-server`` (CT-3 section 3.5).

Never used for data collection. Paths, reply shapes and error messages imitate build b13368
(``docs/week2_smoke.md``).
"""

import contextlib
import json
import select
import socket
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import TracebackType
from typing import Any, Literal, Self

GRAMMAR_REJECTED = "Failed to initialize samplers: failed to parse grammar"

type Fault = Literal[
    "grammar_rejected",
    "context_overflow",
    "server_error",
    "drop_before_reply",
    "drop_mid_reply",
    "error_mid_reply",
]


@dataclass(frozen=True)
class Reply:
    """One scripted chat reply."""

    chunks: tuple[str, ...] = ("ok",)
    finish_reason: str = "stop"
    prompt_tokens: int = 10
    completion_tokens: int = 2
    cached_prompt_tokens: int | None = None
    delay_s: float = 0.0
    chunk_delay_s: float = 0.0
    fault: Fault | None = None


@dataclass
class Received:
    method: str
    path: str
    body: Any


class ClientGoneError(Exception):
    """The client closed its connection while a reply was being produced."""


@dataclass
class MockLlamaServer:
    slots: int = 2
    ctx_per_slot: int = 4096
    build_info: str = "b0000-0abc123"
    model_path: str = "model.gguf"
    not_ready_polls: int = 0
    default_reply: Reply = field(default_factory=Reply)

    def __post_init__(self) -> None:
        self.replies: deque[Reply] = deque()
        self.requests: list[Received] = []
        self.active = 0
        self.max_active = 0
        self.aborted = 0
        self._lock = threading.Lock()
        self._httpd = _Server(("127.0.0.1", 0), _Handler)
        self._httpd.mock = self
        self._thread = threading.Thread(
            target=self._httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        )

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._httpd.server_address[1]}"

    def __enter__(self) -> Self:
        self._thread.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.stop()

    def stop(self) -> None:
        """Behave like a dead process: refuse new connections and close open ones."""
        if self._thread.is_alive():
            self._httpd.shutdown()
            self._thread.join()
        self._httpd.server_close()
        self._httpd.close_connections()

    def script(self, *replies: Reply) -> None:
        self.replies.extend(replies)

    def chat_requests(self) -> list[Any]:
        return [r.body for r in self.requests if r.path == "/v1/chat/completions"]

    def wait_idle(self, timeout_s: float = 5.0) -> bool:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if self.active == 0:
                return True
            time.sleep(0.01)
        return False

    # Called from handler threads.

    def record(self, received: Received) -> None:
        with self._lock:
            self.requests.append(received)

    def take_reply(self) -> Reply:
        with self._lock:
            return self.replies.popleft() if self.replies else self.default_reply

    def take_ready(self) -> bool:
        with self._lock:
            if self.not_ready_polls > 0:
                self.not_ready_polls -= 1
                return False
            return True

    def begin(self) -> None:
        with self._lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)

    def end(self, *, aborted: bool) -> None:
        with self._lock:
            self.active -= 1
            self.aborted += aborted


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    mock: MockLlamaServer

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self._connections: set[socket.socket] = set()

    def get_request(self) -> tuple[socket.socket, Any]:
        connection, address = super().get_request()
        self._connections.add(connection)
        return connection, address

    def close_connections(self) -> None:
        for connection in self._connections:
            # Already closed by its handler, or by the peer.
            with contextlib.suppress(OSError):
                connection.shutdown(socket.SHUT_RDWR)


def tokenize(text: str) -> list[int]:
    """Deterministic stand-in tokenizer: one token per whitespace-separated piece."""
    return [sum(piece.encode("utf-8")) % 32000 for piece in text.split()]


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: _Server

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def handle_one_request(self) -> None:
        try:
            super().handle_one_request()
        except ConnectionError:
            self.close_connection = True

    def do_GET(self) -> None:
        mock = self.server.mock
        mock.record(Received("GET", self.path, None))
        if self.path == "/health":
            if mock.take_ready():
                self._json(200, {"status": "ok"})
            else:
                self._error(503, "Loading model", "unavailable_error")
        elif self.path == "/props":
            self._json(
                200,
                {
                    "default_generation_settings": {"n_ctx": mock.ctx_per_slot},
                    "total_slots": mock.slots,
                    "model_path": mock.model_path,
                    "build_info": mock.build_info,
                    "chat_template": "",
                },
            )
        elif self.path == "/slots":
            busy = mock.active
            self._json(200, [{"id": i, "is_processing": i < busy} for i in range(mock.slots)])
        else:
            self._error(404, "File Not Found", "not_found_error")

    def do_POST(self) -> None:
        mock = self.server.mock
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        mock.record(Received("POST", self.path, body))
        if self.path == "/tokenize":
            self._json(200, {"tokens": tokenize(body["content"])})
        elif self.path == "/completion":
            tokens = tokenize(body["prompt"])
            self._json(
                200,
                {
                    "content": "",
                    "completion_probabilities": [
                        {"id": t, "token": str(t), "logprob": -(t % 100) / 100} for t in tokens
                    ],
                },
            )
        elif self.path == "/v1/chat/completions":
            mock.begin()
            aborted = False
            try:
                self._chat(mock.take_reply())
            except (ClientGoneError, ConnectionError):
                aborted = True
                self.close_connection = True
            finally:
                mock.end(aborted=aborted)
        else:
            self._error(404, "File Not Found", "not_found_error")

    def _chat(self, reply: Reply) -> None:
        self._wait(reply.delay_s)
        match reply.fault:
            case "grammar_rejected":
                return self._error(400, GRAMMAR_REJECTED, "invalid_request_error")
            case "context_overflow":
                message = "request (6030 tokens) exceeds the available context size (4096 tokens)"
                return self._error(400, message, "exceed_context_size_error")
            case "server_error":
                return self._error(500, "internal error", "server_error")
            case "drop_before_reply":
                return self._drop()
            case _:
                pass

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        self._event({"choices": [{"index": 0, "delta": {"role": "assistant", "content": None}}]})
        for text in reply.chunks:
            self._event({"choices": [{"index": 0, "delta": {"content": text}}]})
            self._wait(reply.chunk_delay_s)
        if reply.fault == "drop_mid_reply":
            return self._drop()
        if reply.fault == "error_mid_reply":
            error = {"code": 500, "message": "decode failed", "type": "server_error"}
            self._event({"error": error})
            self._chunk(b"")
            return None
        self._event({"choices": [{"index": 0, "delta": {}, "finish_reason": reply.finish_reason}]})
        timings: dict[str, Any] = {
            "prompt_n": reply.prompt_tokens,
            "prompt_ms": 20.0,
            "prompt_per_second": 500.0,
            "predicted_n": reply.completion_tokens,
            "predicted_ms": 40.0,
            "predicted_per_second": 50.0,
        }
        usage: dict[str, Any] = {
            "prompt_tokens": reply.prompt_tokens,
            "completion_tokens": reply.completion_tokens,
        }
        if reply.cached_prompt_tokens is not None:
            usage["prompt_tokens_details"] = {"cached_tokens": reply.cached_prompt_tokens}
        self._event({"choices": [], "usage": usage, "timings": timings})
        self._chunk(b"data: [DONE]\n\n")
        self._chunk(b"")
        return None

    def _wait(self, seconds: float) -> None:
        """Sleep, but stop at once when the client disconnects, as llama-server does."""
        deadline = time.monotonic() + seconds
        while (left := deadline - time.monotonic()) > 0:
            readable, _, _ = select.select([self.connection], [], [], min(left, 0.02))
            if readable and self.connection.recv(1, socket.MSG_PEEK) == b"":
                raise ClientGoneError

    def _drop(self) -> None:
        self.wfile.flush()
        self.connection.shutdown(socket.SHUT_RDWR)
        self.close_connection = True

    def _event(self, data: object) -> None:
        self._chunk(b"data: " + json.dumps(data, ensure_ascii=False).encode("utf-8") + b"\n\n")

    def _chunk(self, data: bytes) -> None:
        self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
        self.wfile.flush()

    def _error(self, code: int, message: str, kind: str) -> None:
        self._json(code, {"error": {"code": code, "message": message, "type": kind}})

    def _json(self, status: int, data: object) -> None:
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

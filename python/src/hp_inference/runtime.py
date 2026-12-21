"""Attachment state and the operations on the attached server (CT-3 sections 3.2 and 3.3)."""

import asyncio
import hashlib
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from hp_inference.canonical import canonical_sha256
from hp_inference.errors import ApiError, attach_mismatch
from hp_inference.llama_client import LlamaClient, ServerProperties, parse_build_info
from hp_inference.models import (
    AttachedServer,
    AttachRequest,
    AttachResponse,
    GenerateRequest,
    GenerateResponse,
    LaunchFacts,
    ScoreRequest,
    ScoreResponse,
)
from hp_inference.settings import Settings

# llama-server does not report these over HTTP (measured on b13368, CT3-OP-2).
_NEVER_EXPOSED = ["cache_type_k", "cache_type_v", "flash_attn", "gpu_layers"]


def server_fingerprint(facts: LaunchFacts) -> str:
    """C3-D-1. The same setup after a restart gives the same value."""
    return canonical_sha256({name: getattr(facts, name) for name in LaunchFacts.model_fields})


@dataclass(frozen=True)
class Comparison:
    mismatches: list[tuple[str, object, object]]
    unverified: list[str]


def compare_properties(request: AttachRequest, props: ServerProperties) -> Comparison:
    mismatches: list[tuple[str, object, object]] = []
    unverified: list[str] = []

    def check(name: str, actual: object, matches: bool) -> None:
        if actual is None:
            unverified.append(name)
        elif not matches:
            mismatches.append((name, getattr(request, name), actual))

    path = props.model_path
    check("model_path", path, path is not None and _same_path(path, request.model_path))

    build = parse_build_info(props.build_info) if props.build_info is not None else None
    tag, version = build or (props.build_info, props.build_info)
    check("llama_cpp_build", tag, tag == request.llama_cpp_build)
    version_matches = build is not None and build[1] in request.llama_cpp_version
    check("llama_cpp_version", version, version_matches)

    check("slots", props.slots, props.slots == request.slots)
    check("ctx_per_slot", props.ctx_per_slot, props.ctx_per_slot == request.ctx_per_slot)
    return Comparison(mismatches, unverified + _NEVER_EXPOSED)


def _same_path(left: str, right: str) -> bool:
    return os.path.normcase(Path(left).resolve()) == os.path.normcase(Path(right).resolve())


def _file_sha256(path: str) -> str | None:
    try:
        with open(path, "rb") as file:
            return hashlib.file_digest(file, "sha256").hexdigest()
    except OSError:
        return None


class Runtime:
    """State is touched only on the event loop, so the counter needs no lock."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = LlamaClient(settings.llama_url)
        self._control = asyncio.Lock()
        self._slot_freed = asyncio.Condition()
        self.attached: AttachedServer | None = None
        self.in_flight = 0
        self.tokens_per_second: float | None = None

    @property
    def client(self) -> LlamaClient:
        return self._client

    async def aclose(self) -> None:
        await self._client.aclose()

    async def attach(self, request: AttachRequest) -> AttachResponse:
        async with self._control:
            await self._clear()
            await self._wait_ready()
            result = compare_properties(request, await self._client.properties())
            mismatches = result.mismatches
            # A GGUF is gigabytes: hash it off the event loop so health polls keep answering.
            actual_sha256 = await asyncio.to_thread(_file_sha256, request.model_path)
            if actual_sha256 != request.model_sha256:
                mismatches = [("model_sha256", request.model_sha256, actual_sha256), *mismatches]
            if mismatches:
                raise attach_mismatch("The running server is not the expected one", mismatches)

            fingerprint = server_fingerprint(request)
            self.attached = AttachedServer(
                model_id=request.model_id,
                server_fingerprint=fingerprint,
                slots=request.slots,
                ctx_per_slot=request.ctx_per_slot,
            )
            return AttachResponse(
                **request.model_dump(exclude={"model_path"}),
                server_fingerprint=fingerprint,
                unverified_settings=result.unverified,
            )

    async def detach(self) -> None:
        async with self._control:
            await self._clear()

    async def _clear(self) -> None:
        self.attached = None
        self.tokens_per_second = None
        # Wakes job items waiting for a slot of the server that is gone.
        async with self._slot_freed:
            self._slot_freed.notify_all()

    async def _wait_ready(self) -> None:
        try:
            async with asyncio.timeout(self._settings.attach_timeout_s):
                while not await self._client.is_ready():
                    await asyncio.sleep(self._settings.ready_poll_s)
        except TimeoutError as exc:
            raise ApiError("SERVER_UNREACHABLE", "llama-server did not become ready") from exc

    def _attached(self, model_id: str) -> AttachedServer:
        server = self.attached
        if server is None:
            raise ApiError("SERVER_UNREACHABLE", "No server is attached")
        if model_id != server.model_id:
            raise attach_mismatch(
                "model_id is not the attached model", [("model_id", model_id, server.model_id)]
            )
        return server

    @asynccontextmanager
    async def slot(self, model_id: str, *, wait: bool = False) -> AsyncIterator[AttachedServer]:
        """Check the attached model and hold one slot for one upstream call.

        Python is the only client of llama-server, so its own count is the busy-slot count.
        Synchronous calls never wait: no free slot is ``BUSY`` (derived rule 6.4). Job items wait
        for a slot, which keeps a batch within the slot count (CT-3 section 3.4).
        """
        server = self._attached(model_id)
        if wait:
            async with self._slot_freed:
                await self._slot_freed.wait_for(
                    lambda: self.attached is not server or self.in_flight < server.slots
                )
            server = self._attached(model_id)
        if self.in_flight >= server.slots:
            raise ApiError("BUSY", "All slots are busy")
        self.in_flight += 1
        try:
            yield server
        finally:
            self.in_flight -= 1
            async with self._slot_freed:
                self._slot_freed.notify_all()

    async def score(self, request: ScoreRequest) -> ScoreResponse:
        async with self.slot(request.model_id) as server:
            result = await self._client.score(
                request, server.ctx_per_slot, self._settings.generate_timeout_s
            )
        return ScoreResponse(
            request_id=request.request_id,
            tokens=result.tokens,
            logprob_kind="unconstrained",
            prompt_tokens=result.prompt_tokens,
            server_fingerprint=server.server_fingerprint,
        )

    async def generate(self, request: GenerateRequest, *, wait: bool = False) -> GenerateResponse:
        async with self.slot(request.model_id, wait=wait) as server:
            result = await self._client.chat(
                request, request.timeout_s or self._settings.generate_timeout_s
            )

        if self.attached is server and result.timings.predicted_per_second is not None:
            self.tokens_per_second = result.timings.predicted_per_second
        # Passed only when reported: the route omits unset fields from the response.
        cached = result.cached_prompt_tokens
        optional = {} if cached is None else {"cached_prompt_tokens": cached}
        return GenerateResponse(
            request_id=request.request_id,
            text=result.text,
            finish_reason=result.finish_reason,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            timings=result.timings,
            server_fingerprint=server.server_fingerprint,
            **optional,
        )

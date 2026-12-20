"""The only HTTP client of ``llama-server`` (CT-3 section 3.5). No retries, no caching.

Upstream paths, parameter names and error shapes are those of build b13368, recorded in
``docs/week2_smoke.md`` and checked by ``tests/test_real_server.py``.
"""

import asyncio
import json
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from hp_inference.errors import ApiError
from hp_inference.models import GbnfConstraint, GenerateRequest, JsonSchemaConstraint, Timings

CHAT_PATH = "/v1/chat/completions"


@dataclass(frozen=True)
class ServerProperties:
    """What the running server reports. ``None`` means it does not expose the value."""

    slots: int | None
    ctx_per_slot: int | None
    model_path: str | None
    build_info: str | None


@dataclass(frozen=True)
class ChatResult:
    text: str
    finish_reason: Literal["stop", "length", "error"]
    prompt_tokens: int | None
    completion_tokens: int | None
    timings: Timings
    cached_prompt_tokens: int | None


def parse_build_info(build_info: str) -> tuple[str, str] | None:
    """Split ``b<number>-<commit>`` into the release tag and its part of the ``--version`` text.

    ``llama-server --version`` prints ``version: 1.2.0-dev (build <number>, commit <commit>)``,
    while the server reports only ``b<number>-<commit>`` over HTTP.
    """
    match = re.fullmatch(r"b([0-9]+)-([0-9a-f]+)", build_info)
    return (f"b{match[1]}", f"build {match[1]}, commit {match[2]}") if match else None


class LlamaClient:
    def __init__(self, base_url: str) -> None:
        # trust_env=False: proxy variables must never redirect loopback traffic.
        self._http = httpx.AsyncClient(base_url=base_url, timeout=None, trust_env=False)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def is_ready(self) -> bool:
        try:
            response = await self._http.get("/health")
        except httpx.TransportError:
            return False
        return response.status_code == 200

    async def properties(self) -> ServerProperties:
        try:
            response = await self._http.get("/props")
            response.raise_for_status()
            props = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ApiError("SERVER_UNREACHABLE", "Cannot read llama-server properties") from exc
        generation = props.get("default_generation_settings") or {}
        return ServerProperties(
            slots=props.get("total_slots"),
            ctx_per_slot=generation.get("n_ctx"),
            model_path=props.get("model_path"),
            build_info=props.get("build_info"),
        )

    async def chat(self, request: GenerateRequest, timeout_s: float) -> ChatResult:
        """One upstream request. Leaving the stream closes the connection and frees the slot."""
        try:
            async with asyncio.timeout(timeout_s):
                return await self._chat(request)
        except TimeoutError as exc:
            raise ApiError("TIMEOUT", f"No complete reply within {timeout_s:g} s") from exc

    async def _chat(self, request: GenerateRequest) -> ChatResult:
        text: list[str] = []
        finish: str | None = None
        usage: dict[str, Any] | None = None
        timings: dict[str, Any] = {}
        try:
            async with self._http.stream("POST", CHAT_PATH, json=_chat_body(request)) as response:
                if response.status_code != 200:
                    await response.aread()
                    raise _upstream_error(_error_object(response), request)
                async for event in _events(response):
                    if "error" in event:
                        if not text:
                            raise _upstream_error(event["error"], request)
                        finish = None
                        break
                    for choice in event.get("choices", []):
                        if content := choice["delta"].get("content"):
                            text.append(content)
                        finish = choice.get("finish_reason") or finish
                    usage = event.get("usage") or usage
                    timings = event.get("timings") or timings
        except (httpx.TransportError, ValueError, KeyError) as exc:
            # ValueError and KeyError: the stream was cut or is not the expected shape.
            if not text:
                raise ApiError("SERVER_UNREACHABLE", "llama-server sent no reply") from exc
            finish = None

        if usage is None or (finish != "stop" and finish != "length"):
            if not text:
                raise ApiError("SERVER_UNREACHABLE", "llama-server sent no complete reply")
            return ChatResult("".join(text), "error", None, None, _timings({}), None)
        return ChatResult(
            text="".join(text),
            finish_reason="stop" if finish == "stop" else "length",
            prompt_tokens=usage["prompt_tokens"],
            completion_tokens=usage["completion_tokens"],
            timings=_timings(timings),
            cached_prompt_tokens=(usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
        )


def _timings(reported: dict[str, Any]) -> Timings:
    return Timings(
        prompt_ms=reported.get("prompt_ms"),
        prompt_per_second=reported.get("prompt_per_second"),
        predicted_ms=reported.get("predicted_ms"),
        predicted_per_second=reported.get("predicted_per_second"),
    )


def _chat_body(request: GenerateRequest) -> dict[str, Any]:
    body: dict[str, Any] = {
        "messages": [m.model_dump() for m in request.messages],
        **request.sampling.model_dump(),
        # Streaming is what makes a partial reply observable (finish_reason = error).
        "stream": True,
        "stream_options": {"include_usage": True},
        # Otherwise the server moves thinking text out of the reply, which must stay unchanged.
        "reasoning_format": "none",
    }
    match request.constraint:
        case JsonSchemaConstraint(json_schema=schema):
            body["json_schema"] = schema
        case GbnfConstraint(gbnf=grammar):
            body["grammar"] = grammar
        case _:
            pass
    return body


async def _events(response: httpx.Response) -> AsyncIterator[dict[str, Any]]:
    """Server-sent ``data:`` events.

    Splits on newline bytes only: httpx's line iterator also splits on characters such as
    U+2028, which may appear unescaped inside a reply.
    """
    buffer = b""
    async for data in response.aiter_bytes():
        buffer += data
        *lines, buffer = buffer.split(b"\n")
        for line in lines:
            payload = line.strip()
            if not payload.startswith(b"data:"):
                continue
            payload = payload.removeprefix(b"data:").strip()
            if payload == b"[DONE]":
                return
            event = json.loads(payload)
            if not isinstance(event, dict):
                raise ValueError("unexpected event")
            yield event


def _error_object(response: httpx.Response) -> object:
    try:
        body = response.json()
    except ValueError:
        return None
    return body.get("error") if isinstance(body, dict) else None


def _upstream_error(error: object, request: GenerateRequest) -> ApiError:
    """Map an upstream error that came without a reply (CT-3 section 3.5)."""
    fields = error if isinstance(error, dict) else {}
    message = str(fields.get("message", "llama-server returned an error"))
    if fields.get("type") == "exceed_context_size_error":
        return ApiError("CONTEXT_OVERFLOW", message)
    about_constraint = "grammar" in message.lower() or "schema" in message.lower()
    if request.constraint.kind != "none" and about_constraint:
        return ApiError("CONSTRAINT_REJECTED", message)
    return ApiError("SERVER_UNREACHABLE", message)

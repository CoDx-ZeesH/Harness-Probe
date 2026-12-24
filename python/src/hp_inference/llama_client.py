"""The only HTTP client of ``llama-server`` (CT-3 section 3.5). No retries, no caching.

Upstream paths, parameter names and error shapes are those of build b13368, recorded in
``docs/week2_smoke.md`` and checked by ``tests/test_real_server.py``.
"""

import asyncio
import json
import math
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from hp_inference.errors import ApiError
from hp_inference.models import (
    GbnfConstraint,
    GenerateRequest,
    JsonSchemaConstraint,
    ScoredToken,
    ScoreRequest,
    Timings,
)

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


@dataclass(frozen=True)
class ScoreResult:
    tokens: list[ScoredToken]
    prompt_tokens: int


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

    async def score(
        self, request: ScoreRequest, ctx_per_slot: int, timeout_s: float
    ) -> ScoreResult:
        """Unconstrained log-probability of each token of ``target_text`` after ``messages``.

        A grammar of token IDs makes the server produce exactly those tokens. The values it reports
        come from the model's distribution before any sampler or grammar, so they are
        unconstrained (docs/week2_smoke.md).
        """
        try:
            async with asyncio.timeout(timeout_s):
                return await self._score(request, ctx_per_slot)
        except TimeoutError as exc:
            raise ApiError("TIMEOUT", f"No complete reply within {timeout_s:g} s") from exc

    async def _score(self, request: ScoreRequest, ctx_per_slot: int) -> ScoreResult:
        try:
            response = await self._http.post(
                "/tokenize",
                json={"content": request.target_text, "with_pieces": True, "parse_special": False},
            )
            response.raise_for_status()
            token_ids = [int(token["id"]) for token in response.json()["tokens"]]
            body: dict[str, Any] = {
                "messages": [m.model_dump() for m in request.messages],
                "grammar": "root ::= " + " ".join(f"<[{token_id}]>" for token_id in token_ids),
                "max_tokens": len(token_ids),
                "temperature": 0.0,
                "logprobs": True,
                "top_logprobs": 1,
                "reasoning_format": "none",
            }
            if request.sampling is not None and request.sampling.seed is not None:
                body["seed"] = request.sampling.seed
            response = await self._http.post(CHAT_PATH, json=body)
            if response.status_code != 200:
                raise _upstream_error(_error_object(response), constrained=False)
            reply = response.json()
            prompt_tokens = int(reply["usage"]["prompt_tokens"])
            entries = reply["choices"][0]["logprobs"]["content"]
        except httpx.HTTPError as exc:
            raise ApiError("SERVER_UNREACHABLE", "llama-server sent no reply") from exc
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            raise ApiError("INTERNAL_ERROR", "llama-server sent an unexpected reply") from exc

        if prompt_tokens + len(token_ids) > ctx_per_slot:
            raise ApiError(
                "CONTEXT_OVERFLOW",
                f"{prompt_tokens} prompt and {len(token_ids)} target tokens exceed {ctx_per_slot}",
            )
        return ScoreResult(_scored_tokens(token_ids, entries), prompt_tokens)

    async def _chat(self, request: GenerateRequest) -> ChatResult:
        constrained = request.constraint.kind != "none"
        text: list[str] = []
        finish: str | None = None
        usage: dict[str, Any] | None = None
        timings: dict[str, Any] = {}
        try:
            async with self._http.stream("POST", CHAT_PATH, json=_chat_body(request)) as response:
                if response.status_code != 200:
                    await response.aread()
                    raise _upstream_error(_error_object(response), constrained)
                async for event in _events(response):
                    if "error" in event:
                        if not text:
                            raise _upstream_error(event["error"], constrained)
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


def _scored_tokens(token_ids: list[int], entries: object) -> list[ScoredToken]:
    """Exactly one finite value per token, in order, or ``INTERNAL_ERROR`` (P5 check T1).

    The server merges tokens that hold only part of a character, so a target containing such a
    character yields fewer entries than tokens.
    """
    found = entries if isinstance(entries, list) else []
    reported = [entry.get("id") if isinstance(entry, dict) else None for entry in found]
    if reported != token_ids:
        raise ApiError(
            "INTERNAL_ERROR",
            f"llama-server scored {len(found)} tokens of {len(token_ids)}, or not the same ones",
        )
    scored: list[ScoredToken] = []
    for entry in found:
        logprob = entry.get("logprob")
        token = entry.get("token")
        if not isinstance(logprob, int | float) or isinstance(logprob, bool):
            raise ApiError("INTERNAL_ERROR", "llama-server returned a token without a value")
        if not math.isfinite(logprob) or not isinstance(token, str):
            raise ApiError("INTERNAL_ERROR", "llama-server returned an invalid token value")
        scored.append(ScoredToken(token_id=entry["id"], token=token, logprob=float(logprob)))
    return scored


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


def _upstream_error(error: object, constrained: bool) -> ApiError:
    """Map an upstream error that came without a reply (CT-3 section 3.5)."""
    fields = error if isinstance(error, dict) else {}
    message = str(fields.get("message", "llama-server returned an error"))
    if fields.get("type") == "exceed_context_size_error":
        return ApiError("CONTEXT_OVERFLOW", message)
    about_constraint = "grammar" in message.lower() or "schema" in message.lower()
    if constrained and about_constraint:
        return ApiError("CONSTRAINT_REJECTED", message)
    return ApiError("SERVER_UNREACHABLE", message)

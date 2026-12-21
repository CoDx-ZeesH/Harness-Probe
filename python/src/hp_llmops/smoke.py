"""Readiness smoke: is the attached ``llama-server`` able to serve this model?

The checks are implementer-defined (CT-3 section 3.4: "pass or fail with the check results").
All upstream calls go through ``hp_inference.llama_client``, the only client of llama-server.
"""

import uuid
from dataclasses import dataclass

from hp_inference.errors import ApiError
from hp_inference.llama_client import LlamaClient
from hp_inference.models import GenerateRequest

SMOKE_PROMPT = "Reply with the word ready."


@dataclass(frozen=True)
class SmokeCheck:
    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class SmokeResult:
    checks: list[SmokeCheck]

    @property
    def passed(self) -> bool:
        return all(check.passed for check in self.checks)


async def run_smoke(
    client: LlamaClient, model_id: str, slots: int, ctx_per_slot: int, timeout_s: float
) -> SmokeResult:
    """Three checks, stopping at the first failure: ready, launch settings, one short reply."""
    checks: list[SmokeCheck] = []
    if not await client.is_ready():
        return SmokeResult([SmokeCheck("ready", False, "llama-server is not ready")])
    checks.append(SmokeCheck("ready", True, "llama-server reports ready"))

    try:
        props = await client.properties()
    except ApiError as exc:
        checks.append(SmokeCheck("settings", False, exc.message))
        return SmokeResult(checks)
    expected = (slots, ctx_per_slot)
    actual = (props.slots, props.ctx_per_slot)
    detail = f"slots and ctx_per_slot: expected {expected}, server reports {actual}"
    checks.append(SmokeCheck("settings", actual == expected, detail))
    if actual != expected:
        return SmokeResult(checks)

    request = GenerateRequest.model_validate(
        {
            "request_id": str(uuid.uuid4()),
            "model_id": model_id,
            "messages": [{"role": "user", "content": SMOKE_PROMPT}],
            "constraint": {"kind": "none"},
            "sampling": {"temperature": 0.0, "top_p": 1.0, "top_k": 0, "seed": 0, "max_tokens": 8},
        }
    )
    try:
        result = await client.chat(request, timeout_s)
    except ApiError as exc:
        checks.append(SmokeCheck("reply", False, f"{exc.code}: {exc.message}"))
        return SmokeResult(checks)
    replied = result.finish_reason != "error" and result.completion_tokens
    detail = f"finish_reason {result.finish_reason}, {result.completion_tokens} tokens"
    checks.append(SmokeCheck("reply", bool(replied), detail))
    return SmokeResult(checks)

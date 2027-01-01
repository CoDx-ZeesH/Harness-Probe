"""Canonical JSON and SHA-256 hashing (CT-1 section 7.3), and the CT-1 hashes built on it.

Details CT-1 does not settle were decided on 2027-01-02 (docs/DECISIONS.md): lowercase hex in
control-character escapes, rejection of decimals with more than six fractional digits, and
``extra: null`` hashing as ``null`` (distinct from ``{}``).
"""

import hashlib
import json
from collections.abc import Mapping
from decimal import Decimal

from pydantic import Field

from hp_inference.contract_types import (
    ConfigId,
    ContractModel,
    ModelId,
    Sha256Hex,
    SliceId,
    Split,
    TaskId,
)

_SIX_PLACES = Decimal("0.000001")


def _check(value: object, path: str) -> None:
    if value is None or isinstance(value, bool | int):
        return
    if isinstance(value, str):
        try:
            value.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError(f"{path}: string is not valid Unicode") from exc
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"{path}: object keys must be strings")
            _check(key, path)
            _check(item, f"{path}.{key}")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _check(item, f"{path}[{index}]")
        return
    raise TypeError(f"{path}: {type(value).__name__} may not appear in a hashed object")


def canonical_json(value: object) -> str:
    """Serialize by CT-1 section 7.3. Floating-point numbers are rejected."""
    _check(value, "$")
    # Python orders str keys by code point and writes the short escapes where they exist.
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def canonical_sha256(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def canonical_decimal(value: float | Decimal) -> str:
    """Encode a decimal field as a string with exactly six fractional digits."""
    if isinstance(value, bool):
        raise TypeError("a boolean is not a decimal")
    number = value if isinstance(value, Decimal) else Decimal(str(value))
    if not number.is_finite():
        raise ValueError("a decimal field must be finite")
    encoded = number.quantize(_SIX_PLACES)
    if encoded != number:
        raise ValueError(f"{value} has more than six fractional digits")
    return format(abs(encoded) if encoded.is_zero() else encoded, "f")


def prompts_sha256(components: Mapping[str, str]) -> str:
    """CT-1 section 8.3: covers every component present."""
    return canonical_sha256({"components": dict(components)})


class SamplingConfig(ContractModel):
    """Canonical sampling configuration (CT-1 section 9) without ``schema_version``."""

    temperature: float
    top_p: float
    top_k: int
    max_tokens: int
    seed_policy: str
    extra: dict[str, str | int | bool] | None = Field(default=None)

    def canonical_object(self) -> dict[str, object]:
        return {
            "temperature": canonical_decimal(self.temperature),
            "top_p": canonical_decimal(self.top_p),
            "top_k": self.top_k,
            "max_tokens": self.max_tokens,
            "seed_policy": self.seed_policy,
            "extra": self.extra,
        }


class ComparabilityInputs(ContractModel):
    """Exactly the inputs of CT-1 section 7.2, apart from the constant ``key_version``."""

    model_sha256: Sha256Hex
    prompts_sha256: Sha256Hex
    sampling: SamplingConfig
    llama_cpp_build: str
    ctx_per_slot: int
    cache_type_k: str
    cache_type_v: str
    flash_attn: bool


def comparability_key(inputs: ComparabilityInputs) -> str:
    return canonical_sha256(
        {
            "key_version": 1,
            "model_sha256": inputs.model_sha256,
            "prompts_sha256": inputs.prompts_sha256,
            "sampling": inputs.sampling.canonical_object(),
            "llama_cpp_build": inputs.llama_cpp_build,
            "ctx_per_slot": inputs.ctx_per_slot,
            "cache_type_k": inputs.cache_type_k,
            "cache_type_v": inputs.cache_type_v,
            "flash_attn": inputs.flash_attn,
        }
    )


class EpisodeKey(ContractModel):
    """Episode logical key (CT-1 section 4.3)."""

    model_id: ModelId
    slice_id: SliceId
    split: Split
    task_id: TaskId
    config_id: ConfigId
    replicate_id: int = Field(ge=0)


def episode_id(key: EpisodeKey) -> str:
    return canonical_sha256(key.model_dump())

"""VRAM estimate (Implementation plan A9).

Model file size + KV cache + overhead. The KV cache is, for every layer on the GPU,
key-value heads * (key head size * bytes per key element + value head size * bytes per value
element) * ``ctx_per_slot`` * ``slots``. With equal sizes and types this is the plan's
2 * layers * KV heads * head size * ``ctx_per_slot`` * slots * bytes of the cache type.

Provisional until the Week-6 benchmark (R3-Z1) calibrates the overhead and records the tolerance.
Known to overestimate for models with sliding-window layers, which need less cache.
"""

from dataclasses import dataclass

from hp_llmops.gguf import GgufMetadata

MIB = 1024 * 1024

# Measured on laptop_6gb with Qwen2.5-0.5B Q4_K_M, build b13368 (docs/llmops_record.md):
# 563 MiB in use = 469 MiB file + 51 MiB KV cache + 43 MiB.
OVERHEAD_BYTES_PROVISIONAL = 43 * MIB

# Bytes per element of each cache type the build accepts (ggml block sizes).
CACHE_TYPE_BYTES: dict[str, float] = {
    "f32": 4.0,
    "f16": 2.0,
    "bf16": 2.0,
    "q8_0": 34 / 32,
    "q4_0": 18 / 32,
    "q4_1": 20 / 32,
    "iq4_nl": 18 / 32,
    "q5_0": 22 / 32,
    "q5_1": 24 / 32,
}


@dataclass(frozen=True)
class VramEstimate:
    weights_bytes: int
    kv_cache_bytes: int
    overhead_bytes: int

    @property
    def total_bytes(self) -> int:
        return self.weights_bytes + self.kv_cache_bytes + self.overhead_bytes

    def fits(self, vram_gb: float) -> bool:
        return self.total_bytes <= vram_gb * 1024 * MIB


def estimate_vram(
    metadata: GgufMetadata,
    file_size_bytes: int,
    *,
    slots: int,
    ctx_per_slot: int,
    cache_type_k: str,
    cache_type_v: str,
    gpu_layers: int | str,
    overhead_bytes: int = OVERHEAD_BYTES_PROVISIONAL,
) -> VramEstimate:
    if cache_type_k not in CACHE_TYPE_BYTES or cache_type_v not in CACHE_TYPE_BYTES:
        raise ValueError(f"unknown cache type: {cache_type_k}, {cache_type_v}")
    if slots < 1 or ctx_per_slot < 1:
        raise ValueError("slots and ctx_per_slot must be positive")
    if gpu_layers == "all":
        on_gpu = metadata.n_layers
    elif isinstance(gpu_layers, int) and not isinstance(gpu_layers, bool) and gpu_layers >= 0:
        on_gpu = min(gpu_layers, metadata.n_layers)
    else:
        raise ValueError(f"gpu_layers must be 'all' or a non-negative integer: {gpu_layers}")
    if on_gpu == 0:
        return VramEstimate(0, 0, 0)

    per_token = sum(
        heads
        * (
            metadata.head_dim * CACHE_TYPE_BYTES[cache_type_k]
            + metadata.value_head_dim * CACHE_TYPE_BYTES[cache_type_v]
        )
        for heads in metadata.kv_heads_per_layer[:on_gpu]
    )
    return VramEstimate(
        weights_bytes=round(file_size_bytes * on_gpu / metadata.n_layers),
        kv_cache_bytes=round(per_token * ctx_per_slot * slots),
        overhead_bytes=overhead_bytes,
    )

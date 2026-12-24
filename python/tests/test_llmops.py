"""hp_llmops: GGUF metadata, SHA-256, system-role check, VRAM estimate, readiness smoke."""

import asyncio
import hashlib
from pathlib import Path

import pytest
from gguf_writer import ARRAY, CHATML, INT32, STRING, UINT32, UINT64, qwen_like, write_gguf
from mock_llama_server import MockLlamaServer, Reply

from hp_inference.llama_client import LlamaClient
from hp_llmops.gguf import GgufError, read_header, read_metadata
from hp_llmops.sha import ModelHashMismatch, file_sha256, verify_sha256
from hp_llmops.smoke import SmokeResult, run_smoke
from hp_llmops.system_role import ChatTemplateError, supports_system_role
from hp_llmops.vram import CACHE_TYPE_BYTES, MIB, OVERHEAD_BYTES_PROVISIONAL, estimate_vram

# GGUF metadata


def test_reads_the_metadata_model_verify_needs(tmp_path: Path) -> None:
    metadata = read_metadata(write_gguf(tmp_path / "m.gguf", qwen_like()))
    assert metadata.architecture == "qwen2"
    assert (metadata.n_layers, metadata.n_kv_heads, metadata.n_ctx_train) == (24, 2, 32768)
    # Not stated in the header: embedding length / head count = 896 / 14.
    assert (metadata.head_dim, metadata.value_head_dim) == (64, 64)
    assert metadata.chat_template == CHATML
    assert metadata.kv_heads_per_layer == (2,) * 24


def test_stated_head_sizes_win(tmp_path: Path) -> None:
    fields = qwen_like(
        **{
            "qwen2.attention.key_length": (UINT32, 128),
            "qwen2.attention.value_length": (UINT32, 96),
        }
    )
    metadata = read_metadata(write_gguf(tmp_path / "m.gguf", fields))
    assert (metadata.head_dim, metadata.value_head_dim) == (128, 96)


def test_key_value_heads_may_vary_per_layer(tmp_path: Path) -> None:
    heads = [2, 4, 0] * 8
    fields = qwen_like(**{"qwen2.attention.head_count_kv": (ARRAY, (INT32, heads))})
    metadata = read_metadata(write_gguf(tmp_path / "m.gguf", fields))
    assert metadata.kv_heads_per_layer == tuple(heads)
    assert metadata.n_kv_heads == 4


def test_kv_heads_default_to_heads_and_template_is_optional(tmp_path: Path) -> None:
    fields = qwen_like()
    del fields["qwen2.attention.head_count_kv"], fields["tokenizer.chat_template"]
    metadata = read_metadata(write_gguf(tmp_path / "m.gguf", fields))
    assert (metadata.n_kv_heads, metadata.chat_template) == (14, None)


def test_header_values_and_skipped_vocabulary(tmp_path: Path) -> None:
    fields = qwen_like(
        **{"general.size": (UINT64, 2**40), "general.tags": (ARRAY, (STRING, ["x"]))}
    )
    header = read_header(write_gguf(tmp_path / "m.gguf", fields, version=2))
    assert header["general.size"] == 2**40
    assert header["general.tags"] == ["x"]
    assert header["tokenizer.ggml.tokens"] == []
    assert header["tokenizer.ggml.add_bos_token"] is False
    assert header["qwen2.rope.freq_base"] == 1000000.0


@pytest.mark.parametrize(
    "fields",
    [
        {k: v for k, v in qwen_like().items() if k != "qwen2.block_count"},
        {k: v for k, v in qwen_like().items() if k != "general.architecture"},
        qwen_like(**{"qwen2.block_count": (STRING, "24")}),
        qwen_like(**{"qwen2.attention.head_count_kv": (ARRAY, (INT32, [2, 2]))}),
        qwen_like(**{"qwen2.attention.head_count": (UINT32, 13)}),
    ],
)
def test_unusable_metadata_is_rejected(tmp_path: Path, fields: dict[str, object]) -> None:
    with pytest.raises(GgufError):
        read_metadata(write_gguf(tmp_path / "m.gguf", fields))  # type: ignore[arg-type]


def test_files_that_are_not_readable_gguf(tmp_path: Path) -> None:
    good = write_gguf(tmp_path / "good.gguf", qwen_like()).read_bytes()
    for name, data in {
        "magic": b"GGML" + good[4:],
        "version": good[:4] + (1).to_bytes(4, "little") + good[8:],
        "truncated": good[: len(good) // 2],
    }.items():
        (tmp_path / name).write_bytes(data)
        with pytest.raises(GgufError):
            read_metadata(tmp_path / name)


# SHA-256


def test_sha256_match_and_mismatch(tmp_path: Path) -> None:
    path = tmp_path / "m.gguf"
    path.write_bytes(b"weights")
    good = hashlib.sha256(b"weights").hexdigest()
    assert file_sha256(path) == verify_sha256(path, good) == good
    with pytest.raises(ModelHashMismatch) as raised:
        verify_sha256(path, "0" * 64)
    assert raised.value.code == "MODEL_HASH_MISMATCH"
    assert (raised.value.expected, raised.value.actual) == ("0" * 64, good)


# System role

GEMMA_LIKE = (
    "{% for message in messages %}{% if message['role'] == 'system' %}"
    "{{ raise_exception('System role not supported') }}{% endif %}"
    "<start_of_turn>{{ message['role'] }}\n{{ message['content'] }}<end_of_turn>\n"
    "{% endfor %}{% if add_generation_prompt %}<start_of_turn>model\n{% endif %}"
)
DROPS_SYSTEM = (
    "{% for message in messages %}{% if message['role'] != 'system' %}"
    "[{{ message['content'] }}]{% endif %}{% endfor %}"
)
FOLDS_SYSTEM = (
    "{% set ns = namespace(sys='') %}{% for m in messages %}{% if m['role'] == 'system' %}"
    "{% set ns.sys = m['content'] + '\n' %}{% continue %}{% endif %}"
    "<{{ m['role'] }}>{{ ns.sys }}{{ m['content'] }}{% set ns.sys = '' %}{% endfor %}"
)


def test_system_role_support() -> None:
    assert supports_system_role(CHATML) is True
    assert supports_system_role(GEMMA_LIKE) is False
    assert supports_system_role(DROPS_SYSTEM) is False
    # The template accepts the role by folding it itself; llama.cpp reports the same.
    assert supports_system_role(FOLDS_SYSTEM) is True


def test_generation_tag_is_rendered_as_plain_text() -> None:
    # SmolLM3's template marks assistant text with this Hugging Face tag.
    template = (
        "{% for m in messages %}<{{ m['role'] }}>"
        "{% if m['role'] == 'assistant' %}{% generation %}{{ m['content'] }}{% endgeneration %}"
        "{% else %}{{ m['content'] }}{% endif %}{% endfor %}"
    )
    assert supports_system_role(template) is True


def test_unusable_templates() -> None:
    for template in ("{{ raise_exception('no') }}", "{% for %}", "no messages here"):
        with pytest.raises(ChatTemplateError):
            supports_system_role(template)


def test_templates_run_sandboxed() -> None:
    with pytest.raises(ChatTemplateError):
        supports_system_role("{{ messages.__class__.__mro__ }}{{ ''.__class__.mro() }}")


# VRAM


def test_kv_cache_follows_the_plan_formula(tmp_path: Path) -> None:
    metadata = read_metadata(write_gguf(tmp_path / "m.gguf", qwen_like()))
    estimate = estimate_vram(
        metadata,
        491_400_032,
        slots=2,
        ctx_per_slot=4096,
        cache_type_k="q8_0",
        cache_type_v="q8_0",
        gpu_layers="all",
    )
    # 2 x layers x KV heads x head size x ctx_per_slot x slots x bytes of the cache type.
    assert estimate.kv_cache_bytes == 2 * 24 * 2 * 64 * 4096 * 2 * 34 / 32
    # llama-server b13368 reported 51.00 MiB for this model and profile.
    assert estimate.kv_cache_bytes / MIB == 51.0
    assert estimate.weights_bytes == 491_400_032
    assert estimate.overhead_bytes == OVERHEAD_BYTES_PROVISIONAL
    assert estimate.total_bytes == 491_400_032 + estimate.kv_cache_bytes + 43 * MIB
    assert estimate.fits(6)
    assert not estimate.fits(0.5)


def test_mixed_cache_types_partial_offload_and_errors(tmp_path: Path) -> None:
    metadata = read_metadata(write_gguf(tmp_path / "m.gguf", qwen_like()))

    def estimate(**changes: object) -> int:
        settings: dict[str, object] = {
            "slots": 1,
            "ctx_per_slot": 1000,
            "cache_type_k": "f16",
            "cache_type_v": "q4_0",
            "gpu_layers": 12,
            **changes,
        }
        return estimate_vram(metadata, 2400, **settings).total_bytes  # type: ignore[arg-type]

    per_layer = 2 * 64 * (CACHE_TYPE_BYTES["f16"] + CACHE_TYPE_BYTES["q4_0"]) * 1000
    assert estimate() == 1200 + round(12 * per_layer) + OVERHEAD_BYTES_PROVISIONAL
    assert estimate(gpu_layers=0) == 0
    assert estimate(gpu_layers=100) == estimate(gpu_layers="all")
    for bad in (
        {"cache_type_k": "q9"},
        {"gpu_layers": -1},
        {"gpu_layers": "some"},
        {"gpu_layers": True},
        {"slots": 0},
    ):
        with pytest.raises(ValueError):
            estimate(**bad)


# Readiness smoke


def smoke(mock: MockLlamaServer, slots: int = 2, ctx_per_slot: int = 4096) -> SmokeResult:
    async def run() -> SmokeResult:
        client = LlamaClient(mock.url)
        try:
            return await run_smoke(client, "model_a", slots, ctx_per_slot, timeout_s=5)
        finally:
            await client.aclose()

    return asyncio.run(run())


def test_smoke_passes(mock: MockLlamaServer) -> None:
    result = smoke(mock)
    assert result.passed
    assert [c.name for c in result.checks] == ["ready", "settings", "reply"]
    (sent,) = mock.chat_requests()
    assert sent["max_tokens"] == 8


def test_smoke_failures(mock: MockLlamaServer) -> None:
    mismatch = smoke(mock, slots=4)
    assert not mismatch.passed
    assert [(c.name, c.passed) for c in mismatch.checks] == [("ready", True), ("settings", False)]

    mock.script(Reply(fault="server_error"))
    failed = smoke(mock)
    assert [(c.name, c.passed) for c in failed.checks][-1] == ("reply", False)
    assert "SERVER_UNREACHABLE" in failed.checks[-1].detail

    mock.not_ready_polls = 1
    assert [(c.name, c.passed) for c in smoke(mock).checks] == [("ready", False)]

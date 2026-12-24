"""Writes small GGUF files for tests: a header only, with no tensors."""

import struct
from pathlib import Path

type Field = tuple[int, object]

UINT32, INT32, FLOAT32, BOOL, STRING, ARRAY, UINT64 = 4, 5, 6, 7, 8, 9, 10
_FORMATS = {UINT32: "<I", INT32: "<i", FLOAT32: "<f", BOOL: "<?", UINT64: "<Q"}


def _string(text: str) -> bytes:
    data = text.encode("utf-8")
    return struct.pack("<Q", len(data)) + data


def _value(kind: int, value: object) -> bytes:
    if kind == STRING:
        assert isinstance(value, str)
        return _string(value)
    if kind == ARRAY:
        assert isinstance(value, tuple)
        item_kind, items = value
        assert isinstance(items, list)
        body = b"".join(_value(item_kind, item) for item in items)
        return struct.pack("<IQ", item_kind, len(items)) + body
    return struct.pack(_FORMATS[kind], value)


def write_gguf(path: Path, fields: dict[str, Field], version: int = 3) -> Path:
    data = b"GGUF" + struct.pack("<IQQ", version, 0, len(fields))
    for key, (kind, value) in fields.items():
        data += _string(key) + struct.pack("<I", kind) + _value(kind, value)
    path.write_bytes(data)
    return path


CHATML = (
    "{% for message in messages %}<|im_start|>{{ message['role'] }}\n"
    "{{ message['content'] }}<|im_end|>\n{% endfor %}"
    "{% if add_generation_prompt %}<|im_start|>assistant\n{% endif %}"
)


def qwen_like(**changes: Field) -> dict[str, Field]:
    """The header values of Qwen2.5-0.5B, with a vocabulary of three tokens."""
    fields: dict[str, Field] = {
        "general.architecture": (STRING, "qwen2"),
        "qwen2.block_count": (UINT32, 24),
        "qwen2.context_length": (UINT32, 32768),
        "qwen2.embedding_length": (UINT32, 896),
        "qwen2.attention.head_count": (UINT32, 14),
        "qwen2.attention.head_count_kv": (UINT32, 2),
        "qwen2.rope.freq_base": (FLOAT32, 1000000.0),
        "tokenizer.ggml.tokens": (ARRAY, (STRING, ["a", "b", "<|im_end|>"])),
        "tokenizer.ggml.token_type": (ARRAY, (INT32, [1, 1, 3])),
        "tokenizer.ggml.add_bos_token": (BOOL, False),
        "tokenizer.chat_template": (STRING, CHATML),
    }
    fields.update(changes)
    return fields

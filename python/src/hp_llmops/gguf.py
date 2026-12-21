"""GGUF header reader: the metadata that model verification needs (CT-3 section 3.4).

Reads only the key-value header, never the tensor data. Supports GGUF versions 2 and 3,
little-endian, which is what current llama.cpp writes.
"""

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

_MAGIC = b"GGUF"
_SCALARS = {
    0: "<B",  # uint8
    1: "<b",  # int8
    2: "<H",  # uint16
    3: "<h",  # int16
    4: "<I",  # uint32
    5: "<i",  # int32
    6: "<f",  # float32
    7: "<?",  # bool
    10: "<Q",  # uint64
    11: "<q",  # int64
    12: "<d",  # float64
}
_STRING = 8
_ARRAY = 9

type Value = int | float | bool | str | list["Value"]


class GgufError(ValueError):
    """The file is not a GGUF this reader understands, or lacks a required key."""


@dataclass(frozen=True)
class GgufMetadata:
    """``n_kv_heads`` is the largest key-value head count of any layer, because some models vary
    it per layer; ``kv_heads_per_layer`` has every value. ``head_dim`` is the key head size."""

    architecture: str
    n_layers: int
    n_kv_heads: int
    head_dim: int
    value_head_dim: int
    n_ctx_train: int
    chat_template: str | None
    kv_heads_per_layer: tuple[int, ...]


def read_header(path: str | Path) -> dict[str, Value]:
    """All key-value pairs of the header. Large arrays (the vocabulary) are skipped."""
    with open(path, "rb") as file:
        if file.read(4) != _MAGIC:
            raise GgufError("not a GGUF file")
        version = _uint(file, "<I")
        if version not in (2, 3):
            raise GgufError(f"unsupported GGUF version {version}")
        _uint(file, "<Q")  # tensor count
        count = _uint(file, "<Q")
        header: dict[str, Value] = {}
        for _ in range(count):
            key = _string(file)
            kind = _uint(file, "<I")
            header[key] = _value(file, kind, keep_arrays=not key.startswith("tokenizer.ggml."))
        return header


def read_metadata(path: str | Path) -> GgufMetadata:
    header = read_header(path)
    architecture = header.get("general.architecture")
    if not isinstance(architecture, str):
        raise GgufError("missing key general.architecture")
    prefix = architecture + "."
    n_layers = _int(header, prefix + "block_count")
    heads = header.get(prefix + "attention.head_count")
    if heads is None:
        raise GgufError(f"missing key {prefix}attention.head_count")
    kv_heads = header.get(prefix + "attention.head_count_kv", heads)
    per_layer = _per_layer(kv_heads, n_layers)
    head_count = max(_per_layer(heads, n_layers))
    embedding = _int(header, prefix + "embedding_length")
    key_dim = header.get(prefix + "attention.key_length")
    if not isinstance(key_dim, int):
        if embedding % head_count:
            raise GgufError("head size is not stated and cannot be derived")
        key_dim = embedding // head_count
    value_dim = header.get(prefix + "attention.value_length", key_dim)
    template = header.get("tokenizer.chat_template")
    return GgufMetadata(
        architecture=architecture,
        n_layers=n_layers,
        n_kv_heads=max(per_layer),
        head_dim=key_dim,
        value_head_dim=value_dim if isinstance(value_dim, int) else key_dim,
        n_ctx_train=_int(header, prefix + "context_length"),
        chat_template=template if isinstance(template, str) else None,
        kv_heads_per_layer=tuple(per_layer),
    )


def _per_layer(value: Value, n_layers: int) -> list[int]:
    if isinstance(value, bool) or not isinstance(value, int | list):
        raise GgufError("head count has an unexpected type")
    if isinstance(value, int):
        return [value] * n_layers
    if len(value) != n_layers or not all(isinstance(v, int) for v in value):
        raise GgufError("per-layer head counts do not match the layer count")
    return [v for v in value if isinstance(v, int)]


def _int(header: dict[str, Value], key: str) -> int:
    value = header.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise GgufError(f"missing or non-integer key {key}")
    return value


def _unpack(file: BinaryIO, fmt: str) -> int | float | bool:
    size = struct.calcsize(fmt)
    data = file.read(size)
    if len(data) != size:
        raise GgufError("file ends inside the header")
    value: int | float | bool = struct.unpack(fmt, data)[0]
    return value


def _uint(file: BinaryIO, fmt: str) -> int:
    return int(_unpack(file, fmt))


def _string(file: BinaryIO) -> str:
    length = _uint(file, "<Q")
    data = file.read(length)
    if len(data) != length:
        raise GgufError("file ends inside the header")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise GgufError("header string is not UTF-8") from exc


def _value(file: BinaryIO, kind: int, keep_arrays: bool = True) -> Value:
    if kind in _SCALARS:
        return _unpack(file, _SCALARS[kind])
    if kind == _STRING:
        return _string(file)
    if kind == _ARRAY:
        item_kind = _uint(file, "<I")
        length = _uint(file, "<Q")
        if not keep_arrays and item_kind in _SCALARS:
            file.seek(length * struct.calcsize(_SCALARS[item_kind]), 1)
            return []
        items = [_value(file, item_kind) for _ in range(length)]
        return items if keep_arrays else []
    raise GgufError(f"unknown value type {kind}")

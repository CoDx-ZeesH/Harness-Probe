"""SHA-256 of a GGUF file against the registry value (CT-1 section 11)."""

import hashlib
from pathlib import Path


class ModelHashMismatch(Exception):
    """CT-1 section 13: a GGUF SHA-256 differs from the registry."""

    code = "MODEL_HASH_MISMATCH"

    def __init__(self, path: Path, expected: str, actual: str) -> None:
        super().__init__(f"{path.name}: SHA-256 is {actual}, registry says {expected}")
        self.path = path
        self.expected = expected
        self.actual = actual


def file_sha256(path: str | Path) -> str:
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def verify_sha256(path: str | Path, expected: str) -> str:
    """Return the file's SHA-256, or raise ``ModelHashMismatch``."""
    actual = file_sha256(path)
    if actual != expected:
        raise ModelHashMismatch(Path(path), expected, actual)
    return actual

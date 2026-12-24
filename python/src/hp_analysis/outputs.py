"""Atomic analysis output (CT-5 §4, §5.1).

Everything is written to ``<root>/.tmp-<analysis_id>/`` and renamed to ``<root>/<analysis_id>/``
only after the last file, ``analysis_manifest.json``, is written. A directory named by an
``analysis_id`` is therefore complete. A failed or cancelled analysis leaves no such directory;
a temporary directory left by a killed process is removed by the next analysis.
"""

import hashlib
import json
import os
import secrets
import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

MANIFEST = "analysis_manifest.json"
TMP_PREFIX = ".tmp-"


def new_analysis_id(now: datetime | None = None) -> str:
    """``an-<yyyymmdd>-<hhmmss>-<6 hex>`` (CT-1 §4.1)."""
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%d-%H%M%S")
    return f"an-{stamp}-{secrets.token_hex(3)}"


def timestamp(now: datetime | None = None) -> str:
    """UTC with millisecond precision and ``Z`` (CT-1 §3)."""
    return (now or datetime.now(UTC)).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class OutputDir:
    """Files of one analysis, collected in the temporary directory."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.outputs: list[dict[str, Any]] = []

    def write_table(self, name: str, table: pa.Table) -> None:
        target = self.path / name
        pq.write_table(table, target, compression="zstd")
        self.outputs.append({"file": name, "sha256": sha256_file(target), "rows": table.num_rows})


def _clear_stale(root: Path) -> None:
    for stale in root.glob(TMP_PREFIX + "an-*"):
        shutil.rmtree(stale, ignore_errors=True)


@contextmanager
def atomic_analysis_dir(
    root: Path, analysis_id: str, manifest: Callable[[OutputDir], dict[str, Any]]
) -> Iterator[OutputDir]:
    """Yield the temporary directory; on success write the manifest and rename atomically."""
    root.mkdir(parents=True, exist_ok=True)
    final = root / analysis_id
    if final.exists():
        raise FileExistsError(f"{final} already exists")
    _clear_stale(root)
    temp = root / (TMP_PREFIX + analysis_id)
    temp.mkdir()
    out = OutputDir(temp)
    try:
        yield out
        content = manifest(out)
        (temp / MANIFEST).write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")
        os.replace(temp, final)
    except BaseException:
        shutil.rmtree(temp, ignore_errors=True)
        raise

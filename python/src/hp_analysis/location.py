"""Names and places of an analysis directory (CT-5 §5.1, CT-1 §4.1).

Kept free of heavy imports: ``hp_inference`` uses it to name an analysis and to clean up after a
cancelled one, and runs the analysis itself in a subprocess.
"""

import secrets
import shutil
from datetime import UTC, datetime
from pathlib import Path

MANIFEST = "analysis_manifest.json"
TMP_PREFIX = ".tmp-"


def new_analysis_id(now: datetime | None = None) -> str:
    """``an-<yyyymmdd>-<hhmmss>-<6 hex>`` (CT-1 §4.1)."""
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%d-%H%M%S")
    return f"an-{stamp}-{secrets.token_hex(3)}"


def remove_analysis(root: Path, analysis_id: str) -> None:
    """Remove what a stopped analysis left, including a directory it had just renamed."""
    for name in (TMP_PREFIX + analysis_id, analysis_id):
        shutil.rmtree(root / name, ignore_errors=True)

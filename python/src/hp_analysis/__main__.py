"""Subprocess entry for the ``analysis`` job (CT-3 §3.4):
``python -m hp_analysis <config.json> [<analysis_id>]``. Without an ID it makes one.

Prints the analysis manifest as JSON and exits 0, or prints the error and exits 4, the
validation class of the CLI exit codes (CT-5 §5.3, §6).
"""

import json
import subprocess
import sys
from dataclasses import fields
from pathlib import Path

from hp_analysis.inputs import AnalysisError
from hp_analysis.run import AnalysisConfig, run_analysis

EXIT_VALIDATION = 4


def _code_version() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
        # The commit of this code, wherever the service was started.
        cwd=Path(__file__).parent,
    )
    return result.stdout.strip()


def main(argv: list[str]) -> int:
    if len(argv) not in (1, 2):
        print("usage: python -m hp_analysis <config.json> [<analysis_id>]", file=sys.stderr)
        return 2
    raw = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    known = {f.name for f in fields(AnalysisConfig)}
    unknown = set(raw) - known
    if unknown:
        print(f"unknown configuration fields: {sorted(unknown)}", file=sys.stderr)
        return 2
    for name in ("roster", "splits"):
        if name in raw:
            raw[name] = tuple(raw[name])
    try:
        result = run_analysis(
            AnalysisConfig(**raw),
            code_version=_code_version(),
            analysis_id=argv[1] if len(argv) == 2 else None,
        )
    except AnalysisError as error:
        detail = {
            "code": error.code,
            "message": error.message,
            "findings": [vars(f) for f in error.findings],
        }
        print(json.dumps(detail, indent=2))
        return EXIT_VALIDATION
    print(json.dumps(result.manifest, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

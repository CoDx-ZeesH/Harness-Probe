"""Rewrite ``inference.yaml`` from the service: ``uv run tests/update_openapi.py``.

The file is a contract. Committing a change to it needs the review CT-3 section 2 requires.
"""

from pathlib import Path
from typing import Any

import yaml

from hp_inference.app import create_app
from hp_inference.settings import Settings

OPENAPI_FILE = Path(__file__).parents[2] / "contracts" / "openapi" / "inference.yaml"
HEADER = """\
# Source of truth for the Java-Python API (CT-3 section 4.1). Must equal the schema the service
# generates: CT3-T01 fails on any difference.
"""


class _Dumper(yaml.SafeDumper):
    """Writes repeated objects in full instead of as YAML anchors."""

    def ignore_aliases(self, data: Any) -> bool:
        return True


def _represent_str(dumper: yaml.SafeDumper, value: str) -> yaml.ScalarNode:
    style = "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_Dumper.add_representer(str, _represent_str)


def generated_schema() -> dict[str, Any]:
    return create_app(Settings(api_token="unused", data_dir=Path())).openapi()


def main() -> None:
    body = yaml.dump(
        generated_schema(), Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=100
    )
    OPENAPI_FILE.write_text(HEADER + body, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

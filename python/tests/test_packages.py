"""R0-Z1: the four packages are installed and importable."""

import importlib
import sys

import pytest


@pytest.mark.parametrize("package", ["hp_inference", "hp_llmops", "hp_analysis", "hp_bfcl"])
def test_package_imports(package: str) -> None:
    assert importlib.import_module(package).__name__ == package


def test_python_version_is_3_12() -> None:
    assert sys.version_info[:2] == (3, 12)

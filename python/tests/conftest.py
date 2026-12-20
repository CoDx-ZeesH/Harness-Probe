from collections.abc import Iterator

import pytest
from mock_llama_server import MockLlamaServer


@pytest.fixture
def mock() -> Iterator[MockLlamaServer]:
    with MockLlamaServer() as server:
        yield server

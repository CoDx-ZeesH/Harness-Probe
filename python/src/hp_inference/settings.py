"""Service settings."""

from dataclasses import dataclass, field
from pathlib import Path

HOST = "127.0.0.1"
DEFAULT_PORT = 9100


@dataclass(frozen=True)
class Settings:
    api_token: str = field(repr=False)
    data_dir: Path
    llama_url: str = "http://127.0.0.1:8081"
    # In use until the Week-6 benchmark applies the CT3-OP-1 rule (CT-3 section 7).
    generate_timeout_s: float = 120.0
    attach_timeout_s: float = 60.0
    ready_poll_s: float = 0.25

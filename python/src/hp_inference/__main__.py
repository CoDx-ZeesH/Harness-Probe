"""Entry point: ``python -m hp_inference --port 9100 --data-dir <path>``."""

import argparse
import logging
import os
from pathlib import Path

import uvicorn

from hp_inference.app import create_app
from hp_inference.settings import DEFAULT_PORT, HOST, Settings


def main() -> None:
    parser = argparse.ArgumentParser(prog="hp_inference")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--data-dir", type=Path, required=True)
    args = parser.parse_args()
    # Removed from the environment so that no child process inherits it.
    token = os.environ.pop("HP_API_TOKEN", "")
    if not token:
        parser.error("HP_API_TOKEN is not set")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    app = create_app(Settings(api_token=token, data_dir=args.data_dir))
    uvicorn.run(app, host=HOST, port=args.port, access_log=False)


if __name__ == "__main__":
    main()

"""Enable `python -m sonu_core` to launch the Sonu server from anywhere."""

from __future__ import annotations

import argparse
import os
import sys
import threading
import webbrowser

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(prog="sonu")
    parser.add_argument("--port", type=int, default=8140)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument(
        "--headless", action="store_true", help="do not open browser"
    )
    args = parser.parse_args()

    from sonu_core import app  # noqa: F401

    url = f"http://{args.host}:{args.port}/"
    if not args.headless:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()

    print(f"🤖 Sonu started → {url}")
    print("   Fully local. Ctrl+C to stop.")
    uvicorn.run(
        "sonu_core.app:app", host=args.host, port=args.port, reload=False
    )


if __name__ == "__main__":
    main()

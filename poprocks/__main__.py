"""Starts Pop Rocks on this computer:  python -m poprocks [--port 47615] [--open]"""

import argparse
import os
import sys
import threading
import webbrowser

import uvicorn

from poprocks.api import create


def follow():
    """Stops the engine when the window that started it is gone, even if it crashed. The shell holds the other end of
    this pipe, so the read only comes back once nobody does."""
    sys.stdin.buffer.read()
    os._exit(0)


def main():
    p = argparse.ArgumentParser(prog="poprocks", description="See how much automation a building can power.")
    p.add_argument("--port", type=int, default=47615)
    p.add_argument("--open", action="store_true", help="open it in the browser once it is up")
    p.add_argument("--follow", action="store_true", help="stop when the program that started it does")
    args = p.parse_args()
    if args.follow:
        threading.Thread(target=follow, daemon=True).start()
    app = create()
    if args.open:
        threading.Timer(1, webbrowser.open, [f"http://127.0.0.1:{args.port}"]).start()
    # Only this computer can reach it
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()

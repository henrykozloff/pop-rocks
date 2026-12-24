"""Starts Pop Rocks on this computer:  python -m poprocks [--port 47615] [--open]"""

import argparse
import logging
import os
import sys
import threading
import webbrowser
from logging.handlers import RotatingFileHandler

import uvicorn

from poprocks.db import LOG


def follow():
    """Stops the engine when the window that started it is gone, even if it crashed. The shell holds the other end of
    this pipe, so the read only comes back once nobody does."""
    sys.stdin.buffer.read()
    os._exit(0)


def take_notes():
    """What goes wrong is written down next to the saved list, since a window has nowhere else to show it."""
    notes = [logging.StreamHandler()]
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        notes.append(RotatingFileHandler(LOG, maxBytes=500_000, backupCount=1, encoding="utf-8"))
    except OSError:
        pass  # a full or locked disk is no reason to stay closed
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s", handlers=notes)


def main():
    p = argparse.ArgumentParser(prog="poprocks", description="See how much automation a building can power.")
    p.add_argument("--port", type=int, default=47615)
    p.add_argument("--open", action="store_true", help="open it in the browser once it is up")
    p.add_argument("--follow", action="store_true", help="stop when the program that started it does")
    args = p.parse_args()
    if args.follow:
        threading.Thread(target=follow, daemon=True).start()
    take_notes()
    try:
        from poprocks.api import create  # here, so a library that won't load is written down too

        app = create()
    except BaseException:
        logging.exception("Pop Rocks couldn't start")
        raise
    if args.open:
        threading.Timer(1, webbrowser.open, [f"http://127.0.0.1:{args.port}"]).start()
    # Only this computer can reach it
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning", log_config=None)


if __name__ == "__main__":
    main()

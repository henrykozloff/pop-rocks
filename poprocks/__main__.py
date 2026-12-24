"""Starts Pop Rocks on this computer:  python -m poprocks [--port 47615] [--open]"""

import argparse
import threading
import webbrowser

import uvicorn

from poprocks.api import create


def main():
    p = argparse.ArgumentParser(prog="poprocks", description="Find land that can power an automated factory.")
    p.add_argument("--port", type=int, default=47615)
    p.add_argument("--open", action="store_true", help="open it in the browser once it is up")
    args = p.parse_args()
    app = create()
    if args.open:
        threading.Timer(1, webbrowser.open, [f"http://127.0.0.1:{args.port}"]).start()
    # Only this computer can reach it
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()

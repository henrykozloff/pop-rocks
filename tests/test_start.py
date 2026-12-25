"""The engine as the window starts it: a program of its own, with a pipe between them."""

import socket
import subprocess
import sys
import time
import urllib.request


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def answers(url: str, within: float) -> bool:
    until = time.monotonic() + within
    while time.monotonic() < until:
        try:
            with urllib.request.urlopen(url, timeout=5) as said:
                return said.status == 200
        except OSError:
            time.sleep(0.5)
    return False


def test_the_engine_starts_with_its_window_and_stops_with_it():
    port = free_port()
    engine = subprocess.Popen(
        [sys.executable, "-m", "poprocks", "--port", str(port), "--follow"], stdin=subprocess.PIPE
    )
    try:
        assert answers(f"http://127.0.0.1:{port}/api/start", within=90)
        engine.stdin.close()  # the window is gone
        engine.wait(timeout=15)
    finally:
        engine.kill()

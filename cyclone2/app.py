"""Start the app: python3 -m cyclone2.app

By default this opens a desktop window. Where the window libraries (GTK 3
and WebKit2GTK) are not installed, or with `--browser`, it opens in your
web browser instead. `--serve` only runs the local service and prints its
address.
"""

from __future__ import annotations

import argparse
import os
import signal
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser

from .server import make_server
from .service import Service

# In a browser there is no window to close, so the service stops by itself
# once the page has been gone this long. The page checks in every 20 seconds.
IDLE_EXIT_SECONDS = 150


def _start(port: int, verbose: bool):
    """Start the controller service and local web server; returns (url, stop, idle)."""
    service = Service()
    server, url = make_server(service, port, quiet=not verbose)
    service.start()
    # a short interval, because stopping waits for it, and until then a new start finds the old copy still there
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, name="cyclone2-http", daemon=True).start()

    def stop() -> None:
        server.shutdown()
        service.stop()

    def idle() -> float:
        """Seconds since a page last talked to the service (0 while one is showing)."""
        activity = server.activity
        return 0.0 if activity["streams"] > 0 else time.monotonic() - activity["at"]

    return url, stop, idle


def start_backend(port: int = 0, verbose: bool = False):
    """Start the controller service and local web server; returns (url, stop)."""
    url, stop, _idle = _start(port, verbose)
    return url, stop


def _address_file() -> str:
    """Where a browser-mode copy leaves its address so a second start can reuse it."""
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir(), "cyclone2-studio.url")


def _running_copy() -> str:
    """The address of a browser-mode copy that is already running, or ''."""
    try:
        with open(_address_file(), encoding="utf-8") as handle:
            url = handle.read().strip()
        if not url.startswith("http://127.0.0.1:"):
            return ""
        with urllib.request.urlopen(url, timeout=1.5) as reply:
            return url if b"cyclone2-token" in reply.read(4096) else ""
    except (OSError, ValueError):
        return ""


def _load_window():
    """The function that runs the desktop window, or None where its libraries are missing."""
    try:
        from .window import run_window  # imported late: needs GTK 3 and WebKit2GTK
    except (ImportError, ValueError):
        return None
    return run_window


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="cyclone2-studio", description="Configure a GameSir Cyclone 2 controller")
    parser.add_argument("--serve", action="store_true", help="run without a window and print the address")
    parser.add_argument("--browser", action="store_true", help="open in the default web browser instead of a window")
    parser.add_argument("--port", type=int, default=0, help="port for the local service (default: any free port)")
    parser.add_argument("--verbose", action="store_true", help="log each request")
    args = parser.parse_args(argv)

    if not (args.serve or args.browser):
        run_window = _load_window()
        if run_window is not None:
            failure = run_window(lambda: start_backend(args.port, args.verbose))
            if failure:
                print(f"error: {failure}", file=sys.stderr)
                return 2
            return 0
        print("The window libraries (GTK 3 and WebKit2GTK) are not installed; opening in your web browser instead.", file=sys.stderr)
        args.browser = True

    if args.browser:
        running = _running_copy()
        if running:  # already open: show that one instead of fighting over the controller
            webbrowser.open(running)
            return 0

    try:
        url, stop, idle = _start(args.port, args.verbose)
    except OSError as error:
        print(f"error: cannot start the local service on port {args.port}: {error}", file=sys.stderr)
        return 2
    address_file = _address_file() if args.browser else ""
    try:
        print(url, flush=True)
        done = threading.Event()
        signal.signal(signal.SIGINT, lambda *_: done.set())
        signal.signal(signal.SIGTERM, lambda *_: done.set())
        if signal.getsignal(signal.SIGHUP) != signal.SIG_IGN:  # ignored when started with nohup
            signal.signal(signal.SIGHUP, lambda *_: done.set())  # the terminal it was started from was closed
        if args.browser:
            descriptor = os.open(address_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(url)
            webbrowser.open(url)
            while not done.wait(5):
                if idle() > IDLE_EXIT_SECONDS:
                    break
        else:
            done.wait()
    finally:
        stop()
        if address_file:
            try:
                os.remove(address_file)
            except OSError:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

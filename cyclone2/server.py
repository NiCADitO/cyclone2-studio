"""The local web API and user-interface files, served on 127.0.0.1 only.

The window (or a browser) loads the interface from here and talks to the
controller through the JSON API. Every API call must carry the session
token that is embedded in the page, and must be addressed to this machine
by name, so other programs and web pages cannot drive the controller.
"""

from __future__ import annotations

import concurrent.futures
import json
import mimetypes
import os
import queue
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import __version__, defaults, keycodes, prefs, themes
from . import profile as codec
from .device import NoReply, WriteNotStored
from .service import BLOCK_IDS, BackupFailed, NotConnected, Rejected, Service

PACKAGE_ROOT = os.path.dirname(os.path.abspath(__file__))
UI_ROOT = os.path.join(PACKAGE_ROOT, "ui")
RULES_FILE = os.path.join(os.path.dirname(PACKAGE_ROOT), "udev", "70-gamesir-cyclone2.rules")
MAX_BODY = 512 * 1024
TOKEN_HEADER = "X-Cyclone2-Token"


def _key_list(table: dict) -> list[dict]:
    return [{"code": code, "name": name} for code, name in sorted(table.items())]


def describe() -> dict:
    """Fixed facts the interface needs: key names, button order, lighting shape."""
    return {
        "version": __version__,
        "rules_file": RULES_FILE,
        "defaults": {
            "profile": codec.decode_profile(defaults.default_profile_bytes()),
            "light": codec.decode_light(defaults.default_light_bytes()),
        },
        "keys": {
            "gamepad": _key_list(keycodes.GAMEPAD),
            "keyboard": _key_list(keycodes.KEYBOARD),
            "mouse": _key_list(keycodes.MOUSE),
            "special": _key_list(keycodes.SPECIAL),
        },
        "buttons": list(codec.SIMPLE_BUTTONS),
        "paddles": list(codec.PADDLES),
        "triggers": list(codec.TRIGGERS),
        "sticks": list(codec.STICKS),
        "motions": list(codec.MOTIONS),
        "macro_steps": codec.MACRO_STEPS,
        "light": {
            "zones": list(codec.LIGHT_ZONES),
            "slots": codec.LIGHT_SLOTS,
            "frames": codec.LIGHT_FRAMES,
            "speed_max": codec.LIGHT_SPEED_MAX,
        },
    }


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "cyclone2-studio"

    # set by make_server()
    service: Service
    token: str
    activity: dict  # {"at": time of the last request, "streams": open event streams}
    quiet = True

    def log_message(self, format, *args):  # noqa: A002 - signature fixed by the base class
        if not self.quiet:
            super().log_message(format, *args)

    # ---- plumbing -----------------------------------------------------------

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, payload, status: int = 200) -> None:
        self._send(status, json.dumps(payload, separators=(",", ":")).encode(), "application/json")

    def _fail(self, status: int, message: str) -> None:
        self._json({"error": message}, status)

    def _host_ok(self) -> bool:
        port = self.server.server_address[1]
        return self.headers.get("Host", "") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _token_ok(self, query: dict) -> bool:
        offered = self.headers.get(TOKEN_HEADER) or (query.get("token") or [""])[0]
        return secrets.compare_digest(offered, self.token)

    def _take_body(self) -> None:
        """Read what came with the request, used or not: anything left behind would be taken for the next request."""
        self._sent, self._bad_body = b"", ""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if 0 <= length <= MAX_BODY:
            self._sent = self.rfile.read(length)
            return
        self._bad_body = "Request too large." if length > 0 else "Request has no valid length."
        self.close_connection = True

    def _body(self) -> dict:
        if self._bad_body:
            raise Rejected(self._bad_body)
        try:
            data = json.loads(self._sent or b"{}")
        except ValueError:
            raise Rejected("Request is not valid JSON.") from None
        if not isinstance(data, dict):
            raise Rejected("Request must be a JSON object.")
        return data

    @staticmethod
    def _whole(body: dict, key: str, default: int) -> int:
        """A whole number from a request body; anything else is refused as a bad request."""
        value = body.get(key, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value):
            raise Rejected(f"'{key}' must be a whole number.")
        return int(value)

    def _dispatch(self, method: str) -> None:
        self._take_body()
        parts = urlsplit(self.path)
        query = parse_qs(parts.query)
        path = parts.path
        if not self._host_ok():
            self._fail(403, "This address is not allowed.")
            return
        if not path.startswith("/api/"):
            if method == "GET":
                self._static(path)
            else:
                self._fail(405, "Not allowed.")
            return
        if not self._token_ok(query):
            self._fail(403, "Missing or wrong session token. Reload the page.")
            return
        self.activity["at"] = time.monotonic()
        try:
            self._api(method, path[len("/api/") :].strip("/").split("/"))
        except NotConnected as error:
            self._fail(409, str(error))
        except Rejected as error:
            self._fail(400, str(error))
        except BackupFailed as error:
            self._fail(507, str(error))
        except WriteNotStored as error:
            self._fail(502, f"The controller did not keep the change. The page shows what it holds now. ({error})")
        except (NoReply, TimeoutError, concurrent.futures.TimeoutError) as error:  # the last differs before Python 3.11
            self._fail(504, f"The controller did not answer in time. ({error})")
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as error:  # never let one bad request take the server down
            self._fail(500, f"Unexpected problem: {error}")

    def do_GET(self):  # noqa: N802
        self._dispatch("GET")

    def do_POST(self):  # noqa: N802
        self._dispatch("POST")

    def do_PUT(self):  # noqa: N802
        self._dispatch("PUT")

    # ---- interface files ----------------------------------------------------

    def _static(self, path: str) -> None:
        if path in ("", "/"):
            with open(os.path.join(UI_ROOT, "index.html"), encoding="utf-8") as handle:
                page = handle.read().replace("{{TOKEN}}", self.token)
            stored = prefs.load()  # put in the page itself, so it is drawn right from the first frame
            page = page.replace("{{SIDEBAR}}", stored["sidebar"]).replace("{{THEME}}", stored["theme"])
            try:
                custom = themes.css(themes.from_prefs(stored))
            except (OSError, KeyError, ValueError):  # a stylesheet that cannot be read as expected costs the custom theme, not the app
                custom = ""
            page = page.replace("{{CUSTOM_THEME}}", custom)
            self._send(200, page.encode(), "text/html; charset=utf-8")
            return
        if not path.startswith("/ui/"):
            self._fail(404, "Not found.")
            return
        root = os.path.realpath(UI_ROOT)  # resolved like the target, or a symlinked install would match nothing
        target = os.path.realpath(os.path.join(root, path[len("/ui/") :]))
        if not target.startswith(root + os.sep) or not os.path.isfile(target):
            self._fail(404, "Not found.")
            return
        content_type = mimetypes.guess_type(target)[0] or "application/octet-stream"
        if target.endswith(".js"):
            content_type = "text/javascript"
        if content_type.startswith("text/") or content_type == "image/svg+xml":
            content_type += "; charset=utf-8"
        with open(target, "rb") as handle:
            self._send(200, handle.read(), content_type)

    # ---- API ----------------------------------------------------------------

    def _block(self, name: str) -> int:
        if name not in BLOCK_IDS:
            raise Rejected("Unknown settings block.")
        return BLOCK_IDS[name]

    def _api(self, method: str, route: list[str]) -> None:
        service = self.service
        head = route[0] if route else ""

        if method == "GET" and route == ["status"]:
            self._json(service.status())
        elif method == "GET" and route == ["meta"]:
            self._json(describe())
        elif method == "GET" and route == ["ping"]:  # the page saying it is still open
            self._json({"ok": True})
        elif method == "GET" and route == ["events"]:
            self._events()
        elif head == "block" and len(route) == 2 and method == "GET":
            self._json(service.get_block(self._block(route[1])))
        elif head == "block" and len(route) == 2 and method == "PUT":
            settings = self._body()
            base = settings.pop("base", None)  # the copy the settings were edited from
            self._json(service.put_block(self._block(route[1]), settings, base))
        elif head == "block" and len(route) == 3 and route[2] == "reset" and method == "POST":
            self._json(service.reset_block(self._block(route[1]), str(self._body().get("part") or "")))
        elif method == "POST" and route == ["active"]:
            self._json({"active_profile": service.set_active(self._whole(self._body(), "slot", 0))})
        elif method == "POST" and route == ["vibrate"]:
            body = self._body()
            service.vibrate(self._whole(body, "left", 0), self._whole(body, "right", 0), self._whole(body, "ms", 500))
            self._json({"ok": True})
        elif method == "POST" and route == ["light-preview"]:
            body = self._body()
            service.light_preview(bool(body.get("playing", True)), self._whole(body, "frame", 0))
            self._json({"ok": True})
        elif method == "POST" and route == ["macro-record"]:
            body = self._body()
            service.macro_record(str(body.get("paddle", "")), str(body.get("state", "")))
            self._json({"ok": True})
        elif method == "POST" and route == ["reload"]:
            self._json(service.reload())
        elif method == "GET" and route == ["prefs"]:
            self._json(prefs.load())
        elif method == "PUT" and route == ["prefs"]:
            try:
                self._json(prefs.save(self._body()))
            except ValueError as error:
                raise Rejected(str(error)) from None
            except OSError as error:
                self._fail(507, f"The preferences file could not be written ({error.strerror or error}).")
        elif method == "POST" and route == ["custom-theme"]:  # the colours for three picks; nothing is stored
            body = self._body()
            try:
                self._json({"css": themes.css(themes.custom(body.get("scheme"), body.get("tint"), body.get("highlight")))})
            except ValueError as error:
                raise Rejected(str(error)) from None
        elif method == "GET" and route == ["backups"]:
            self._json({"root": service.backup_root, "backups": service.list_backups()})
        elif method == "POST" and route == ["backups"]:
            self._json(service.make_backup(str(self._body().get("note", ""))))
        elif method == "POST" and route == ["backups", "restore"]:
            body = self._body()
            names = body.get("blocks")
            blocks = [self._block(str(name)) for name in names] if names else None
            self._json(service.restore(str(body.get("id", "")), blocks))
        else:
            self._fail(404, "Unknown request.")

    def _events(self) -> None:
        """Server-sent events: status changes, settings changes and live inputs."""
        watcher = self.service.watch()
        self.close_connection = True
        self.activity["streams"] += 1
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            while True:
                try:
                    kind, payload = watcher.get(timeout=10)
                except queue.Empty:
                    self.wfile.write(b": still here\n\n")
                    self.wfile.flush()
                    continue
                data = json.dumps(payload, separators=(",", ":"))
                self.wfile.write(f"event: {kind}\ndata: {data}\n\n".encode())
                self.wfile.flush()
        except OSError:
            pass  # the page went away
        finally:
            self.activity["streams"] -= 1
            self.activity["at"] = time.monotonic()
            self.service.unwatch(watcher)


def make_server(service: Service, port: int = 0, quiet: bool = True) -> tuple[ThreadingHTTPServer, str]:
    """A ready-to-run server bound to this machine only; returns (server, url)."""
    activity = {"at": time.monotonic(), "streams": 0}
    handler = type("Handler", (_Handler,), {"service": service, "token": secrets.token_urlsafe(24), "quiet": quiet, "activity": activity})
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    server.activity = activity  # lets the caller see how long the page has been gone
    return server, f"http://127.0.0.1:{server.server_address[1]}/"

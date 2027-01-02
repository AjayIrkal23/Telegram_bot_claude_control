"""The pages of the setup (contracts 28.5): on 127.0.0.1 only, for one browser of this user. A key after `#` opens one
session; a cookie holds it; every answer is signed with a half of the key that the cookie never has. No answer, address
line or log holds a secret. The program ends itself when nobody is there; a run goes on without it."""
import hashlib
import hmac
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import remote, second, telegram
from .answering import Refused
from .session import App, b64u

PAGE = Path(__file__).with_name("page")
NOT_SHIPPED = ("standin.py", "look.mjs")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml"}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; form-action 'none'; frame-ancestors 'none'")
LARGEST = 256 * 1024
TAKEN = "This page is open in another browser already. To use this one, start the program again."


def uid_of(client: tuple, server: tuple, table: Path = Path("/proc/net/tcp")) -> int | None:
    """Whose socket the other end is; None when the kernel does not list it."""
    def written(end: tuple) -> str:
        return f"{int.from_bytes(socket.inet_aton(end[0]), sys.byteorder):08X}:{end[1]:04X}"
    wanted = [written(client), written(server)]
    try:
        for line in table.read_text().splitlines()[1:]:
            parts = line.split()
            if len(parts) > 7 and parts[1:3] == wanted:
                return int(parts[7])
    except (OSError, ValueError):
        pass
    return None


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version, protocol_version = "setup", "", "HTTP/1.1"
    timeout = 60
    app: App
    files: dict

    def log_message(self, *args) -> None:      # nothing is written: an address may hold what was typed
        pass

    def setup(self) -> None:
        super().setup()
        self.ours = uid_of(self.client_address, self.server.server_address) == os.getuid()

    def handle(self) -> None:
        if self.ours:                           # another user of this PC gets nothing, not even a refusal
            super().handle()

    def _send(self, status: int, body: bytes, kind: str, headers: dict | None = None) -> None:
        self.send_response(status)
        for key, value in {"Content-Type": kind, "Content-Length": str(len(body)), "Content-Security-Policy": CSP,
                           "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                           "Referrer-Policy": "no-referrer", **(headers or {})}.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _envelope(self, value: dict, headers: dict | None = None, status: int = 200) -> None:
        body = json.dumps(value).encode()
        proof = hmac.new(self.app.proof, self.path.encode() + b"\n" + body, hashlib.sha256).digest()
        self._send(status, body, "application/json", {"X-Proof": b64u(proof), **(headers or {})})

    def _host_is_ours(self) -> bool:
        return self.headers.get("Host") == f"127.0.0.1:{self.app.port}"

    def _cookie_is_good(self) -> bool:
        try:
            jar = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return False
        found = jar.get(f"setup_{self.app.port}")
        return bool(found and self.app.cookie) and hmac.compare_digest(found.value.encode(), self.app.cookie.encode())

    def do_GET(self) -> None:  # noqa: N802
        self.app.asked = True
        self.app.drop_small()                   # the browser has its content by now
        parts = urlsplit(self.path)
        if not self._host_is_ours():
            self._send(403, b"", "text/plain")
        elif parts.path.startswith("/api/"):
            self._api("GET", parts.path[5:], {key: values[0] for key, values in parse_qs(parts.query).items()})
        else:
            found = self.files.get("/index.html" if parts.path == "/" else parts.path)
            if not found:
                self._send(404, b"", "text/plain")
            else:
                self._send(200, found.read_bytes(), TYPES[found.suffix])

    def do_POST(self) -> None:  # noqa: N802
        self.app.asked = True
        parts = urlsplit(self.path)
        length = self.headers.get("Content-Length", "")
        good = self._host_is_ours() and self.headers.get("X-Setup") == "1" and parts.path.startswith("/api/") \
            and self.headers.get("Origin") == f"http://127.0.0.1:{self.app.port}" \
            and length.isdigit() and int(length) <= LARGEST
        if not good:
            self.close_connection = True
            self._send(403, b"", "text/plain")
            return
        try:
            args = json.loads(self.rfile.read(int(length)) or b"{}")
            if not isinstance(args, dict):
                raise ValueError
        except (ValueError, RecursionError):
            self._send(400, b"", "text/plain")
            return
        if parts.path == "/api/open":
            self._open(args)
        else:
            self._api("POST", parts.path[5:], args)

    def _open(self, args: dict) -> None:
        app, headers = self.app, {}
        with app.lock:
            if not self._cookie_is_good():
                key = args.get("key")
                if not (app.open_key and isinstance(key, str)
                        and hmac.compare_digest(key.encode(), app.open_key.encode())):
                    self._envelope({"ok": False, "code": "taken", "msg": TAKEN})
                    return
                app.open_key, app.cookie = None, secrets.token_urlsafe(24)
                headers["Set-Cookie"] = f"setup_{app.port}={app.cookie}; HttpOnly; SameSite=Strict; Path=/"
            app.opened, app.last, app.tap = True, app.clock(), app.clock()
            self._run(lambda: app.setup.open(), headers)

    def _api(self, method: str, name: str, args: dict) -> None:
        if not self._cookie_is_good():
            self._envelope({"ok": False, "code": "closed", "msg": TAKEN}, status=403)
            return
        self.app.last = self.app.clock()
        if method == "POST":
            self.app.tap = self.app.last
        self._run(lambda: self.app.answer(method, name, args))

    def _run(self, work, headers: dict | None = None) -> None:
        try:
            answer = {"ok": True, "data": work()}
        except Refused as error:
            answer = {"ok": False, "code": error.code, "msg": str(error)}
        except (remote.Refused, telegram.Refused) as error:
            answer = {"ok": False, "code": "refused", "msg": str(error)}
        except Exception as error:              # noqa: BLE001 - its text could hold what was typed; only its kind
            print(f"setup: {type(error).__name__} at {self.path.split('?')[0]}", file=sys.stderr)
            answer = {"ok": False, "code": "failed", "msg": "Something went wrong here. Try again."}
        try:
            self._envelope(answer, headers)
        except (BrokenPipeError, ConnectionResetError):
            pass


def files(page: Path = PAGE) -> dict:
    """What is served: exactly the files of the page, never the stand-in beside them."""
    return {"/" + path.relative_to(page).as_posix(): path for path in sorted(page.rglob("*"))
            if path.is_file() and path.suffix in TYPES and path.name not in NOT_SHIPPED}


def server(app: App, page: Path = PAGE) -> ThreadingHTTPServer:
    handler = type("Bound", (Handler,), {"app": app, "files": files(page)})
    found = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    found.daemon_threads = True
    app.port = found.server_address[1]
    threading.Thread(target=found.serve_forever, daemon=True).start()
    return found


def browser(path: Path) -> None:
    subprocess.Popen(["xdg-open", str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def serve(setup, open_browser: bool = True) -> int:
    app = App(setup, Path.home(), setup.release.build)
    listening = server(app)
    url = app.new_key()
    door = second.Door(app.second)
    door.open()
    try:
        if open_browser:
            try:
                browser(app.write_small(url))
            except OSError:
                print("No browser could be opened.")
        printed = False
        while True:
            try:
                if app.done.wait(1) or app.over():
                    break
                if not printed and not app.asked and app.clock() - app.started > 10 and sys.stdout.isatty():
                    print(f"Open this address in the browser of this PC: {url}", flush=True)
                    printed = True
            except KeyboardInterrupt:
                if not interrupted(setup):
                    break
    finally:
        door.close()
        listening.shutdown()
        listening.server_close()
        app.drop_small()
    return app.outcome()


def interrupted(setup, ask=input) -> bool:
    """Ctrl+C in the terminal that started the page: whether the program goes on."""
    if not setup.remote_runs():
        print(f"\n{setup.parting()[0]}")
        return False
    try:
        if ask("\nStop and put everything back? y/N ").strip().lower() == "y":
            setup.stop()
    except (EOFError, KeyboardInterrupt):
        pass
    return True

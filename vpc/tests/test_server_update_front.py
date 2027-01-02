"""vpc/server/update_front.py (install.md 2, the second deploy) against a stand-in for Coolify and one for the front: the order, what is
sent, what is kept, the way back, and that no value and no token reaches the screen. Nothing here reaches a real server."""
import base64
import importlib.util
import io
import json
import shutil
import socket
import ssl
import subprocess
import tarfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOKEN = "stand-in-token-9f2c"


def script(name: str):
    spec = importlib.util.spec_from_file_location(f"server_{name}", ROOT / f"vpc/server/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


keys, update = script("keys"), script("update_front")
OLD = "FROM alpine:3.24\n# the app of before\n"


class Coolify(BaseHTTPRequestHandler):
    """What the script asks of Coolify, one app `abc123`, and the two sites that it looks at."""

    def answer(self, code: int, data) -> None:
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        port = self.server.server_address[1]
        if self.path in ("/", "/other"):
            return self.answer(200, "a site")
        self.server.seen.append(("GET", self.path, None, self.headers["Authorization"]))
        self.answer(200, {
            "/api/v1/applications/abc123": {"dockerfile": base64.b64encode(OLD.encode()).decode(), "name": "vpc-front"},
            "/api/v1/applications/abc123/envs": [{"key": k, "uuid": f"e-{k}"} for k in ("PC_KEYS", "LINK_CERT", "LINK_KEY", "BLOCKED_HOSTS")],
            "/api/v1/applications": [{"name": "vpc-front", "fqdn": None}, {"name": "other", "fqdn": f"http://127.0.0.1:{port}/other"}],
            "/api/v1/deployments/d1": {"status": "finished"},
        }[self.path])

    def change(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or "null")
        self.server.seen.append((self.command, self.path, body, self.headers["Authorization"]))
        if self.server.refuse == (self.command, self.path):
            return self.answer(422, {"message": f"bad value {body}"})
        self.answer(200, {"deployments": [{"deployment_uuid": "d1"}]} if self.path.startswith("/api/v1/deploy") else {})

    do_PATCH = do_POST = do_DELETE = change

    def log_message(self, *args):
        pass


@pytest.fixture
def place(tmp_path):
    """The keys of a server, the folder of the notes, the two stand-ins and the arguments of a call."""
    folder, state = tmp_path / "keys", tmp_path / "deploy"
    assert keys.main(["--dir", str(folder), "--init", "--pc", "pc-girni.docketrun.in"]) == 0
    state.mkdir()
    (state / "app-uuid.txt").write_text("abc123\n")
    (tmp_path / "token.json").write_text(json.dumps({"env": {"COOLIFY_API_TOKEN": TOKEN}}))
    server = ThreadingHTTPServer(("127.0.0.1", 0), Coolify)
    server.seen, server.refuse = [], None
    threading.Thread(target=server.serve_forever, daemon=True).start()

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(folder / "link.crt", folder / "link.key")
    context.set_alpn_protocols(["vpc-link/1"])
    listener = socket.create_server(("127.0.0.1", 0))
    linked = []

    def front():
        while True:
            try:
                plain, _ = listener.accept()
                with context.wrap_socket(plain, server_side=True) as secure, secure.makefile("rwb") as lines:
                    linked.append(json.loads(lines.readline()))
                    lines.write(b'{"ok":true}\n')
                    lines.flush()
            except OSError:
                return

    threading.Thread(target=front, daemon=True).start()
    args = ["--keys", str(folder), "--state", str(state), "--api", f"http://127.0.0.1:{server.server_address[1]}/api/v1",
            "--token-file", str(tmp_path / "token.json"), "--front", f"127.0.0.1:{listener.getsockname()[1]}", "--wait", "5"]
    yield folder, state, server, linked, args
    server.shutdown()
    server.server_close()
    listener.close()


def values(folder: Path) -> list[str]:
    return [value for name, value in keys.read_env(folder / "server.env").items() if len(value) > 20 and name != "PC_KEYS"] + [
        keys.read_env(folder / "server.env")["PC_KEYS"].split("=")[1], TOKEN,
        json.loads((folder / "keys.json").read_text())["pc-girni.docketrun.in"]["key"]]


def sent(server) -> list[tuple]:
    return [(method, path) for method, path, *_ in server.seen]


def test_without_go_nothing_is_sent(place, capsys):
    folder, state, server, linked, args = place
    for extra in ([], ["--dry-run"]):
        assert update.main(args + extra) == 0
    out = capsys.readouterr().out
    assert server.seen == [] and linked == [] and not list(state.glob("before-*"))
    assert "Nothing was sent" in out and "•••" in out and "POST /deploy?uuid=abc123" in out
    assert not [value for value in values(folder) if value in out]


def test_go_keeps_first_then_sends_in_order(place, capsys):
    folder, state, server, linked, args = place
    assert update.main(args + ["--go"]) == 0, capsys.readouterr()
    out = capsys.readouterr().out
    assert not [value for value in values(folder) if value in out]
    assert all(seen[3] == f"Bearer {TOKEN}" for seen in server.seen)
    order = sent(server)
    app = "/api/v1/applications/abc123"
    changes = [one for one in order if one[0] != "GET"]
    assert order.index(("GET", app)) < order.index(("PATCH", app)) and order.index(("GET", f"{app}/envs")) < order.index(("PATCH", app))
    assert changes[0] == ("PATCH", app) and changes[-1] == ("POST", "/api/v1/deploy?uuid=abc123")
    assert ("GET", "/api/v1/deployments/d1") in order
    kept = next(state.glob("before-*"))
    assert (kept / "Dockerfile").read_text() == OLD and "LINK_KEY" in (kept / "variables.txt").read_text()

    env = keys.read_env(folder / "server.env")
    bodies = {(method, body["key"]): body for method, path, body, _ in server.seen if path == f"{app}/envs" and body}
    assert set(bodies) == {("PATCH", "PC_KEYS"), ("POST", "JOIN_KEYS"), ("POST", "DOMAIN"), ("POST", "NEED_PROXY")}
    assert all(body["value"] == env[name] and body["is_runtime"] and not body["is_buildtime"] for (_, name), body in bodies.items())
    assert ("DELETE", f"{app}/envs/e-BLOCKED_HOSTS") in order          # nothing is blocked any more: Coolify takes no empty value
    dockerfile = base64.b64decode(next(body for method, path, body, _ in server.seen if (method, path) == ("PATCH", app))["dockerfile"]).decode()
    assert dockerfile == update.pack(ROOT / "front")
    assert [(one["host"], one["v"]) for one in linked] == [("pc-girni.docketrun.in", 1)]
    assert "ok    a link of pc-girni.docketrun.in" in out and "done" in out


def test_back_sends_what_was_kept(place, capsys):
    folder, state, server, linked, args = place
    assert update.main(args + ["--back"]) == 1                          # nothing was kept yet
    assert server.seen == []
    (state / "before-20261225-070000").mkdir()
    (state / "before-20261225-070000" / "Dockerfile").write_text(OLD)
    assert update.main(args + ["--back"]) == 0, capsys.readouterr()
    changes = [(method, path, body) for method, path, body, _ in server.seen if method != "GET"]
    assert [(method, path) for method, path, _ in changes] == [("PATCH", "/api/v1/applications/abc123"), ("POST", "/api/v1/deploy?uuid=abc123")]
    assert base64.b64decode(changes[0][2]["dockerfile"]).decode() == OLD
    assert linked, "the PCs are looked for afterwards"


def test_a_refusal_stops_and_shows_no_body(place, capsys):
    folder, _, server, _, args = place
    server.refuse = ("POST", "/api/v1/applications/abc123/envs")
    assert update.main(args + ["--go"]) == 1
    out = capsys.readouterr()
    assert "422" in out.err and not [value for value in values(folder) if value in out.err + out.out]
    assert not [path for _, path in sent(server) if path.startswith("/api/v1/deploy")]


def test_the_packed_dockerfile_holds_the_sources_without_tests(tmp_path):
    text = update.pack(ROOT / "front")
    assert text == update.pack(ROOT / "front") and "COPY go.mod" not in text and len(text) < 100_000
    blob = next(line for line in text.splitlines() if line.startswith("RUN echo ")).split()[2]
    with tarfile.open(fileobj=io.BytesIO(base64.b64decode(blob))) as tar:
        for member in tar.getmembers():
            (tmp_path / Path(member.name).name).write_bytes(tar.extractfile(member).read())
    wanted = sorted(p.name for p in (ROOT / "front").iterdir() if p.name == "go.mod" or p.suffix == ".go" and not p.name.endswith("_test.go"))
    assert sorted(p.name for p in tmp_path.iterdir()) == wanted
    go = shutil.which("go") or str(Path.home() / ".local/bin/go")
    if Path(go).exists():                                               # and they are enough to build it
        subprocess.run([go, "build", "-o", str(tmp_path / "vpc-front"), "."], cwd=tmp_path, check=True, timeout=300)

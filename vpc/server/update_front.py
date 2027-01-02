#!/usr/bin/env python3
"""The second deploy of the server's app vpc-front, and the way back (install.md 2). Without --go or --back it only prints what it would
send, with every value hidden. It changes that one app of Coolify and nothing else on the server. No value and no token is printed."""
import argparse
import base64
import gzip
import hashlib
import io
import json
import os
import socket
import ssl
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from keys import Refused, read_env                              # noqa: E402  the sibling script, also when this one runs by its path

ROOT = Path(__file__).resolve().parents[2]
STATE = "~/.claude/runs/20261223-virtual-pc/deploy"             # app-uuid.txt, and what was there before each change
TOKEN_FILE = "~/Documents/CODE_FILES/DOCKETRUN_EC2/.claude/settings.local.json"
API = "https://cloud.docketrun.in/api/v1"
COPY = "COPY go.mod *.go ./"
NAMES = ("PC_KEYS", "JOIN_KEYS", "BLOCKED_HOSTS", "DOMAIN", "NEED_PROXY")   # what keys.py changes
HIDDEN = "•••"


def pack(front: Path) -> str:
    """One Dockerfile with the Go files and go.mod in it, for a build without a context. The same input gives the same text."""
    files = sorted(p for p in front.iterdir() if p.name == "go.mod" or p.name.endswith(".go") and not p.name.endswith("_test.go"))
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for path in files:
            info = tarfile.TarInfo(path.name)
            data = path.read_bytes()
            info.size, info.mode = len(data), 0o644
            tar.addfile(info, io.BytesIO(data))
    packed = base64.b64encode(gzip.compress(raw.getvalue(), 9, mtime=0)).decode()
    lines = (front / "Dockerfile").read_text().splitlines()
    if lines.count(COPY) != 1 or len(packed) > 60_000:         # Coolify hands the Dockerfile on as one argument
        raise Refused(f"front/Dockerfile needs exactly one line '{COPY}', and the packed source at most 60,000 characters.")
    lines[lines.index(COPY)] = f"RUN echo {packed} | base64 -d | tar -xz"
    text = "\n".join(lines) + "\n"
    if not text.isascii():
        raise Refused("The Dockerfile holds something else than ASCII, which Coolify does not take.")
    return text


class Coolify:
    def __init__(self, api: str, token_file: Path, uuid: str, dry: bool):
        self.api, self.token_file, self.uuid, self.dry = api.rstrip("/"), token_file, uuid, dry

    def call(self, method: str, path: str, body: dict | None = None, shown: dict | None = None):
        if self.dry:
            print(method, path, json.dumps(shown if shown is not None else body, ensure_ascii=False) if body else "")
            return None
        token = json.loads(self.token_file.read_text())["env"]["COOLIFY_API_TOKEN"]
        request = urllib.request.Request(self.api + path, method=method,
                                         data=None if body is None else json.dumps(body).encode(),
                                         headers={"Authorization": "Bearer " + token, "Accept": "application/json", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                return json.loads(answer.read().decode() or "null")
        except urllib.error.HTTPError as error:                 # its body may repeat what was sent
            raise Refused(f"Coolify refused {method} {path.split('?')[0]} with {error.code}. Nothing after it was sent.") from None
        except (urllib.error.URLError, OSError, ValueError):
            raise Refused(f"Coolify did not answer {method} {path.split('?')[0]}.") from None

    @property
    def app(self) -> str:
        return f"/applications/{self.uuid}"

    def dockerfile(self, text: str) -> None:
        self.call("PATCH", self.app, {"dockerfile": base64.b64encode(text.encode()).decode()},
                  shown={"dockerfile": f"{len(text)} characters, sha256 {hashlib.sha256(text.encode()).hexdigest()[:16]}"})

    def variables(self, env: dict) -> None:
        """What keys.py changes is set anew, what is missing is added, and the others stay as they are."""
        have = {} if self.dry else {e["key"]: e["uuid"] for e in self.call("GET", f"{self.app}/envs") if not e.get("is_preview")}
        for name, value in env.items():
            if name not in NAMES and name in have:
                continue
            if not value:                                       # Coolify takes no empty value
                if name in have:
                    self.call("DELETE", f"{self.app}/envs/{have[name]}")
                continue
            body = {"key": name, "value": value, "is_preview": False, "is_literal": True, "is_runtime": True, "is_buildtime": False}
            self.call("PATCH" if name in have else "POST", f"{self.app}/envs", body, shown=body | {"value": HIDDEN})

    def deploy(self, wait: float) -> None:
        answer = self.call("POST", f"/deploy?uuid={self.uuid}")
        if self.dry:
            return
        try:
            one = answer["deployments"][0]["deployment_uuid"]
        except (KeyError, IndexError, TypeError):
            raise Refused("Coolify did not name the deployment. Look at the app in Coolify.") from None
        end = time.monotonic() + wait
        while (state := self.call("GET", f"/deployments/{one}").get("status")) not in ("finished", "failed", "cancelled-by-user"):
            if time.monotonic() > end:
                raise Refused(f"The deployment is still {state!r} after {wait:.0f} s. Look at the app in Coolify.")
            time.sleep(min(5, wait / 10))
        if state != "finished":
            raise Refused(f"The deployment ended as {state!r}. The app of before goes on. --back sends the Dockerfile of before.")


def keep(coolify: Coolify, state: Path) -> None:
    """The Dockerfile of now and the names of the variables, before anything changes."""
    app, envs = coolify.call("GET", coolify.app), coolify.call("GET", f"{coolify.app}/envs")
    if coolify.dry:
        return
    now = app.get("dockerfile") or ""
    if not now.lstrip().startswith(("FROM", "#")):
        now = base64.b64decode(now).decode()
    if not now.strip():
        raise Refused("The app has no Dockerfile that could be kept. Nothing was changed.")
    folder = state / time.strftime("before-%Y%m%d-%H%M%S")
    folder.mkdir(mode=0o700, parents=True)
    (folder / "Dockerfile").write_text(now)
    (folder / "variables.txt").write_text("".join(f"{e['key']}\n" for e in envs))
    print("kept what was there in", folder)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


def answers(url: str) -> int | str:
    opener = urllib.request.build_opener(_NoRedirect)
    for last in (False, False, True):
        try:
            with opener.open(urllib.request.Request(url, headers={"User-Agent": "curl/8"}), timeout=25) as got:
                return got.status
        except urllib.error.HTTPError as error:
            return error.code
        except (urllib.error.URLError, OSError) as error:       # DNS drops now and then: asked three times
            if last:
                return type(getattr(error, "reason", error)).__name__
            time.sleep(2)


def sites(coolify: Coolify) -> dict:
    """The status of Coolify itself and of one other app of the server."""
    api = urllib.parse.urlsplit(coolify.api)
    others = sorted(u.strip() for app in coolify.call("GET", "/applications") if app.get("name") != "vpc-front"
                    for u in (app.get("fqdn") or "").split(",") if u.strip().startswith("http"))
    return {url: answers(url) for url in [f"{api.scheme}://{api.netloc}", *others[:1]]}


def linked(front: str, host: str, key: str, certificate: Path) -> bool:
    """One link as the PC makes it, closed at once; the certificate has to be exactly the one of link.crt."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    context.set_alpn_protocols(["vpc-link/1"])
    pinned = ssl.PEM_cert_to_DER_cert(certificate.read_text())
    name, _, port = front.rpartition(":")
    try:
        with socket.create_connection((name, int(port)), 10) as plain, context.wrap_socket(plain, server_hostname=host) as secure:
            if secure.getpeercert(binary_form=True) != pinned:
                return False
            secure.sendall((json.dumps({"v": 1, "host": host, "key": key}) + "\n").encode())
            with secure.makefile("rb") as lines:
                return json.loads(lines.readline(4096)).get("ok") is True
    except (OSError, ValueError, AttributeError):
        return False


def proof(coolify: Coolify, keys: Path, front: str, before: dict, wait: float) -> None:
    """The proof of the first time: the PCs with a key here link again within a minute, and the other sites answer as before."""
    table = json.loads((keys / "keys.json").read_text())
    failed = []
    for host, pc in table.items():
        if "key" not in pc:
            continue
        end = time.monotonic() + min(wait, 60)
        while not (ok := linked(front, host, pc["key"], keys / "link.crt")) and time.monotonic() < end:
            time.sleep(min(3, wait / 10))
        print(("ok   " if ok else "FAULT"), "a link of", host)
        failed += [] if ok else [host]
    after = sites(coolify)
    for url, status in before.items():
        print(("ok   " if after.get(url) == status else "FAULT"), url, "answered", status, "and now", after.get(url))
        failed += [] if after.get(url) == status else [url]
    if failed:
        raise Refused(f"Not as before: {', '.join(failed)}. The way back: --back.")


def run(args) -> None:
    state, keys = Path(args.state).expanduser(), Path(args.keys).expanduser()
    env = read_env(keys / "server.env")
    if not env:
        raise Refused(f"There is no server.env in {keys}. Make it with vpc/server/keys.py.")
    uuid = (state / "app-uuid.txt").read_text().strip()
    if not uuid.isalnum():
        raise Refused("app-uuid.txt holds no uuid.")
    send = args.go or args.back is not None
    coolify = Coolify(args.api, Path(args.token_file).expanduser(), uuid, dry=not send)
    front = args.front or f"pc.{env.get('DOMAIN') or 'docketrun.in'}:443"
    if args.back is not None:
        kept = Path(args.back) if args.back else max(state.glob("before-*"), default=None)
        if kept is None or not (kept / "Dockerfile").is_file():
            raise Refused("Nothing was kept to go back to.")
        text = (kept / "Dockerfile").read_text()
        print("back to what was kept in", kept)
    else:
        text = pack(ROOT / "front")
    before = sites(coolify) if send else {}
    if args.back is None:
        keep(coolify, state)
    coolify.dockerfile(text)
    if args.back is None:
        coolify.variables(env)
    coolify.deploy(args.wait)
    if send:
        proof(coolify, keys, front, before, args.wait)
        print("done")
    else:
        print("Nothing was sent. --go sends it: only after his word for this deploy.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The second deploy of vpc-front. Without --go nothing is sent.")
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--dry-run", action="store_true", help="print each request, send nothing (the default)")
    how.add_argument("--go", action="store_true", help="only after the owner's word")
    how.add_argument("--back", nargs="?", const="", help="send the Dockerfile that was kept (the newest, or the folder given)")
    parser.add_argument("--keys", default="~/.config/vpc-front")
    parser.add_argument("--state", default=STATE)
    parser.add_argument("--api", default=API)
    parser.add_argument("--token-file", default=TOKEN_FILE)
    parser.add_argument("--front", help="host:port where a link is tried afterwards")
    parser.add_argument("--wait", type=float, default=900, help="seconds for the deployment")
    try:
        run(parser.parse_args(argv))
    except (Refused, OSError) as why:
        print(why if isinstance(why, Refused) else f"{why.filename}: {why.strerror}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

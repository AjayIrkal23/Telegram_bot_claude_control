"""The world around a machine, inside the runner's process on 127.0.0.1 (test-machines.md 2, contracts 30.6):
`async with Standins(out) as s` starts them first, `Machine(column, forwards=s.forwards)` takes their ports, and
`await s.prepare(m)` makes the machine trust Pebble and take its wheels from the mirror."""
import asyncio
import hashlib
import importlib.util
import shutil
import subprocess
import sys
import time
from pathlib import Path

from faketelegram import FakeTelegram, Refuse

from vpc.tests.machines import image, names, tree
from vpc.tests.machines.fakes.acme import Acme
from vpc.tests.machines.fakes.tls import Relay
from vpc.tests.machines.fakes.web import Web
from vpc.tests.machines.remote import free_port

REPO = Path(__file__).resolve().parents[3]
ACME_NAMES = ("acme-v02.api.letsencrypt.org", "acme-staging-v02.api.letsencrypt.org")
TELEGRAM, PUSH, SPEED, PIP = "api.telegram.org", "fcm.googleapis.com", "speed.cloudflare.com", "pip.machines.internal"


def push_service():
    """vpc/tests/data/push/service.py, as it is."""
    spec = importlib.util.spec_from_file_location("vpc_push_service", REPO / "vpc/tests/data/push/service.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.PushService()


def front_binary() -> Path:
    source = REPO / "front"
    made = tree._build("front", tree.digest(source, sorted(p.name for p in source.glob("*.go")) + ["go.mod"]),
                       lambda to: tree._call(["go", "build", "-p", "2", "-trimpath", "-buildvcs=false", "-o",
                                              str(to / "vpc-front"), "."], source, CGO_ENABLED="0"))
    return made / "vpc-front"


def server_keys(who: dict) -> Path:
    """The server's folder as vpc/server/keys.py makes it, around the certificate and the join secret that the
    snapshots already pin: the front of the stand-ins reads its `server.env`, and a setup is given its `line`.
    It lies beside them, so that each identity has its own."""
    folder = Path(who["link_cert"]).with_name("server")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    shutil.copyfile(who["link_cert"], folder / "link.crt")
    shutil.copyfile(who["link_key"], folder / "link.key")
    (folder / "join").write_text(who["join"] + "\n")
    key = hashlib.sha256(who["front_key"].encode()).hexdigest()
    subprocess.run([sys.executable, str(REPO / "vpc/server/keys.py"), "--dir", str(folder), "--domain", names.DOMAIN,
                    "--pc-hash", f"{who['host']}={key}"], check=True, capture_output=True)
    return folder


class Front:
    """Our own vpc-front, built from the tree."""

    def __init__(self, folder: Path, who: dict):
        self.folder, self.who = folder, who
        self.port, self.health, self.process = free_port(), free_port(), None
        self.host = who["host"]
        self.line = ""

    async def __aenter__(self) -> "Front":
        server = server_keys(self.who)
        self.line = (server / "line").read_text().strip()
        told = dict(row.split("=", 1) for row in (server / "server.env").read_text().splitlines()) | {
            "LISTEN": f"127.0.0.1:{self.port}", "HEALTH_LISTEN": f"127.0.0.1:{self.health}",
            "NEED_PROXY": "0",                              # no Traefik stands in front of it here
            "NAMES_PER_ADDRESS": "1000", "NAMES_PER_DAY": "1000"}
        with open(self.folder / "front.log", "ab") as log:
            self.process = await asyncio.create_subprocess_exec(
                "/usr/bin/setpriv", "--pdeathsig", "KILL", str(front_binary()), env=told, stdout=log, stderr=log)
        for _ in range(200):
            try:
                (await asyncio.open_connection("127.0.0.1", self.port))[1].close()
                return self
            except ConnectionError:
                if self.process.returncode is not None:
                    break
                await asyncio.sleep(0.05)
        raise RuntimeError(f"the front did not start:\n{(self.folder / 'front.log').read_text()[-2000:]}")

    async def __aexit__(self, *_) -> None:
        if self.process and self.process.returncode is None:
            self.process.kill()
            await self.process.wait()


class Telegram(FakeTelegram):
    """With getChat and getUserProfilePhotos, which a setup asks for and the bot's tests do not have, and as Telegram
    does: getMe answers the number of the token, and only two long polls for one token are in each other's way."""

    def __init__(self, port: int = 0):
        super().__init__(port)
        self.first, self.others = "", {}    # the bot whose updates stand here; every further one has its own polls
        self.apart: set[str] = set()        # the bots with a chat of their own: nothing of them stands here

    def bot(self, token: str) -> "Telegram":
        """The chat of a second bot, with its own messages, board and long poll (`join.bots`)."""
        number = token.split(":")[0]
        self.apart.add(number)
        return self.others.setdefault(number, Telegram())

    def quiet(self, on: bool) -> None:
        if on:
            self.poll = None            # a long poll that already waits gets nothing either
        super().quiet(on)

    async def answer(self, token: str, method: str, args: dict, reader):
        number = token.split(":")[0]            # another secret of one bot is still that bot
        if number in self.apart:
            return await self.others[number].answer(token, method, args, reader)
        if method == "getupdates" and token not in self.revoked:
            self.first = self.first or number
            if number != self.first:
                return await self.others.setdefault(number, FakeTelegram()).answer(token, method, args, reader)
        if token in self.revoked or method not in ("getchat", "getuserprofilephotos"):
            said = await super().answer(token, method, args, reader)
            return said | {"id": int(token.split(":")[0])} if method == "getme" else said
        self.asked.append((time.monotonic(), method, args))
        if method == "getuserprofilephotos":
            return {"total_count": int("photo" in self.profile), "photos": []}
        chat = int(args["chat_id"])
        if chat not in self.started:
            raise Refuse(400, "Bad Request: chat not found")
        return {"id": chat, "first_name": "Owner"}


class Standins:
    """`ubuntu`: whose wheels the mirror offers; None leaves the mirror empty. `line`: of the server, for a setup."""

    def __init__(self, out: Path, ubuntu: str | None = None):
        self.out, self.ubuntu = Path(out) / "standins", ubuntu
        self.entered: list = []
        self.forwards: dict[str, int] = {}

    async def _enter(self, part):
        made = await part.__aenter__()
        self.entered.append(part)
        return made

    async def __aenter__(self) -> "Standins":
        self.out.mkdir(parents=True, exist_ok=True)
        try:
            await self._start()
        except BaseException:
            await self.__aexit__()
            raise
        return self

    async def _start(self) -> None:
        self.who = image.identity()
        self.ca, ca_key = image.authority()
        every = [*ACME_NAMES, TELEGRAM, PUSH, SPEED, PIP, "localhost", "127.0.0.1"]
        self.cert, key = image.certificate(self.out, "standins", every, by=(self.ca, ca_key))
        self.front = await self._enter(Front(self.out, self.who))
        self.line = self.front.line
        self.acme = await self._enter(Acme(self.out, self.cert, key, self.front.port, free_port))
        self.telegram = await self._enter(Telegram())
        self.push = push_service().__enter__()
        wheels = await asyncio.to_thread(tree.wheels, self.ubuntu) if self.ubuntu else None
        self.files = await self._enter(Web(wheels))
        relays = {TELEGRAM: int(self.telegram.url.rsplit(":", 1)[1]), PUSH: int(self.push.url.rsplit(":", 1)[1]),
                  SPEED: self.files.port, PIP: self.files.port}
        self.forwards = {names.DOMAIN: self.front.port} | {name: self.acme.port for name in ACME_NAMES}
        for name, port in relays.items():
            self.forwards[name] = (await self._enter(Relay(port, self.cert, key))).port

    async def __aexit__(self, *_) -> None:
        push = getattr(self, "push", None)
        if push:
            await asyncio.to_thread(push.__exit__, None, None, None)
            self.push = None
        while self.entered:
            await self.entered.pop().__aexit__(None, None, None)

    async def prepare(self, m) -> None:
        """Trust and pip are bent in the machine, never in the app: Pebble's root (new at each start) joins the trust
        store, and pip asks the mirror. To the disk at once: a case may cut the power right after."""
        await m.put(self.acme.root, "/usr/local/share/ca-certificates/vpc-pebble.crt")
        rc, out, error = await m.run(
            "update-ca-certificates >/dev/null && printf '[global]\\nindex-url = https://" + PIP + "/simple/\\n"
            "cert = /etc/ssl/certs/ca-certificates.crt\\n' > /etc/pip.conf && sync", timeout=120)
        if rc:
            raise RuntimeError(f"the machine did not take the authority of the test: {out}{error}")

"""The whole virtual PC on this machine for the end-to-end run (tests.md 2): one front; one, two or three PCs of
`pcs.json` (a "mercy" and a "girni" unless told), each with vpc-root and vpc-agent in test mode and a door; a Bot API
that writes down what it gets and a push service. Nothing of it touches the real PC: folders and sockets are its own,
root commands are only recorded, ports are free ones of 127.0.0.1.

In Python:      with Stack() as stack: stack.pcs["mercy"].admin("pair")
For Playwright: `python stack.py [--web dist] [--fixtures folder] [--pcs mercy,girni]` prints one line of JSON when
                everything is up, answers each line of orders (orders.py) and ends when its stdin closes. The fixtures
                of a PC (contracts 2) are copied from <folder>/<name>."""
import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from base64 import b64encode
from pathlib import Path

import lists
import orders
import outside
import stand_servers
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from fake_telegram import OWNER, Telegram  # noqa: F401  (OWNER: of this stack's users)
from onepc import PC, ask

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PCS = lists.ALL[:2]
PIN = "482913"
_push = importlib.util.spec_from_file_location("vpc_push_service", REPO / "vpc/tests/data/push/service.py")
PUSH = importlib.util.module_from_spec(_push)
_push.loader.exec_module(PUSH)


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Stack:
    def __init__(self, web: Path | None = None, fixtures: Path | None = None, pin: str | None = PIN,
                 names: tuple[str, ...] = ("mercy", "girni"), joined: bool = False, spare: tuple[str, ...] = ()):
        """joined: the PCs are on each other's lists in vpc-root, as after a joining (27.5); else only what the agent
        and the page read says so. spare: PCs that are not there yet; `add` switches one on, on no list but its own."""
        self.web, self.fixtures, self.pin, self.list = web, fixtures, pin, lists.chosen(names)
        self.joined = joined
        self.dir = Path(tempfile.mkdtemp(prefix="vpce", dir=stand_servers.BASE))
        self.mark = stand_servers.hold(self.dir)        # says to the next stand that this one lives
        self.clock, self.telegram = self.dir / "clock", Telegram(self.dir / "telegram.jsonl")
        self.push = PUSH.PushService()
        self.port, self.health = free_port(), free_port()
        self.programs: dict[str, subprocess.Popen] = {}
        self.pcs = {entry["name"]: PC(self, entry) for entry in self.list}
        self.spare = {entry["name"]: PC(self, entry, [entry]) for entry in lists.chosen(spare)}

    def __enter__(self) -> "Stack":
        try:
            self._start()
        except BaseException:
            self.stop()
            raise
        return self

    def __exit__(self, *_) -> None:
        self.stop()

    def _start(self) -> None:
        stand_servers.end(stand_servers.dead)           # what a killed run has left behind
        self.clock.write_text("0")
        (self.dir / "bin").mkdir()
        for source in ("front", "vpc/door"):
            subprocess.run(["go", "build", "-p", "2", "-o", f"{self.dir}/bin/", "."], cwd=REPO / source, check=True)
        self._certificate("link", "vpc-link")
        # One certificate for each name, as on real PCs: with one for all, Chrome sends what it asks of one PC over the
        # line that it has to another. They share the key, so `spki()` speaks of all.
        for entry in lists.ALL:
            self._certificate(f"pc-{entry['name']}", entry["host"], key="pc")
        (self.dir / "pc.pem").write_text("".join((self.dir / f"pc-{e['name']}.pem").read_text() for e in lists.ALL))
        der = ssl.PEM_cert_to_DER_cert((self.dir / "link.pem").read_text())
        self.cert_sha256 = hashlib.sha256(der).hexdigest()
        self.start_front()
        for pc in self.pcs.values():
            pc.write()
            pc.start_root()
            if self.pin:
                pc.admin("pin", new_pin=self.pin)
            pc.start_agent()
        keys = {name: ask(pc.root_socket, {"id": 1, "op": "hello"}, "data")["root_pub"] for name, pc in self.pcs.items()}
        for pc in self.pcs.values():
            pc.write_list(keys)
        if self.joined:                     # vpc-root has its list from its start on, so each PC is switched off once
            for pc in self.pcs.values():
                pc.stop()
                pc.join(keys)
                pc.start_root()
                pc.start_agent()

    def spki(self) -> str:
        """What Chrome's `--ignore-certificate-errors-spki-list` takes: without it, no service worker on these pages."""
        key = x509.load_pem_x509_certificate((self.dir / "pc.pem").read_bytes()).public_key()
        der = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        return b64encode(hashlib.sha256(der).digest()).decode()

    def _certificate(self, name: str, host: str, key: str = "") -> None:
        """`<name>.pem` for `host`, with the key `<key or name>.key`, which is made when it is not there."""
        own = self.dir / f"{key or name}.key"
        new = ["-key", str(own)] if own.exists() else ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                                                       "-nodes", "-keyout", str(own)]
        subprocess.run(["openssl", "req", "-x509", *new, "-days", "2", "-out", str(self.dir / f"{name}.pem"),
                        "-subj", f"/CN={host}", "-addext", f"subjectAltName=DNS:{host}"],
                       check=True, capture_output=True)

    def start_front(self) -> None:
        cert, key = (b64encode((self.dir / file).read_bytes()).decode() for file in ("link.pem", "link.key"))
        keys = ",".join(f"{pc.host}={hashlib.sha256(pc.key.encode()).hexdigest()}" for pc in self._every().values())
        self.run("front", [str(self.dir / "bin/vpcfront")], PC_KEYS=keys, LINK_CERT=cert, LINK_KEY=key,
                 LISTEN=f"127.0.0.1:{self.port}", HEALTH_LISTEN=f"127.0.0.1:{self.health}")
        self.wait(lambda: socket.create_connection(("127.0.0.1", self.port), 1).close() or True, "the front")

    def _every(self) -> dict[str, PC]:
        return {**self.pcs, **self.spare}

    def add(self, name: str) -> None:
        """A spare PC is set up and switched on, with the page and the files that vpc-root writes; it has joined nobody."""
        pc = self.spare.pop(name)
        self.pcs[name] = pc
        pc.write()
        pc.join({})
        pc.start_root()
        if self.pin:
            pc.admin("pin", new_pin=self.pin)
        pc.start_agent()

    # programs

    def claude_socket(self, pc: str) -> str:
        """Without it the agent's Claude parts read the real `claude-rc` of this PC (agent/claude/bot.py)."""
        return f"vpce-{self.dir.name}-{pc}"

    def run(self, name: str, argv: list[str], **env: str) -> None:
        """setpriv: it ends with this program, however this one ends. A program in Python runs through alone.py: it reaches
        the PCs of the stack by their names, and nothing outside this machine. One told an address outside is not started."""
        if Path(argv[0]).name.startswith("python"):
            program = next(at for at, word in enumerate(argv) if word.endswith(".py"))
            argv = [*argv[:program], str(HERE / "alone.py"), *argv[program:]]
        own = {"VPC_TEST": "1", "CLAUDE_RC_SOCKET": self.claude_socket(name.rsplit("-", 1)[0]),
               "VPC_E2E_FRONT": str(self.port), "VPC_E2E_HOSTS": ",".join(entry["host"] for entry in lists.ALL),
               "SSL_CERT_FILE": str(self.dir / "pc.pem")}
        outside.refuse(name, own | env)
        with open(self.dir / f"{name}.log", "ab") as log:
            self.programs[name] = subprocess.Popen(["/usr/bin/setpriv", "--pdeathsig", "TERM", *argv], stdout=log,
                                                   stdin=subprocess.DEVNULL, stderr=log, cwd=self.dir,
                                                   env=outside.inherited(os.environ) | own | env)

    def end(self, name: str) -> None:
        program = self.programs.pop(name, None)
        if program:
            program.terminate()
            try:
                program.wait(25)
            except subprocess.TimeoutExpired:
                program.kill()
                program.wait()

    def wait(self, ready, what: str, seconds: float = 20) -> None:
        end, why = time.monotonic() + seconds, None
        while time.monotonic() < end:
            try:
                if ready():
                    return
            except (OSError, RuntimeError, ValueError) as error:
                why = error
            time.sleep(0.05)
        raise RuntimeError(f"{what} did not come up ({why}){self.logs()}")

    def logs(self) -> str:
        return "".join(f"\n--- {path.name}\n{path.read_text()[-4000:]}" for path in sorted(self.dir.glob("*.log")))

    def later(self, seconds: float) -> None:
        """The clock of both PCs goes on (contracts 2, `clock`)."""
        self.clock.write_text(str(float(self.clock.read_text()) + seconds))

    def about(self) -> dict:
        return {"port": self.port, "clock": str(self.clock), "pin": self.pin, "telegram": str(self.telegram.path),
                "push": self.push.url, "spki": self.spki(), "pcs": {name: pc.about() for name, pc in self._every().items()}}

    def stop(self) -> None:
        for name in sorted(self.programs):                  # the agent (with its door) before its vpc-root
            self.end(name)
        stand_servers.end(lambda folder: folder == self.dir)
        self.telegram.close()
        self.push.close()
        shutil.rmtree(self.dir, ignore_errors=True)
        self.mark.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--web", type=Path)
    parser.add_argument("--fixtures", type=Path)
    parser.add_argument("--pcs", default="mercy,girni")
    parser.add_argument("--joined", action="store_true")
    parser.add_argument("--spare", default="")
    options = parser.parse_args()
    for ending in (signal.SIGTERM, signal.SIGINT):
        signal.signal(ending, lambda number, _: sys.exit(128 + number))
    spare = tuple(name for name in options.spare.split(",") if name)
    with Stack(options.web, options.fixtures, names=tuple(options.pcs.split(",")), joined=options.joined,
               spare=spare) as stack:
        print(json.dumps(stack.about()), flush=True)
        for line in sys.stdin:
            print(json.dumps(orders.run(stack, json.loads(line))), flush=True)


if __name__ == "__main__":
    main()

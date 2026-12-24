"""The whole virtual PC on this machine for the end-to-end run (tests.md 2): one front, a "mercy" and a "girni", each
with vpc-root and vpc-agent in test mode and a door, and a Bot API that writes down what it gets. Nothing of it touches
the real PC: folders and sockets are its own, root commands are only recorded, ports are free ones of 127.0.0.1.

In Python:      with Stack() as stack: stack.pcs["mercy"].admin("pair")
For Playwright: `python stack.py [--web dist] [--fixtures folder]` prints one line of JSON when everything is up and
                ends when its stdin closes. The fixtures of a PC (contracts 2) are copied from <folder>/<name>."""
import argparse
import hashlib
import json
import os
import secrets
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

from fake_telegram import BOT, OWNER, Telegram

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PCS = json.loads((REPO / "vpc" / "pcs.json").read_text())
PIN = "482913"
PAGES = {"index.html": "<title>browser door</title>", "tg/index.html": "<title>Telegram door</title>"}


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def ask(path: str, message: dict, field: str):
    """One line to a Unix socket, one line back; `field` of it, or RuntimeError with what it says instead."""
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(60)
        conn.connect(path)
        conn.sendall(json.dumps(message).encode() + b"\n")
        with conn.makefile("rb") as answers:
            answer = json.loads(answers.readline())
    if field not in answer or answer.get("ok") is False:
        raise RuntimeError(answer.get("msg") or answer.get("error") or str(answer))
    return answer[field]


class PC:
    def __init__(self, stack: "Stack", entry: dict):
        self.stack, self.name, self.host, self.shared = stack, entry["name"], entry["host"], entry["shared"]
        self.dir = stack.dir / self.name                    # short: a socket path holds 107 bytes
        self.key = secrets.token_hex(32)
        self.origins = list(dict.fromkeys([f"https://{PCS[0]['host']}", f"https://{self.host}"]))
        self.root_socket, self.ctl_socket = str(self.dir / "root.sock"), str(self.dir / "agent" / "ctl.sock")

    def write(self) -> None:
        """The settings of contracts 2, each with its keys for the test mode."""
        stack, fixtures = self.stack, self.dir / "fixtures"
        for folder in ("agent", "root", "web/tg", "tmux", "fixtures"):
            (self.dir / folder).mkdir(parents=True, exist_ok=True)
        if stack.fixtures and (stack.fixtures / self.name).is_dir():
            shutil.copytree(stack.fixtures / self.name, fixtures, dirs_exist_ok=True)
        if stack.web:
            shutil.copytree(stack.web, self.dir / "web", dirs_exist_ok=True)
        else:
            for name, text in PAGES.items():
                (self.dir / "web" / name).write_text(text)
        page = [{key: value for key, value in pc.items() if key != "wake"} for pc in PCS]
        self._json("web/config.json", {"pc": self.name, "build": "e2e", "bot": "testbot", "caa": False, "pcs": page})
        both = {"pc": self.name, "host": self.host, "shared": self.shared, "origins": self.origins,
                "clock": str(stack.clock), "root_socket": self.root_socket, "fixtures": str(fixtures)}
        self._json("root.json", {
            **both, "state_dir": str(self.dir / "root"), "user": "tester", "uid": os.getuid(), "owner_ids": [OWNER],
            "bot_ids": [BOT], "exec": "record", "bot_api": stack.telegram.url, "tg_public_key": stack.telegram.public,
            "switches": {"screen_view_first": self.shared, "screen_notice": self.shared}})
        (self.dir / "bot.env").write_text(f"TELEGRAM_BOT_TOKEN={BOT}:e2e-token\n")
        self._json("agent.json", {
            **both, "state_dir": str(self.dir / "agent"), "web_root": str(self.dir / "web"),
            "projects_roots": [str(self.dir)],
            "front": {"addr": f"127.0.0.1:{stack.port}", "cert_sha256": stack.cert_sha256, "key": self.key},
            "acme": {"email": "", "directory": "http://127.0.0.1:1/directory"},
            "wake": {pc["name"]: pc["wake"] for pc in PCS if pc.get("wake") and pc["name"] != self.name},
            "door_bin": str(stack.dir / "bin/vpcdoor"),
            "door_args": ["--test-cert", str(stack.dir / "pc.pem"), "--test-key", str(stack.dir / "pc.key")],
            "screen_cmd": [sys.executable, str(HERE / "fake_screen.py")],
            "env": {"GSETTINGS_BACKEND": "keyfile", "XDG_CONFIG_HOME": str(self.dir / "config")}})

    def _json(self, name: str, data: dict) -> None:
        (self.dir / name).write_text(json.dumps(data))

    def start_root(self) -> None:
        self.stack.run(f"{self.name}-root", ["/usr/bin/python3", "-I", "-B", str(REPO / "vpc/root/main.py")],
                       VPC_ROOT_CONFIG=str(self.dir / "root.json"))
        self.stack.wait(lambda: self.admin("status"), f"vpc-root of {self.name}")

    def start_agent(self) -> None:
        self.stack.run(f"{self.name}-agent", [sys.executable, "-B", str(REPO / "vpc/agent/main.py")],
                       VPC_AGENT_CONFIG=str(self.dir / "agent.json"), TMUX_TMPDIR=str(self.dir / "tmux"),
                       VPC_FAKE_SCREEN=str(self.dir / "screen.jsonl"))
        self.stack.wait(lambda: self.chat("page")["up"], f"vpc-agent with the door of {self.name}")

    def stop(self) -> None:
        """This PC is switched off."""
        for part in ("agent", "root"):
            self.stack.end(f"{self.name}-{part}")

    def admin(self, cmd: str, **more):
        """What `vpc` does at the PC, as root would: in test mode the own user counts as root."""
        return ask(self.root_socket, {"id": 1, "op": "admin", "cmd": cmd, **more}, "data")

    def chat(self, cmd: str, **args):
        """What the bot asks for."""
        return ask(self.ctl_socket, {"cmd": cmd, "args": args}, "ok")

    def about(self) -> dict:
        return {"host": self.host, "dir": str(self.dir), "root_socket": self.root_socket, "ctl_socket": self.ctl_socket,
                "exec_log": str(self.dir / "root/exec.log"), "acts_log": str(self.dir / "agent/acts.log"),
                "screen_log": str(self.dir / "screen.jsonl")}


class Stack:
    def __init__(self, web: Path | None = None, fixtures: Path | None = None, pin: str | None = PIN):
        self.web, self.fixtures, self.pin = web, fixtures, pin
        self.dir = Path(tempfile.mkdtemp(prefix="vpce"))
        self.clock, self.telegram = self.dir / "clock", Telegram(self.dir / "telegram.jsonl")
        self.port, self.health = free_port(), free_port()
        self.programs: dict[str, subprocess.Popen] = {}
        self.pcs = {entry["name"]: PC(self, entry) for entry in PCS}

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
        self.clock.write_text("0")
        (self.dir / "bin").mkdir()
        for source in ("front", "vpc/door"):
            subprocess.run(["go", "build", "-p", "2", "-o", f"{self.dir}/bin/", "."], cwd=REPO / source, check=True)
        self._certificate("link", ["vpc-link"])
        self._certificate("pc", [pc["host"] for pc in PCS])
        der = ssl.PEM_cert_to_DER_cert((self.dir / "link.pem").read_text())
        self.cert_sha256 = hashlib.sha256(der).hexdigest()
        self.start_front()
        for pc in self.pcs.values():
            pc.write()
            pc.start_root()
            if self.pin:
                pc.admin("pin", new_pin=self.pin)
            pc.start_agent()

    def _certificate(self, name: str, hosts: list[str]) -> None:
        names = ",".join(f"DNS:{host}" for host in hosts)
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                        "-nodes", "-days", "2", "-keyout", str(self.dir / f"{name}.key"), "-out",
                        str(self.dir / f"{name}.pem"), "-subj", f"/CN={hosts[0]}", "-addext",
                        f"subjectAltName={names}"], check=True, capture_output=True)

    def start_front(self) -> None:
        cert, key = (b64encode((self.dir / file).read_bytes()).decode() for file in ("link.pem", "link.key"))
        keys = ",".join(f"{pc.host}={hashlib.sha256(pc.key.encode()).hexdigest()}" for pc in self.pcs.values())
        self.run("front", [str(self.dir / "bin/vpcfront")], PC_KEYS=keys, LINK_CERT=cert, LINK_KEY=key,
                 LISTEN=f"127.0.0.1:{self.port}", HEALTH_LISTEN=f"127.0.0.1:{self.health}")
        self.wait(lambda: socket.create_connection(("127.0.0.1", self.port), 1).close() or True, "the front")

    # programs

    def run(self, name: str, argv: list[str], **env: str) -> None:
        """setpriv: it ends with this program, however this one ends."""
        with open(self.dir / f"{name}.log", "ab") as log:
            self.programs[name] = subprocess.Popen(["/usr/bin/setpriv", "--pdeathsig", "TERM", *argv], stdout=log,
                                                   stdin=subprocess.DEVNULL, stderr=log, cwd=self.dir,
                                                   env={**os.environ, "VPC_TEST": "1", **env})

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
                "pcs": {name: pc.about() for name, pc in self.pcs.items()}}

    def stop(self) -> None:
        for name in sorted(self.programs):                  # the agent (with its door) before its vpc-root
            self.end(name)
        self.telegram.close()
        shutil.rmtree(self.dir, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--web", type=Path)
    parser.add_argument("--fixtures", type=Path)
    options = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    with Stack(options.web, options.fixtures) as stack:
        print(json.dumps(stack.about()), flush=True)
        sys.stdin.read()


if __name__ == "__main__":
    main()

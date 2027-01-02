"""A PC of the test on this PC, without a machine: vpc-root (it only records what it would run) and the agent with its
door, as the e2e stack runs them, against the stand-ins."""
import asyncio
import json
import os
import socket
import ssl
import subprocess
import sys
import time
from pathlib import Path

import aiohttp

from vpc.tests.machines import standin, told, tree

REPO = Path(__file__).resolve().parents[4]


def ask(path: str, message: dict) -> dict:
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(30)
        conn.connect(path)
        conn.sendall(json.dumps(message).encode() + b"\n")
        with conn.makefile("rb") as answers:
            return json.loads(answers.readline())


class LocalPC:
    """`folder` has to have a short path: a socket path holds 107 bytes."""

    def __init__(self, s: standin.Standins, folder: Path):
        self.s, self.dir, self.programs = s, folder, []
        self.who, self.root_socket = s.who, str(folder / "root.sock")
        self.ctl = str(folder / "agent" / "ctl.sock")

    def write(self) -> None:
        for name in ("agent", "root", "web", "fixtures", "tmux", "config"):
            (self.dir / name).mkdir()
        (self.dir / "web" / "index.html").write_text("<title>test</title>")
        (self.dir / "clock").write_text("0")
        host, who = self.who["host"], self.who
        (self.dir / "web" / "config.json").write_text(json.dumps(told.page_config(who["pc"], host, "test")))
        both = {"pc": who["pc"], "host": host, "shared": False, "origins": [f"https://{host}"],
                "clock": str(self.dir / "clock"), "root_socket": self.root_socket,
                "fixtures": str(self.dir / "fixtures")}
        (self.dir / "root.json").write_text(json.dumps(both | {
            "state_dir": str(self.dir / "root"), "user": "tester", "uid": os.getuid(), "owner_ids": [who["owner"]],
            "bot_ids": [int(who["token"].split(":")[0])], "exec": "record", "switches": {},
            "bot_api": f"https://localhost:{self.s.forwards[standin.TELEGRAM]}"}))
        (self.dir / "bot.env").write_text(f"TELEGRAM_BOT_TOKEN={who['token']}\n")
        (self.dir / "agent.json").write_text(json.dumps(both | {
            "state_dir": str(self.dir / "agent"), "web_root": str(self.dir / "web"), "projects_roots": [str(self.dir)],
            "front": {"addr": f"127.0.0.1:{self.s.front.port}", "cert_sha256": who["cert_sha256"],
                      "key": who["front_key"]},
            "acme": {"email": "", "directory": f"https://127.0.0.1:{self.s.acme.port}/directory"},
            "door_bin": str(tree.door()), "screen_cmd": [sys.executable, str(REPO / "vpc/tests/e2e/fake_screen.py")],
            "env": {"GSETTINGS_BACKEND": "keyfile", "XDG_CONFIG_HOME": str(self.dir / "config")}}))

    def start(self, name: str, argv: list[str], **env: str) -> None:
        with open(self.dir / f"{name}.log", "ab") as log:
            self.programs.append(subprocess.Popen(
                ["/usr/bin/setpriv", "--pdeathsig", "TERM", *argv], stdout=log, stderr=log, cwd=self.dir,
                stdin=subprocess.DEVNULL, env={**os.environ, "VPC_TEST": "1", "SSL_CERT_FILE": str(self.s.ca), **env}))

    def admin(self, cmd: str, **more):
        return ask(self.root_socket, {"id": 1, "op": "admin", "cmd": cmd, **more})["data"]

    async def until(self, ready, what: str, seconds: float = 40):
        end, why = time.monotonic() + seconds, None
        while time.monotonic() < end:
            try:
                if found := await ready():
                    return found
            except (OSError, ValueError, KeyError, aiohttp.ClientError, ssl.SSLError) as error:
                why = error
            await asyncio.sleep(0.1)
        logs = "".join(f"\n--- {p.name}\n{p.read_text()[-3000:]}"
                       for p in [*self.dir.glob("*.log"), *self.s.out.glob("*.log")])
        raise AssertionError(f"{what} did not come ({why!r}){logs}")

    async def __aenter__(self):
        self.write()
        self.start("root", ["/usr/bin/python3", "-I", "-B", str(REPO / "vpc/root/main.py")],
                   VPC_ROOT_CONFIG=str(self.dir / "root.json"))

        async def root_up():
            return await asyncio.to_thread(self.admin, "status")
        await self.until(root_up, "vpc-root")
        self.start("agent", [sys.executable, "-B", str(REPO / "vpc/agent/main.py")],
                   VPC_AGENT_CONFIG=str(self.dir / "agent.json"), TMUX_TMPDIR=str(self.dir / "tmux"),
                   VPC_FAKE_SCREEN=str(self.dir / "screen.jsonl"))
        return self

    async def __aexit__(self, *_):
        for program in reversed(self.programs):
            program.terminate()
        for program in self.programs:
            try:
                await asyncio.to_thread(program.wait, 25)
            except subprocess.TimeoutExpired:
                program.kill()
                program.wait()

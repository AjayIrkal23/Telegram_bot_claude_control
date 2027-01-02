"""One PC of the stack: its folder, its settings in test mode, its vpc-root and vpc-agent, and how to talk to them."""
import json
import os
import secrets
import shutil
import socket
import sys
import time
from pathlib import Path

import lists
from fake_telegram import BOT, OWNER

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PAGES = {"index.html": "<title>browser door</title>", "tg/index.html": "<title>Telegram door</title>"}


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
    def __init__(self, stack, entry: dict, entries: list[dict] | None = None):
        """entries: the list it knows at its start, the stack's unless told (a PC that joins later knows only itself)."""
        self.stack, self.name, self.host, self.shared = stack, entry["name"], entry["host"], entry["shared"]
        self.list = entries or stack.list
        self.dir = stack.dir / self.name                    # short: a socket path holds 107 bytes
        self.key = secrets.token_hex(32)
        self.origins = lists.origins(self.list, self.name)
        self.root_socket, self.ctl_socket = str(self.dir / "root.sock"), str(self.dir / "agent" / "ctl.sock")
        self.system_bus: str | None = None      # the agent's system bus, when a test gives it one with a BlueZ on it

    def write(self) -> None:
        """The settings of contracts 2, each with its keys for the test mode."""
        stack, fixtures = self.stack, self.dir / "fixtures"
        for folder in ("agent", "root", "web/tg", "tmux", "fixtures"):
            (self.dir / folder).mkdir(parents=True, exist_ok=True)
        if stack.fixtures and (stack.fixtures / self.name).is_dir():
            shutil.copytree(stack.fixtures / self.name, fixtures, dirs_exist_ok=True)
        if stack.web:
            shutil.copytree(stack.web, self.dir / "web", dirs_exist_ok=True)
            own = self.dir / "web/manifests" / f"{self.name}.webmanifest"          # what the installer puts there
            if own.is_file():
                shutil.copyfile(own, self.dir / "web/manifest.webmanifest")
        else:
            for name, text in PAGES.items():
                (self.dir / "web" / name).write_text(text)
        build = json.loads((REPO / "vpc/changes.json").read_text())[0]["build"]     # another one is a new version
        self._json("web/config.json", {"pc": self.name, "build": build, "bot": "testbot", "caa": False,
                                       "pcs": lists.page(self.list, self.name)})
        self.write_list({})
        both = {"pc": self.name, "host": self.host, "shared": self.shared, "origins": self.origins,
                "clock": str(stack.clock), "root_socket": self.root_socket, "fixtures": str(fixtures)}
        self._json("root.json", {
            **both, "state_dir": str(self.dir / "root"), "user": "tester", "uid": os.getuid(), "owner_ids": [OWNER],
            "bot_ids": [BOT], "exec": "record", "bot_api": stack.telegram.url, "tg_public_key": stack.telegram.public,
            "push_api": stack.push.url, "switches": {"screen_view_first": self.shared, "screen_notice": self.shared}})
        (self.dir / "bot.env").write_text(f"TELEGRAM_BOT_TOKEN={BOT}:e2e-token\n")
        (self.dir / "root/home/.config/claude-rc-bot").mkdir(parents=True, exist_ok=True)   # where the bot's own copy lies
        self._json("agent.json", {
            **both, "state_dir": str(self.dir / "agent"), "web_root": str(self.dir / "web"),
            "projects_roots": [str(self.dir)], "pcs": str(self.dir / "pcs.json"), "release_dir": str(self.dir / "release"),
            "front": {"addr": f"127.0.0.1:{stack.port}", "cert_sha256": stack.cert_sha256, "key": self.key},
            "acme": {"email": "", "directory": "http://127.0.0.1:1/directory"},
            "door_bin": str(stack.dir / "bin/vpcdoor"),
            "door_args": ["--test-cert", str(stack.dir / f"pc-{self.name}.pem"), "--test-key", str(stack.dir / "pc.key")],
            "screen_cmd": [sys.executable, str(HERE / "fake_screen.py")],
            # The fake screen's log goes here, not to the agent's process: what runs on the desktop gets the desktop's environment.
            "env": {"GSETTINGS_BACKEND": "keyfile", "XDG_CONFIG_HOME": str(self.dir / "config"),
                    "VPC_FAKE_SCREEN": str(self.dir / "screen.jsonl")}})

    def write_list(self, root_pubs: dict[str, str]) -> None:
        """Its /etc/vpc/pcs.json: vpc-root finds it beside root.json, the agent's settings name it."""
        self._json("pcs.json", lists.etc(self.list, self.name, root_pubs))

    def join(self, root_pubs: dict[str, str]) -> None:
        """As after a joining, for a PC that is switched off: vpc-root has the others in its list and writes the files
        of /etc/vpc from it at its start, and door and agent serve the page and the manifest that it writes."""
        self._json("root/peers.json", lists.seed(self.list, self.name, root_pubs, time.time()))
        (self.dir / "root/peers.json").chmod(0o600)      # one that others can write to is set aside as broken
        shutil.copyfile(self.dir / "web/config.json", self.dir / "page.json")     # it keeps the bot's name from it
        settings = json.loads((self.dir / "agent.json").read_text())
        self._json("agent.json", {**settings, "page": str(self.dir / "page.json"),
                                  "manifest": str(self.dir / "manifest.webmanifest")})
        server = {"domain": "docketrun.in", "addr": "pc.docketrun.in:443", "join": "0" * 64,  # what an invitation brings
                  "cert_sha256": self.stack.cert_sha256}
        self._json("root.json", {**json.loads((self.dir / "root.json").read_text()), "server": server})

    def _json(self, name: str, data: dict) -> None:
        (self.dir / name).write_text(json.dumps(data))

    def start_root(self) -> None:
        self.stack.run(f"{self.name}-root", ["/usr/bin/python3", "-I", "-B", str(REPO / "vpc/root/main.py")],
                       VPC_ROOT_CONFIG=str(self.dir / "root.json"))
        self.stack.wait(lambda: self.admin("status"), f"vpc-root of {self.name}")

    def start_agent(self) -> None:
        bus = {"DBUS_SYSTEM_BUS_ADDRESS": self.system_bus} if self.system_bus else {}
        self.stack.run(f"{self.name}-agent", [sys.executable, "-B", str(REPO / "vpc/agent/main.py")],
                       VPC_AGENT_CONFIG=str(self.dir / "agent.json"), TMUX_TMPDIR=str(self.dir / "tmux"), **bus)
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
        return {"host": self.host, "shared": self.shared, "dir": str(self.dir), "root_socket": self.root_socket,
                "ctl_socket": self.ctl_socket, "exec_log": str(self.dir / "root/exec.log"),
                "acts_log": str(self.dir / "agent/acts.log"), "screen_log": str(self.dir / "screen.jsonl"),
                "fixtures": str(self.dir / "fixtures")}

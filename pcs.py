"""The PCs that the bot controls, and the way to each: its own PC directly, the other one through ssh.

PCS (.env) names them in the same order on every PC, `mercy,girni=user@host:folder of this bot there`, with an address only where this PC can
reach the other one. PC_NAME says which of them this is. Without both the bot controls the one PC that it runs on.
"""
from __future__ import annotations

import asyncio
import json
import os
import platform
import shlex
from dataclasses import dataclass

import agent

# one connection is kept for a minute and shared, so that a tap does not wait for a new login; a dead one is noticed after 6 s
SSH = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=4", "-o", "ServerAliveInterval=3", "-o", "ServerAliveCountMax=2",
       "-o", "ControlMaster=auto", "-o", "ControlPersist=60", "-o", "ControlPath=~/.ssh/claude-rc-%C"]


class Offline(Exception):
    def __init__(self, name: str):
        super().__init__(f"{name} does not answer. /start shows which PCs are online.")


@dataclass(frozen=True)
class Pc:
    index: int      # its place in PCS, the same on every PC: buttons carry it
    name: str
    here: bool      # the PC that this bot runs on
    ssh: str = ""   # user@host of another PC, empty when this one cannot reach it
    folder: str = ""  # where this bot lies there, below the home folder

    async def call(self, op: str, wait: float = 20, **args):
        """The result of agent.OPS[op] on this PC. Raises Offline, or RuntimeError with the error of the action."""
        if self.here:
            return await agent.OPS[op](**args)
        out = await self.shell(f"cd {shlex.quote(self.folder)} && exec .venv/bin/python agent.py", wait, json.dumps({"op": op, "args": args}))
        try:
            answer = json.loads(out.splitlines()[-1])
        except (IndexError, ValueError):
            raise RuntimeError(f"{self.name} gave no usable answer: {out[-300:]!r}") from None
        if "error" in answer:
            raise RuntimeError(answer["error"])
        return answer["ok"]

    async def shell(self, command: str, wait: float, text: str = "") -> str:
        """Runs `command` there and returns what it prints. Raises Offline when nobody answers within `wait` seconds."""
        if not self.ssh:
            raise Offline(self.name)
        p = await asyncio.create_subprocess_exec(*SSH, self.ssh, command, stdin=asyncio.subprocess.PIPE,
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            out, err = await asyncio.wait_for(p.communicate(text.encode()), wait)
        except asyncio.TimeoutError:
            raise Offline(self.name) from None
        finally:
            if p.returncode is None:
                p.kill()
        if p.returncode == 255:  # ssh itself failed: switched off, no network, refused
            raise Offline(self.name)
        if p.returncode:
            raise RuntimeError(f"{self.name}: {err.decode(errors='replace').strip()[-300:] or f'exit {p.returncode}'}")
        return out.decode(errors="replace")


def read_pcs(listed: str, me: str) -> list[Pc]:
    found = []
    for i, part in enumerate(p for p in listed.split(",") if p.strip()):
        name, _, address = part.strip().partition("=")
        ssh, _, folder = address.partition(":")
        found.append(Pc(i, name, name == me, ssh, folder))
    if found and not any(pc.here for pc in found):
        raise SystemExit(f"PC_NAME={me!r} is not one of PCS={listed!r}")
    return found or [Pc(0, me or platform.node(), True)]


PCS = read_pcs(os.environ.get("PCS", ""), os.environ.get("PC_NAME", ""))

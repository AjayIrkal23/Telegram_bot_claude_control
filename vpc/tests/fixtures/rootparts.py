"""What several test files of the root core share: a verb that records or changes, the socket, a browser that asks."""

import asyncio
import json
import os

import pytest

from vpc.common.protocol import VpcError
from vpc.root import guard, undo
from vpc.root.clock import Clock
from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import b64u  # noqa: F401


def phone_seal(phone, **plain):
    phone.sealed = phone.seal(**plain)
    return phone.sealed


DEVICE = {
    "argv": ["busctl", "--json=short", "call", *undo.NM, "GetDeviceByIpIface"],
    "out": '{"type":"o","data":["/nm/Devices/3"]}',
}


POINT = {
    "argv": ["busctl", "--json=short", "call", *undo.NM, "CheckpointCreate"],
    "out": '{"type":"o","data":["/nm/Checkpoint/1"]}',
}


UNDO = {"run": [["nmcli", "radio", "wifi", "on"]]}


def install_change(it, kind="rev", fail: str = "", keep=None, prepare=None, devices=("wlan0",), seconds=60):
    """A verb that makes a change, as P3 writes them."""
    it.made = []

    async def verb(rctx, args, secret):
        async def apply():
            it.made.append("applied")
            if fail:
                raise VpcError("failed", fail)
            await rctx.run(["nmcli", "radio", "wifi", "off"])

        return {"change": await rctx.guard(kind, "Wi-Fi off", seconds, devices, prepare, apply, UNDO, keep=keep)}

    it.core.areas.verbs["net.wifi.radio"] = verb


def states(it) -> list[str]:
    return [event["state"] for event in it.events if event["event"] == "change"]


def commands(it) -> list[list[str]]:
    """Without the look for a planned restart, which every new session brings."""
    return [argv for argv in it.argvs() if argv != guard.SCHEDULED]


async def changed(it, phone) -> dict:
    """Runs it, waits until it is made, and gives the change."""
    answer = (await phone.act("net.wifi.radio", {"on": False}))["change"]
    await it.settle(lambda: states(it)[-1:] == ["pending"])
    return answer


class Wire:
    """A connection to the socket, as the agent has one."""

    def __init__(self, lab_):
        self.lab, self.number, self.events = lab_, 0, []

    async def __aenter__(self):
        self.reader, self.writer = await asyncio.open_unix_connection(self.lab.settings["root_socket"], limit=8 << 20)
        return self

    async def __aexit__(self, *_):
        self.writer.close()

    async def line(self) -> dict:
        return json.loads(await asyncio.wait_for(self.reader.readline(), 10))

    async def ask(self, op: str, **given) -> dict:
        self.number += 1
        self.writer.write(json.dumps({"id": self.number, "op": op, **given}).encode() + b"\n")
        while (answer := await self.line()).get("id") != self.number or "event" in answer:
            self.events.append(answer)
        return answer


def record(it, act: str, answer=None) -> list:
    """Puts a verb in place that writes down what reaches it."""
    seen = []

    async def verb(rctx, args, secret):
        seen.append((args, secret))
        return answer

    it.core.areas.verbs[act] = verb
    return seen


@pytest.fixture
def clock(tmp_path):
    (tmp_path / "clock").write_text("0")
    made = Clock(str(tmp_path / "clock"))
    made.set = lambda seconds: (tmp_path / "clock").write_text(str(seconds))
    return made


class Asking:
    """A browser on its way in (contracts 5.3), on one connection."""

    def __init__(self, it, name: str = "new", system: str = "windows", own: bool = True, page: str = "mercy"):
        self.it, self.own = it, own
        self.phone = it.phone(name, tg=False, platform="browser", page=page)
        self.phone.addr, self.system, self.name = "198.51.100.9", system, name
        self.n_b = b64u(os.urandom(32))

    async def begin(self) -> "Asking":
        it = self.it
        self.nonce = (await it.op("nonce"))["nonce"]
        self.offer = await it.op(
            "web_begin",
            nonce=self.nonce,
            pub=it.browser("pub", name=self.name),
            **self.phone._who(),
            commit=it.browser("commit", name=self.name, host=it.host, n_b=self.n_b),
        )
        return self

    async def reveal(self, **change) -> dict:
        given = {
            "nonce": self.nonce,
            "req": self.offer["req"],
            "n_b": self.n_b,
            "browser": "chrome",
            "os": self.system,
            "own": self.own,
            **self.phone._who(),
        }
        return await self.it.op("web_reveal", **{**given, **change})

    async def ask(self) -> "Asking":
        self.wait = await (await self.begin()).reveal()
        return self

    @property
    def number(self) -> str:
        """As the browser's own code shows it."""
        return self.it.browser(
            "number",
            name=self.name,
            host=self.it.host,
            n_b=self.n_b,
            root_pub=self.offer["root_pub"],
            nonce_p=self.offer["nonce_p"],
        )


async def approve(phone, number: str, **seal):
    return await phone.act("vpc.web.approve", {"number": number}, seal=phone.seal(**(seal or {"pin": PIN})))


async def taken(it) -> None:
    """Telegram has the question: only from then on does it count when nobody answers it."""
    await it.settle(lambda: any(box["id"] for box in it.core.web._boxes.values()))

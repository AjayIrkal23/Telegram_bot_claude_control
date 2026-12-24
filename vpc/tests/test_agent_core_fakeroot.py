"""vpc-root for the agent's tests: it answers as contracts 8 say, and a test changes the answers. No tests in here."""
import asyncio
import hashlib
import json
import struct

from vpc.agent.context import VpcError
from vpc.common import registry


class FakeRoot:
    """answers[op]: data, a VpcError, or a function of the message. Everything that came stands in `calls`."""

    def __init__(self, path: str, clock):
        self.path, self.clock = path, clock
        self.calls: list[dict] = []
        self.answers: dict = {}
        self.acts: dict = {}            # act -> the data of `act`
        self.unlocked: dict[str, float] = {}
        self.devices = {"phone": {"id": "phone", "label": "Ajay's phone", "door": "tg", "phone": True},
                        "laptop": {"id": "laptop", "label": "Chrome on Linux", "door": "web", "phone": False}}
        self.replay: list[tuple[str, dict]] = []                # what `events` is answered with
        self.pin_set, self.off = True, False
        self.sids: dict[str, str] = {}
        self.streams: dict = {}         # op -> async (message, reader, writer), after the answer
        self._server, self._main, self._writers = None, None, set()

    async def start(self):
        self._server = await asyncio.start_unix_server(self._serve, self.path, limit=5 << 20)

    async def stop(self):
        self._server.close()
        for writer in list(self._writers):
            writer.close()
        await asyncio.sleep(0)

    def event(self, name: str, /, **fields):
        self._main.write(json.dumps({"event": name, **fields}).encode() + b"\n")

    def of(self, op: str) -> list[dict]:
        return [call for call in self.calls if call["op"] == op]

    def lines(self) -> list[dict]:
        """The audit lines."""
        return [{key: value for key, value in call.items() if key not in ("id", "op")} for call in self.of("log")]

    async def _serve(self, reader, writer):
        self._writers.add(writer)
        try:
            while line := await reader.readline():
                message = json.loads(line)
                self.calls.append(message)
                op = message["op"]
                if op == "events":
                    self._main = writer
                    for name, fields in self.replay:
                        self.event(name, **fields)
                asyncio.ensure_future(self._answer(message, reader, writer))
                if op in self.streams:
                    return
        except ConnectionError:
            pass

    async def _answer(self, message, reader, writer):
        op = message["op"]
        try:
            given = self.answers.get(op, getattr(self, f"op_{op}", None))
            if op == "act" and op not in self.answers:
                given = self.acts.get(json.loads(message["body"])["act"])
            data = given(message) if callable(given) else given
            if asyncio.iscoroutine(data):
                data = await data
            if isinstance(data, VpcError):
                raise data
            answer = {"id": message["id"], "ok": True, "data": data}
        except VpcError as error:
            answer = {"id": message["id"], "ok": False, "code": error.code, "msg": error.msg, "extra": error.extra}
        if not writer.is_closing():
            writer.write(json.dumps(answer).encode() + b"\n")
        if op in self.streams:
            await self.streams[op](message, reader, writer)
            writer.close()

    def op_hello(self, message):
        sha = hashlib.sha256(json.dumps(registry.load(), sort_keys=True).encode()).hexdigest()
        return {"pc": "mercy", "root_pub": "R", "pin_set": self.pin_set, "off": self.off,
                "switches": {"screen_view_first": False}, "registry_sha": sha}

    def op_nonce(self, message):
        return {"nonce": f"nonce{len(self.calls)}"}

    def op_auth(self, message):
        device = self.devices.get(message["device"])
        if device is None:
            raise VpcError("unknown_device", "This device is not connected with this PC.")
        sid = f"sid{len(self.calls)}"
        self.sids[sid] = message["device"]
        return {"sid": sid, "device": device, "unlocked_until": self.unlocked.get(message["device"]),
                "methods": ["pin"], "pin_set": self.pin_set, "root_pub": "R"}

    def op_check(self, message):
        device = self.sids[message["sid"]]
        until = self.unlocked.get(device)
        if until is not None and until < self.clock.now():
            until = None
        return {"unlocked": until is not None, "unlocked_until": until, "door": self.devices[device]["door"],
                "device": device}

    def op_unlock(self, message):
        self.unlocked[self.sids[message["sid"]]] = self.clock.now() + 900
        return {"unlocked_until": self.clock.now() + 900}

    def op_admin(self, message):
        return {"status": {"on": not self.off, "pin_set": True, "devices": 2, "browser_door": True},
                "devices": {"rows": [device | {"last_used": 1} for device in self.devices.values()],
                            "browser_door": True}}.get(message["cmd"], True)


def frame(kind: int, payload: bytes) -> bytes:
    return struct.pack(">BI", kind, len(payload)) + payload

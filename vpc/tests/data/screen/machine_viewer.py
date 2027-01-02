"""The screen socket as the page uses it, for the cases on the test machines: it opens a monitor, acknowledges its
pictures and hands out what comes. `delay` holds everything back in each direction, as the way over the server does."""
import asyncio
import json
import struct
import time

from aiohttp import WSMsgType

from vpc.tests.machines.cases.overview import act

HEAD = struct.Struct("<BBHII")                  # kind, flags, 0, seq, ms (contracts 14.1)
PAGE = ["avc1.42C028", "avc1.640028", "vp8", "jpeg"]        # what a browser of today says it can show


class Viewer:
    def __init__(self, ws, delay: float):
        self.ws, self.delay = ws, delay
        self.got: asyncio.Queue = asyncio.Queue()
        self.sending: set = set()
        self.reader = asyncio.ensure_future(self._read())

    @classmethod
    async def open(cls, world, monitor: str, delay: float = 0.0, **wants) -> "Viewer":
        args = {"monitor": monitor, "codecs": ["jpeg"], "maxw": 1920, "fps": 30, "kbit": 4000, "audio": False,
                "rtc": False} | wants
        ticket = (await act(world, "screen.open", args))["ticket"]
        ws = await world.d.http.ws_connect(world.d.url("/ws/screen"), headers={"Origin": world.d.origin},
                                           max_msg_size=0)
        await ws.send_json({"ticket": ticket})
        return cls(ws, delay)

    async def _read(self) -> None:
        async for message in self.ws:
            self.got.put_nowait((time.monotonic() + self.delay, message))
        self.got.put_nowait((time.monotonic() + self.delay, None))

    async def _send(self, text: str) -> None:
        await asyncio.sleep(self.delay)
        if not self.ws.closed:
            await self.ws.send_str(text)

    def send(self, **message) -> None:
        """In the order of the calls: every one waits the same `delay`."""
        task = asyncio.ensure_future(self._send(json.dumps(message, separators=(",", ":"), ensure_ascii=False)))
        self.sending.add(task)
        task.add_done_callback(self.sending.discard)

    async def next(self, seconds: float = 20) -> tuple:
        """("said", message) | ("frame", (flags, data)) | ("sound", data) | ("end", None)."""
        due, message = await asyncio.wait_for(self.got.get(), seconds)
        await asyncio.sleep(max(0.0, due - time.monotonic()))
        if message is None:
            return "end", None
        if message.type == WSMsgType.TEXT:
            return "said", json.loads(message.data)
        kind, flags, _, seq, _ = HEAD.unpack_from(message.data)
        if kind == 1:
            self.send(t="ack", seq=seq)
            return "frame", (flags, message.data[HEAD.size:])
        return "sound", message.data[HEAD.size:]

    async def wait(self, what: str, test=lambda found: True, seconds: float = 20):
        """The first of this kind that passes; a message of the PC is named by its `t`."""
        end = time.monotonic() + seconds
        heard = []
        while True:
            try:
                kind, found = await self.next(max(0.1, end - time.monotonic()))
            except asyncio.TimeoutError:
                raise AssertionError(f"no {what} within {seconds:.0f} s; came: {heard[-8:]}") from None
            name = found.get("t") if kind == "said" else kind
            heard.append(found if kind == "said" else name)
            if name == what and test(found):
                return found
            assert kind != "end", f"the stream ended before {what}: {heard[-8:]}"

    async def picture(self, seconds: float = 20) -> bytes:
        return (await self.wait("frame", seconds=seconds))[1]

    async def quiet(self, seconds: float = 1.0) -> bytes | None:
        """Takes what comes until no picture came for `seconds`; the last picture."""
        last, end = None, time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                kind, found = await self.next(max(0.05, end - time.monotonic()))
            except asyncio.TimeoutError:
                break
            if kind == "frame":
                last, end = found[1], time.monotonic() + seconds
            elif kind == "end":
                break
        return last

    async def close(self) -> None:
        for task in list(self.sending):
            task.cancel()
        self.reader.cancel()
        await self.ws.close()

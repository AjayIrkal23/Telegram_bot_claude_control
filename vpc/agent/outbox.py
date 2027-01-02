"""One browser socket: what comes in is metered before the device has proven itself, what goes out waits in a box that
cannot grow. A slow browser gets the newest figures instead of all of them; one that takes nothing is cut."""
import asyncio
import json

from aiohttp import WebSocketError, WSCloseCode, WSMsgType, web

from ..common.protocol import CLOSE_TOO_BIG

PING = 20                               # seconds
BEFORE = 8 * 1024                      # bytes of one message before the device has proven itself
AFTER = 4 * 1024 * 1024
MESSAGE = 8 * 1024 * 1024               # the longest message to the browser
FULL = 2 * MESSAGE                      # so much may wait for one browser


def dump(data) -> str:
    """JSON that a browser can read: no NaN, and a name that is no UTF-8 goes as an escape. ValueError otherwise."""
    return json.dumps(data, separators=(",", ":"), allow_nan=False)


def parse(text) -> dict | None:
    """The object in a message, or None for everything else that somebody may send."""
    try:
        found = json.loads(text)
    except (ValueError, RecursionError):            # the second: thousands of brackets
        return None
    return found if isinstance(found, dict) else None


class _Meter:
    """Stands before aiohttp's parser and counts raw bytes, because the parser itself would gather a whole long message
    first. `limit` None: everything passes."""

    def __init__(self, parser, queue):
        self.parser, self.queue, self.limit, self.count = parser, queue, BEFORE + 512, 0

    def feed_data(self, data):
        self.count += len(data)
        if self.limit and self.count > self.limit:
            self.queue.set_exception(WebSocketError(WSCloseCode.MESSAGE_TOO_BIG, "too much before the login"))
            return False, b""
        return self.parser.feed_data(data)

    def feed_eof(self):
        return self.parser.feed_eof()


class Socket(web.WebSocketResponse):
    """A WebSocket of the app: pinged, cut when no pong comes within half of that time, never compressed."""

    def __init__(self):
        super().__init__(heartbeat=PING, compress=False, max_msg_size=AFTER, timeout=3)
        self._meter: _Meter | None = None
        self.on_input = None            # called with each message; the sockets of terminal and screen use it
        self.silent = True              # it has not said anything yet
        self.proven, self.on_proven = False, None

    async def prepare(self, request):
        writer = await super().prepare(request)
        if self._meter is None:
            protocol = request.protocol
            protocol._payload_parser = self._meter = _Meter(protocol._payload_parser, self._reader)
        return writer

    def trusted(self) -> None:
        """It has proven who it is: it may say more, and holds no place of the strangers any more."""
        self._meter.limit, self.proven = None, True
        if self.on_proven:
            self.on_proven()

    async def receive(self, timeout=None):
        message = await super().receive(timeout)
        self._meter.count = 0
        if message.type in (WSMsgType.TEXT, WSMsgType.BINARY):
            self.silent = False
        if self.on_input:
            self.on_input(message)
        return message

    async def close(self, *, code=WSCloseCode.OK, message=b"", drain=True):
        code = CLOSE_TOO_BIG if code == WSCloseCode.MESSAGE_TOO_BIG else code
        return await super().close(code=code, message=message, drain=drain)

    def cut(self) -> None:
        """Without a word: whoever is there does not read."""
        if self._req is not None and self._req.transport is not None:
            self._req.transport.abort()


class Outbox:
    def __init__(self, ws: Socket, full: int = FULL):
        self.ws, self.full, self.size, self.ended = ws, full, 0, False
        self._items: dict = {}          # key -> (text, future or None), in the order in which they go out
        self._count = 0
        self._wake = asyncio.Event()
        self._empty = asyncio.Event()
        self._empty.set()

    def put(self, message: dict | str, key=None, sent: asyncio.Future | None = None) -> None:
        """With a key it takes the place of the one that still waits under that key."""
        if self.ended:
            if sent:
                sent.cancel()
            return
        text = message if isinstance(message, str) else dump(message)
        if key is None:
            self._count += 1
            key = self._count
        old = self._items.get(key)
        self.size += len(text) - (len(old[0]) if old else 0)
        self._items[key] = (text, sent)
        self._wake.set()
        self._empty.clear()
        if self.size > self.full:
            self.ws.cut()
            self.stop()

    async def deliver(self, text: str) -> None:
        """Returns when the socket has taken it, so that whoever produces waits for the browser."""
        sent = asyncio.get_running_loop().create_future()
        self.put(text, sent=sent)
        await sent

    def waits(self, key) -> bool:
        return key in self._items

    async def run(self) -> None:
        try:
            while True:
                await self._wake.wait()
                self._wake.clear()
                while self._items:
                    key = next(iter(self._items))
                    text, sent = self._items.pop(key)
                    self.size -= len(text)
                    await self.ws.send_str(text)
                    if sent and not sent.done():
                        sent.set_result(None)
                self._empty.set()
        except (ConnectionError, RuntimeError):         # the browser has gone; its handler ends by itself
            pass
        finally:
            self.stop()

    def stop(self) -> None:
        self.ended = True
        items, self._items, self.size = self._items, {}, 0
        for _, sent in items.values():
            if sent:
                sent.cancel()
        self._empty.set()

    async def flush(self, seconds: float = 2) -> None:
        try:
            await asyncio.wait_for(self._empty.wait(), seconds)
        except asyncio.TimeoutError:
            pass

"""The agent's side of vpc-root's socket (contracts 8): one connection that stays, with the events, and one more for
every root terminal and every root file that is carried."""
import asyncio
import json
import logging

from ..common.protocol import VpcError

log = logging.getLogger("vpc.agent")
LINE = 4 * 1024 * 1024 + 65536
SILENT = "The root service of this PC does not answer. Try again in a moment."


def _result(answer: dict):
    if answer.get("ok"):
        return answer.get("data")
    raise VpcError(str(answer.get("code") or "failed"), str(answer.get("msg") or "vpc-root said no."),
                   answer.get("extra") if isinstance(answer.get("extra"), dict) else None)


def _dump(message: dict) -> bytes:
    # as UTF-8, not as escapes: a long text in another script would be three times its size and no longer fit
    line = json.dumps(message, separators=(",", ":"), ensure_ascii=False).encode("utf-8", "surrogatepass") + b"\n"
    if len(line) > LINE:
        raise VpcError("bad_args", "That is too much for one message.")
    return line


async def within(seconds: float, answer: asyncio.Future, words: str = SILENT):
    """The answer that `send` gave. Not wait_for: up to Python 3.11 that hands it on one turn of the loop later, and
    _read gives one turn only."""
    def late() -> None:
        if not answer.done():
            answer.set_exception(VpcError("timeout", words))
    timer = asyncio.get_running_loop().call_later(seconds, late)
    try:
        return await answer
    finally:
        timer.cancel()


class RootClient:
    """on_event(event) gets every event; on_up(hello) is awaited after each connect; on_down() says that it is lost."""

    def __init__(self, path: str, on_event, on_up, on_down):
        self.path, self.on_event, self.on_up, self.on_down = path, on_event, on_up, on_down
        self.hello: dict = {}
        self._writer: asyncio.StreamWriter | None = None
        self._waiting: dict[int, asyncio.Future] = {}
        self._last = 0
        self.up = False
        self.first = asyncio.Event()                    # set when the first try has ended, well or not

    async def keep(self) -> None:
        """Runs as long as the agent: connects, reads, and connects again."""
        delay = 0.2
        while True:
            try:
                reader, self._writer = await asyncio.open_unix_connection(self.path, limit=LINE)
            except OSError:
                self._writer = None
            else:
                reading = asyncio.ensure_future(self._read(reader))
                try:
                    self.send("events")
                    self.hello = await self.call("hello")
                    self.up, delay = True, 0.2
                    await self.on_up(self.hello)
                    self.first.set()
                    await reading
                except VpcError as error:
                    log.error("vpc-root: %s", error.msg)
                except Exception:
                    log.exception("the connection to vpc-root ended")
                finally:
                    reading.cancel()
                    self._lost()
            self.first.set()
            await asyncio.sleep(delay)
            delay = min(delay * 2, 5)

    def _lost(self) -> None:
        was_up, self.up = self.up, False
        if self._writer:
            self._writer.close()
            self._writer = None
        waiting, self._waiting = self._waiting, {}
        for future in waiting.values():
            if not future.done():
                future.set_exception(VpcError("failed", SILENT))
                future.exception()                      # nobody may be waiting for it any more
        if was_up:
            self.on_down()

    async def _read(self, reader: asyncio.StreamReader) -> None:
        while line := await reader.readline():
            message = json.loads(line)
            if "event" in message:
                try:
                    self.on_event(message)
                except Exception:                       # one bad event must not cut the connection
                    log.exception("an event of vpc-root failed: %s", message.get("event"))
                continue
            future = self._waiting.pop(message.get("id"), None)
            if future and not future.done():
                try:
                    future.set_result(_result(message))
                except VpcError as error:
                    future.set_exception(error)
                    future.exception()
                # Who waited goes on before the next line is read. Otherwise a lock that came in the same piece would be
                # over before the login or the unlock before it has begun, and nothing would lock that session again.
                await asyncio.sleep(0)

    def send(self, op: str, **fields) -> asyncio.Future:
        """Written before it returns, so that signed actions reach vpc-root in the order in which they came."""
        future = asyncio.get_running_loop().create_future()
        if not self._writer or self._writer.is_closing():
            future.set_exception(VpcError("failed", SILENT))
            future.exception()
            return future
        self._last += 1
        self._writer.write(_dump({"id": self._last, "op": op, **fields}))
        self._waiting[self._last] = future
        return future

    async def call(self, op: str, timeout: float = 30, **fields):
        if not self._writer:                            # no connection that stays: tests/real, or vpc-root is away
            data, _, writer = await self.open(op, timeout=timeout, **fields)
            writer.close()
            return data
        return await within(timeout, self.send(op, **fields))

    async def open(self, op: str, timeout: float = 30, **fields):
        """A connection of its own for `op` -> (its answer, reader, writer): what follows the answer is the caller's."""
        try:
            reader, writer = await asyncio.wait_for(asyncio.open_unix_connection(self.path, limit=LINE), timeout)
        except (OSError, asyncio.TimeoutError):
            raise VpcError("failed", SILENT) from None
        try:
            writer.write(_dump({"id": 1, "op": op, **fields}))
            line = await asyncio.wait_for(reader.readline(), timeout)
            return _result(json.loads(line)), reader, writer
        except BaseException as error:
            writer.close()
            if isinstance(error, (OSError, ValueError, asyncio.TimeoutError)):
                raise VpcError("failed", SILENT) from None
            raise

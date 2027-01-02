"""One open link to another PC of his (contracts 27.4), after both sides have shown who they are: requests and
their answers, a ping every 10 s, closed after 25 s of silence."""
import asyncio

from aiohttp import WSMsgType

from ..common.protocol import VpcError
from . import peerwire


class Link:
    def __init__(self, links, host: str, ws, wire: peerwire.Wire):
        self.links, self.host, self.ws, self.wire = links, host, ws, wire
        self.waiting: dict[int, asyncio.Future] = {}
        self.last = 0
        self.closed = False

    async def send(self, body: dict) -> None:
        await self.ws.send_str(self.wire.seal(body))

    async def request(self, op: str, args: dict, timeout: float = 5):
        """What the other PC answers. An answer that comes after the time is thrown away."""
        self.last += 1
        number, answer = self.last, asyncio.get_running_loop().create_future()
        self.waiting[number] = answer
        try:
            await self.send({"id": number, "op": op, "args": args})
            body = await asyncio.wait_for(answer, timeout)
        except (asyncio.TimeoutError, ConnectionError, RuntimeError):
            raise VpcError("busy", f"{self.links.name(self.host)} does not answer.") from None
        finally:
            self.waiting.pop(number, None)
        if "ok" not in body:
            raise VpcError("failed", f"{self.links.name(self.host)} said no: {str(body.get('error'))[:40]}.")
        return body["ok"]

    def take(self, body: dict) -> None:
        if isinstance(body.get("op"), str):
            self.links.app.spawn(self._answer(body))
        else:
            number = body.get("id")
            answer = self.waiting.get(number) if type(number) is int else None
            if answer and not answer.done():
                answer.set_result(body)

    async def _answer(self, body: dict) -> None:
        args = body.get("args")
        try:
            answer = {"ok": await self.links.ops.answer(self.host, body["op"], args if isinstance(args, dict) else {})}
        except VpcError as error:
            answer = {"error": error.code}
        except Exception:
            self.links.app.log.exception("an answer to another PC failed")
            answer = {"error": "failed"}
        if not self.closed:
            try:
                await self.send({"id": body.get("id"), **answer})
            except (ConnectionError, RuntimeError, ValueError):
                pass

    async def _ping(self) -> None:
        while True:
            await asyncio.sleep(peerwire.PING)
            if self.links.app.off:          # "Turn off virtual PC" ends the link in both directions
                await self.close()
                return
            try:
                await self.ws.ping()
            except (ConnectionError, RuntimeError):
                return

    async def run(self) -> None:
        pinging = asyncio.ensure_future(self._ping())
        try:
            while not self.closed:
                message = await self.ws.receive(timeout=peerwire.SILENT)
                if message.type != WSMsgType.TEXT:
                    break
                self.take(self.wire.open(message.data))
        except (ValueError, ConnectionError, RuntimeError, asyncio.TimeoutError):
            pass
        finally:
            pinging.cancel()
            await self.close()

    async def close(self) -> None:
        self.closed = True
        for answer in self.waiting.values():
            if not answer.done():
                answer.set_exception(ConnectionError("closed"))
                answer.exception()
        try:
            await asyncio.wait_for(self.ws.close(), 3)
        except (ConnectionError, RuntimeError, asyncio.TimeoutError):
            pass

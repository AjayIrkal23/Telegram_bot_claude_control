"""Connections that carry a root terminal or a root file (contracts 8, term_attach and stream): a ticket opens one,
once, for the session that asked, and the lock or the end of that session cuts it."""
import asyncio
import os

from vpc.common.protocol import VpcError, b64u

MAX = 200


async def send_pieces(writer: asyncio.StreamWriter, work) -> None:
    """work(write) runs in a thread and makes the bytes. Each piece goes out behind its length (4 bytes, big-endian),
    and a length of 0 ends them only when work has ended well: whatever breaks off before has no end."""
    loop = asyncio.get_running_loop()

    async def send(data: bytes) -> None:
        writer.write(len(data).to_bytes(4, "big") + data)
        await writer.drain()                    # raises once the connection was cut, which also ends the thread

    def write(data: bytes) -> None:
        if data:                                # an empty piece would be the end
            asyncio.run_coroutine_threadsafe(send(bytes(data)), loop).result()
    await loop.run_in_executor(None, work, write)
    await send(b"")


class Tickets:
    def __init__(self, core):
        self.core, self.clock = core, core.clock
        self._tickets: dict[str, tuple[str, str, dict, float]] = {}     # token -> (sid, stream, args, end)
        self._open: dict[str, list] = {}                                # sid -> [(task, transport)]

    def issue(self, sid: str, stream: str, args: dict, seconds: float) -> str:
        if stream not in self.core.areas.streams:
            raise ValueError("no such stream")
        while len(self._tickets) >= MAX:
            del self._tickets[next(iter(self._tickets))]
        token = b64u(os.urandom(24))
        self._tickets[token] = (sid, stream, args, self.clock.now() + seconds)
        return token

    def take(self, sid: str, token: str) -> tuple:
        """(session, name of the stream, its arguments), once."""
        session = self.core.sessions.get(sid)
        self.core.sessions.need(session.device)
        owner, stream, args, end = self._tickets.pop(token, ("", "", {}, 0))
        if owner != sid or end <= self.clock.now():
            raise VpcError("not_found", "That took too long. Open it again.")
        return session, stream, args

    def hold(self, sid: str, task: asyncio.Task, transport) -> None:
        """This connection runs from now on, until close(sid)."""
        self._open.setdefault(sid, []).append((task, transport))
        task.add_done_callback(lambda _: self._let_go(sid, task))

    def _let_go(self, sid: str, task: asyncio.Task) -> None:
        left = [held for held in self._open.pop(sid, []) if held[0] is not task]
        if left:
            self._open[sid] = left

    def close(self, sid: str) -> None:
        for task, transport in self._open.pop(sid, []):
            transport.abort()
            task.cancel()

    def clear(self) -> None:
        self._tickets.clear()

    def sweep(self) -> None:
        now = self.clock.now()
        self._tickets = {token: ticket for token, ticket in self._tickets.items() if ticket[3] > now}

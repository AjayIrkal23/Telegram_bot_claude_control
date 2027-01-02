"""Connections that carry a root terminal or a root file (contracts 8, term_attach and stream): a ticket opens one,
once, for the session that asked, and the lock or the end of that session cuts it."""
import asyncio
import os
from concurrent.futures import ThreadPoolExecutor, wait

from vpc.common.protocol import VpcError, b64u

MAX = 200
# A zip holds its thread for as long as the other side reads: not one of those that run the commands of vpc-root
_ZIPS = ThreadPoolExecutor(max_workers=8, thread_name_prefix="zip")


def from_thread(loop: asyncio.AbstractEventLoop, work):
    """Runs a coroutine on the loop for a thread, which waits for it, but never for a loop that has ended: Python ends
    only after its threads, and vpc-root would hang until systemd kills it."""
    going = asyncio.run_coroutine_threadsafe(work, loop)
    while not wait([going], 1).done:
        if loop.is_closed():
            raise ConnectionResetError("vpc-root is ending")
    return going.result()


async def send_pieces(writer: asyncio.StreamWriter, work) -> None:
    """work(write) runs in a thread and makes the bytes. Each piece goes out behind its length (4 bytes, big-endian),
    and a length of 0 ends them only when work has ended well: whatever breaks off before has no end."""
    loop = asyncio.get_running_loop()

    async def send(data: bytes) -> None:
        writer.write(len(data).to_bytes(4, "big") + data)
        await writer.drain()                    # raises once the connection was cut, which also ends the thread

    def write(data: bytes) -> None:
        if data:                                # an empty piece would be the end
            from_thread(loop, send(bytes(data)))
    await loop.run_in_executor(_ZIPS, work, write)
    await send(b"")


OUTLIVES = "rfiles.upload"              # the one stream whose unused ticket an unlock which ran out leaves alone
RUNS_ON = (OUTLIVES, "rfiles.download")     # what runs already is left to finish (contracts 29: 8, 15)


class Tickets:
    def __init__(self, core):
        self.core, self.clock = core, core.clock
        self._tickets: dict[str, tuple[str, str, dict, float]] = {}     # token -> (sid, stream, args, end)
        self._open: dict[str, list] = {}                                # sid -> [(task, transport, stream)]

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
        # his own upload ticket that is still here has only seen unlocks that ran out: close() drops it for every other
        if self._tickets.get(token, ("", ""))[:2] != (sid, OUTLIVES):
            self.core.sessions.need(session.device)
        owner, stream, args, end = self._tickets.pop(token, ("", "", {}, 0))
        if owner != sid or end <= self.clock.now():
            raise VpcError("not_found", "That took too long. Open it again.")
        return session, stream, args

    def hold(self, sid: str, task: asyncio.Task, transport, stream: str = "") -> None:
        """This connection runs from now on, until close(sid)."""
        self._open.setdefault(sid, []).append((task, transport, stream))
        task.add_done_callback(lambda _: self._let_go(sid, task))

    def _let_go(self, sid: str, task: asyncio.Task) -> None:
        left = [held for held in self._open.pop(sid, []) if held[0] is not task]
        if left:
            self._open[sid] = left

    def close(self, sid: str, ran_out: bool = False) -> None:
        """A lock, or the end of the session. `ran_out`: nobody asked for it, so running transfers go on, and uploads may
        still begin: they only bring in files that he has chosen already (contracts 22.6)."""
        if not ran_out:
            self._tickets = {token: one for token, one in self._tickets.items() if one[:2] != (sid, OUTLIVES)}
        left = []
        for task, transport, stream in self._open.pop(sid, []):
            if ran_out and stream in RUNS_ON:
                left.append((task, transport, stream))
                continue
            transport.abort()
            task.cancel()
        if left:
            self._open[sid] = left

    def clear(self) -> None:
        self._tickets.clear()

    def sweep(self) -> None:
        now = self.clock.now()
        self._tickets = {token: ticket for token, ticket in self._tickets.items() if ticket[3] > now}

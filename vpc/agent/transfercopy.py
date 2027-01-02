"""Files from this PC to another PC of ours (contracts 22.6), as `GET /dl/<token>?to=<name>&up=<tokens>&copy=<number>`.

The page, unlocked on both, asks the other PC for one address per file and hands them over here; this PC sends the files
itself, also when the page is closed. What comes from outside is only the name of a PC of the list (vpc/common/pcs.py) and
the tokens; the address is put together here, so nobody can have the files sent to somewhere else."""

import asyncio
import os
import re
import ssl
from collections.abc import Mapping

import aiohttp
from aiohttp import web
from aiohttp.resolver import ThreadedResolver

from ..common import mask, pcs
from ..common.files.paths import shown
from ..common.protocol import VpcError
from .config import testing
from .transferpush import ANSWER, FOR_ALL, Failed, Push

TOKEN = re.compile(r"[A-Za-z0-9_-]{20,64}")
ID = re.compile(r"[0-9a-f]{12}")
MOST = 2000  # files of one copy
LANES, COPIES = 2, 4  # files at once; copies at once
IDLE = 120  # seconds in which the page hands nothing more over


def number(text: str, most: int) -> int:
    if not (text.isascii() and text.isdecimal() and len(text) <= 16 and int(text) <= most):
        raise VpcError("bad_args", "That is no number that fits.")
    return int(text)


class _Way(ThreadedResolver):
    """Every PC of ours is reached through the server; which one is meant says the name in the handshake."""

    def __init__(self, addr: str):
        super().__init__()
        self.server, _, port = addr.rpartition(":")
        self.port = int(port)

    async def resolve(self, host, port=0, family=0):
        return [{**one, "hostname": host} for one in await super().resolve(self.server, self.port, family)]


class _Others(Mapping):
    """name -> host of the other PCs of the list, as it stands now: one may join or leave while we run."""

    def __init__(self, me: str):
        self.me = me

    def _now(self) -> dict[str, str]:
        return {p.name: p.host for p in pcs.known(self.me) if p.host}

    def __getitem__(self, name):
        return self._now()[name]

    def __iter__(self):
        return iter(self._now())

    def __len__(self):
        return len(self._now())


class Copies:
    def __init__(self, app, book):
        self.app, self.book, self.others = app, book, _Others(app.pc)
        self.all: dict[str, Copy] = {}

    def session(self) -> aiohttp.ClientSession:
        """Checks the certificate, and takes no proxy from the environment."""
        ca, addr = (
            self.app.config.get("peer_ca") if testing() else None,
            (self.app.config.get("front") or {}).get("addr"),
        )
        connector = aiohttp.TCPConnector(
            ssl=ssl.create_default_context(cafile=ca), resolver=_Way(addr) if addr else None, limit=LANES
        )
        return aiohttp.ClientSession(
            connector=connector, timeout=aiohttp.ClientTimeout(total=None, connect=30, sock_read=ANSWER)
        )

    async def take(self, request, token) -> web.Response:
        """The files of the download `token`, which is used up by it, for the PC `to`."""
        query = request.query
        host, up = self.others.get(query.get("to", "")), query.get("up", "").split(".")
        if host is None:
            raise VpcError("refused", "Files go only to another PC of yours.")
        if not token.items or len(up) != len(token.items) or not all(TOKEN.fullmatch(one) for one in up):
            raise VpcError("bad_args", "There is one address for each file.")
        of, at, size = (
            number(query.get("of", ""), MOST),
            number(query.get("at", "0"), MOST),
            number(query.get("all", ""), 2**53),
        )
        if at + len(up) > of:
            raise VpcError("bad_args", "More files than were announced.")
        # the page chooses the number, so that it can ask again when an answer got lost, and no second copy begins
        id = query.get("copy", "")
        if not ID.fullmatch(id):
            raise VpcError("bad_args", "A copy needs its number.")
        copy = self.all.get(id)
        if copy and (copy.ctx.device, copy.to, copy.of) != (token.ctx.device, query["to"], of):
            raise VpcError("refused", "That is another copy.")
        if copy is None:
            if id in self.book.rows:
                raise VpcError("not_found", "That copy is over.")
            if len(self.all) >= COPIES:
                raise VpcError("busy", "Several copies are running already. Try again when one is over.")
            copy = self.all[id] = Copy(self, id, token, query["to"], host, of, size)
        copy.add(at, token.items, up)
        # everything inside `args`: vpc-root refuses a line that has more than contracts 16 name
        said = mask.args("files.download", {"items": token.items}) | {"to": copy.to, "files": len(up)}
        self.app.spawn(token.ctx.root.log("use", {"act": "files.download", "args": said}))
        return web.json_response({"id": copy.id})

    def end(self, device: str | None) -> None:
        for copy in list(self.all.values()):
            if device is None or copy.ctx.device == device:
                copy.stop()


class Copy:
    def __init__(self, copies: Copies, id: str, token, to: str, host: str, of: int, size: int):
        self.copies, self.app, self.book, self.id, self.ctx = copies, copies.app, copies.book, id, token.ctx
        self.to, self.host, self.of, self.size = to, host, of, size
        self.origin = f"https://{host}"  # the target's own page, which every PC accepts (contracts 22.6)
        self.waiting: asyncio.Queue = asyncio.Queue()
        self.seen: set[int] = set()
        self.over = 0  # a bit for each file that is there
        self.whole = 0  # bytes of those
        self.left: list[list] = []  # [number, code] of those that did not get there
        self.sent: dict[int, int] = {}  # bytes of those that are on their way
        first = token.items[0]
        self.row = self.book.begin(
            id,
            "down",
            os.path.basename(first),
            os.path.dirname(first),
            size,
            device=token.label,
            peer=to,
            files=of,
            files_done=0,
            over="0",
            left=[],
        )
        self.task = self.app.spawn(self._run())

    def add(self, at: int, items: list[str], up: list[str]) -> None:
        for n, (item, one) in enumerate(zip(items, up), at):
            if n not in self.seen:
                self.seen.add(n)
                self.waiting.put_nowait((n, item, one))
        if len(self.seen) == self.of:
            for _ in range(LANES):
                self.waiting.put_nowait(None)

    def stop(self, code: str | None = None) -> None:
        """code: why it failed, when it was not he who stopped it."""
        self._end("failed" if code else "cancelled", code)
        self.task.cancel()

    def _end(self, state: str, code: str | None = None) -> None:
        self.copies.all.pop(self.id, None)
        if self.row["state"] == "running":
            self.row.pop("now", None)
            self.book.end(self.row, state, code)

    async def _run(self) -> None:
        try:
            async with self.copies.session() as self.http:
                lanes = [asyncio.ensure_future(self._lane()) for _ in range(LANES)]
                try:
                    await asyncio.gather(*lanes)
                finally:
                    for lane in lanes:
                        lane.cancel()
                    await asyncio.wait(lanes)
            code = self.left[0][1] if self.left else "cut" if self.row["files_done"] < self.of else None
            self._end("failed" if code else "done", code)
        except Failed as failed:
            self._end("failed", str(failed))
        finally:
            self._end("failed", "cut")  # only when something ended it that is not named above

    async def _lane(self) -> None:
        while True:
            try:
                one = await asyncio.wait_for(self.waiting.get(), IDLE)
            except asyncio.TimeoutError:  # the page was closed before it had handed all of them over
                return
            if one is None or self.row["state"] != "running":  # stopped, also when the cancellation got lost (3.10)
                return
            n, path, token = one
            self.sent[n] = 0
            self.row["now"] = shown(os.path.basename(path))
            about = {"from": self.app.pc, "copy": self.id, "of": str(self.of), "all": str(self.size)}

            def tell(done: int, n: int = n) -> None:
                self.sent[n] = done
                self.book.move(self.row, self.whole + sum(self.sent.values()))

            try:
                size = await Push(self, path, f"https://{self.host}/up/{token}", about, tell).run()
                self.whole += size  # after the wait: the other lane counts too
                self.over |= 1 << n
                self.row.update(over=format(self.over, "x"), files_done=self.row["files_done"] + 1)
            except Failed as failed:
                if str(failed) in FOR_ALL:
                    raise
                self.left.append([n, str(failed)])
                self.row["left"] = self.left[:50]
            finally:
                del self.sent[n]
                self.book.move(self.row, self.whole + sum(self.sent.values()))

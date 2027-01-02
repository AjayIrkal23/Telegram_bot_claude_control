"""Files over HTTP (contracts 15, 22.1, 22.6): the addresses GET /dl/<token> and PUT /up/<token>, how long each is
good, and who can end what goes through them. What happens behind an address stands in transferdown.py and
transferup.py; an upload that comes again after its end, in transferagain.py; files that go to another PC of ours, in
transfercopy.py and there in transferarrive.py; what went through, in transferbook.py.

An upload stays good until its file is there, one plain file of a download until it is through (Range); a zip and the
files of root are good once."""

import asyncio
import os
import secrets
from dataclasses import dataclass, field
from typing import Any

from aiohttp import web

from ..common.files import Upload
from ..common.protocol import VpcError
from .dispatch import failure
from .env import in_thread
from .roottransfer import drop as drop_as_root
from .transferagain import Again
from .transferarrive import Arrivals
from .transferbook import BROKEN, OPEN, UPLOAD, Book, drop_part, id_of
from .transfercopy import Copies
from .transferdown import Down, covered, cut, headers
from .transferup import Up, leave, refusal

FRESH = {"dl": 60, "up": UPLOAD}  # seconds until the transfer has to begin
AT_ONCE, EACH = 8, 4  # transfers that run side by side; requests for one download
TOKENS = 8192  # the page asks for those of 3,000 files at once (queue/ahead.ts), and there are other devices
OVER = "This link is over. Ask for a new one in the app."


@dataclass(eq=False)
class Token:
    ctx: Any  # of the action that asked for it
    what: str  # dl or up, as in the path
    name: str = ""
    writer: Any = None
    size: int | None = None
    path: str | None = None  # the one plain file of a download
    items: list | None = None  # the files of a download, for another PC
    folder: str = ""  # where they lie, for the list
    file: tuple | None = None  # the arguments of Upload
    root: str | None = None  # vpc-root's token
    about: dict = field(default_factory=dict)  # name, folder, size and time of an upload as root, for the list
    id: str = field(default_factory=lambda: secrets.token_hex(6))  # its row in the book
    key: str = field(default_factory=lambda: secrets.token_urlsafe(24), init=False)  # in the address
    until: float = field(default=0, init=False)
    begun: bool = field(default=False, init=False)
    spans: list = field(default_factory=list, init=False)  # [from, to) of what has left, one for each request
    tail: bool = field(default=False, init=False)  # its last byte has left
    mark: str | None = field(default=None, init=False)  # which version of the file it began with
    row: dict | None = field(default=None, init=False)  # in the book
    copy: dict | None = field(default=None, init=False)  # of an upload from another PC
    counted: int = field(default=0, init=False)
    sending: int = field(default=0, init=False)  # answers of this download that are on their way

    @property
    def label(self) -> str | None:
        return self.ctx.session.device.get("label") if self.ctx.session else None

    @property
    def through(self) -> bool:
        """All of the one plain file has left, in however many parts."""
        return self.tail and covered(self.spans) >= self.size


class Transfers:
    def __init__(self, app):
        self.app = app
        self.book = Book(app.clock, os.path.join(app.state_dir, "transfers.json"), app.spawn)
        self.copies, self.sums = Copies(app, self.book), {}
        self.copied, self.again = Arrivals(self.book, self.copies.others), Again(app.clock)
        self._tokens: dict[str, Token] = {}
        self._running: dict[asyncio.Task, tuple[Token, web.Request]] = {}

    # addresses

    def _url(self, token: Token) -> str:
        if token.ctx.session and not token.ctx.unlocked:  # locked while the disk was asked: it would outlive that lock
            raise VpcError("locked", f"{self.app.pc} is locked.")
        now = self.app.clock.mono()
        self._tokens = {key: one for key, one in self._tokens.items() if one.until > now}
        while len(self._tokens) >= TOKENS:
            del self._tokens[next(iter(self._tokens))]  # of a page that was closed long ago
        token.until = now + FRESH[token.what]
        self._tokens[token.key] = token
        return f"/{token.what}/{token.key}"

    def download(self, ctx, name: str, writer, size: int | None = None) -> str:
        return self._url(Token(ctx, "dl", name=name, writer=writer, size=size))

    def offer(self, ctx, name: str, items: list[str], path: str | None = None, writer=None) -> dict:
        """A download of `items`: one plain file at `path`, or what `writer` makes of them."""
        token = Token(ctx, "dl", name=name, writer=writer, path=path, items=items, folder=os.path.dirname(items[0]))
        return {"url": self._url(token), "id": token.id}

    def download_as_root(self, ctx, name: str, token: str, items: list[str]) -> dict:
        one = Token(ctx, "dl", name=name, root=token, folder=os.path.dirname(items[0]) if items else "")
        return {"url": self._url(one), "id": one.id}

    def upload_as_root(self, ctx, token: str, args: dict) -> dict:
        about = {key: args[key] for key in ("dir", "name", "size", "mtime")}
        one = Token(ctx, "up", root=token, about=about, id=id_of(*about.values()))
        self.again.look(ctx.device, one.id)
        return {"url": self._url(one), "id": one.id}

    async def upload(self, ctx, dir: str, name: str, size: int, mtime: int, overwrite: bool) -> dict:
        file = (dir, name, size, mtime, overwrite)

        def look() -> tuple[int, str]:
            part = Upload(*file)  # checks name, folder and room; opened again when the body comes
            try:
                return part.offset, os.path.dirname(part.path)
            finally:
                leave(part)

        await self._stop_same(ctx.device, file)
        offset, folder = await in_thread(look)
        one = Token(ctx, "up", file=file, id=id_of(folder, name, size, mtime))
        self.again.look(ctx.device, one.id)
        return {"url": self._url(one), "offset": offset, "id": one.id}

    def saved(self, token: Token, size: int, sum: str | None, answer: dict) -> None:
        """Called the moment the file has its name: its address is over, whether the answer gets through or not."""
        self._tokens.pop(token.key, None)
        if sum:  # without one nobody could tell whether who asks again means the same file
            self.again.saved(token.key, token.ctx.device, size, sum, answer)

    async def _stop_same(self, device: str | None, file: tuple) -> None:
        """The app asks again because its connection broke; the old body may still seem to be on its way."""
        self._tokens = {key: one for key, one in self._tokens.items() if one.file != file or one.ctx.device != device}
        await self._cut(
            [task for task, (token, _) in self._running.items() if token.file == file and token.ctx.device == device]
        )

    async def _cut(self, tasks: list[asyncio.Task]) -> None:
        for task in tasks:
            cut(self._running[task][1])
        if tasks:
            await asyncio.wait(tasks, timeout=5)

    def end(self, device: str | None = None, running: bool = True) -> None:
        """Every lock ends the addresses of downloads of a device (None: of all). With `running` also those of uploads,
        and what is on its way is cut. The idle lock leaves these: they only bring in files that he has chosen."""
        self._tokens = {
            key: one
            for key, one in self._tokens.items()
            if (device and one.ctx.device != device) or (not running and one.what == "up")
        }
        if running:
            self.copies.end(device)
            self.again.end(device)
            for token, request in list(self._running.values()):
                if device is None or token.ctx.device == device:
                    cut(request)

    async def cancel(self, id: str, device: str | None = None, sid: str | None = None) -> None:
        """Stops it and deletes what has come so far. `device`: on which one he has tapped. The page of another one that
        is sending only sees a broken line, and would ask for a new address: it hears there that it was stopped."""
        row = self.book.rows.get(id)
        if not row or row["state"] not in OPEN:
            raise VpcError("not_found", "That is over already.")
        if id in self.copies.all:
            return self.copies.all[id].stop()
        parts = self.book.cancel(row)  # first, so that what ends now does not say that it waits
        if "peer" in row:
            self.copied.stopped.add(id)
        elif row.get("_device", device) != device:
            self.again.stop(row["_device"], id)
        self._tokens = {key: one for key, one in self._tokens.items() if one.row is not row and one.id != id}
        await self._cut([task for task, (token, _) in self._running.items() if token.row is row])
        await self._drop(parts)
        await drop_as_root(self.app, sid, row.get("as_root"))
        return None

    async def tidy(self) -> None:
        await self._drop(self.book.tidy())

    async def clear(self) -> None:
        await self._drop(self.book.clear())

    async def _drop(self, parts: list[str]) -> None:
        if parts:
            await in_thread(lambda: [drop_part(part) for part in parts])

    # HTTP

    def _good(self, what: str, key: str) -> Token | None:
        token = self._tokens.get(key)
        return token if token and token.what == what and token.until >= self.app.clock.mono() else None

    async def serve(self, request: web.Request) -> web.StreamResponse:
        what, key = request.path.strip("/").split("/", 1)
        token = self._good(what, key)
        mine = [task for task, (one, _) in self._running.items() if one is token]
        if token and what == "up" and mine:
            await self._cut(mine)  # a new try takes over from one that only seems to live
            token = self._good(what, key)  # meanwhile the file may be there, or everything locked
        if not token:
            said = self.again.answer(request, key) if what == "up" else None
            return web.json_response(said) if said else web.Response(status=404, text=OVER)
        if request.method == "HEAD":  # asked before the download by some clients: the token stays good
            return web.Response(headers=headers(token.name))
        if what == "dl" and "to" in request.query:
            return await self._hand_over(request, key, token)
        if what == "dl" and (len(mine) >= EACH or (token.through and "Range" not in request.headers)):
            return web.Response(status=404, text=OVER)
        if len(self._running) >= AT_ONCE:
            return refusal(VpcError("busy", "Too many transfers at once. Try again in a moment."))
        if token.root or (what == "dl" and not token.path):
            self._tokens.pop(key, None)
        token.begun = True
        task = self.app.spawn(self._work(request, key, token))
        self._running[task] = (token, request)
        task.add_done_callback(lambda ended: self._running.pop(ended, None))
        try:
            return await asyncio.shield(task)
        finally:  # also when the browser has gone
            task.cancel()

    async def _hand_over(self, request, key: str, token: Token) -> web.Response:
        self._tokens.pop(key, None)
        try:
            if token.begun:
                raise VpcError("refused", OVER)
            return await self.copies.take(request, token)
        except VpcError as error:
            return refusal(error)

    async def _work(self, request, key: str, token: Token) -> web.StreamResponse:
        token.until = float("inf")
        try:
            try:
                if token.what == "dl":
                    return await Down(self, request, token).run()
                token.copy = self.copied.about(request, token)
                return web.json_response(await Up(self, request, token).run())
            finally:
                if token.until and not token.sending:  # 0: the file is gone. Another part of it may still be loading
                    token.until = self.app.clock.mono() + (BROKEN if token.what == "dl" else UPLOAD)
        except Exception as error:
            known = failure(error, self.app.pc, "a transfer")
            if token.what == "up" and known.code != "busy" and known.extra.get("reason") != "sum":
                self._tokens.pop(key, None)  # it would be refused again
            return refusal(known)

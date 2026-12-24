"""Files over HTTP (contracts 15, 22.1, 22.6): the addresses GET /dl/<token> and PUT /up/<token>, how long each is
good, and who can end what goes through them. What happens behind an address stands in transferdown.py and
transferup.py; files that go to another PC of ours, in transfercopy.py and there in transferarrive.py; what went
through, in transferbook.py.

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
from .transferarrive import Arrivals
from .transferbook import BROKEN, OPEN, Book, drop_part, id_of
from .transfercopy import Copies
from .transferdown import Down, cut, headers
from .transferup import Up, refusal

FRESH = {"dl": 60, "up": 12 * 3600}  # seconds until the transfer has to begin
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
    id: str = field(default_factory=lambda: secrets.token_hex(6))
    until: float = field(default=0, init=False)
    begun: bool = field(default=False, init=False)
    through: bool = field(default=False, init=False)  # its last byte has left
    mark: str | None = field(default=None, init=False)  # which version of the file it began with
    row: dict | None = field(default=None, init=False)  # in the book
    copy: dict | None = field(default=None, init=False)  # of an upload from another PC
    counted: int = field(default=0, init=False)

    @property
    def label(self) -> str | None:
        return self.ctx.session.device.get("label") if self.ctx.session else None


class Transfers:
    def __init__(self, app):
        self.app = app
        self.book = Book(app.clock, os.path.join(app.state_dir, "transfers.json"), app.spawn)
        self.copies, self.sums = Copies(app, self.book), {}
        self.copied = Arrivals(self.book, self.copies.others)
        self._tokens: dict[str, Token] = {}
        self._running: dict[asyncio.Task, tuple[Token, web.Request]] = {}

    # addresses

    def _url(self, token: Token) -> str:
        now = self.app.clock.mono()
        self._tokens = {key: one for key, one in self._tokens.items() if one.until > now}
        while len(self._tokens) >= TOKENS:
            del self._tokens[next(iter(self._tokens))]  # of a page that was closed long ago
        token.until = now + FRESH[token.what]
        key = secrets.token_urlsafe(24)
        self._tokens[key] = token
        return f"/{token.what}/{key}"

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
        return {"url": self._url(Token(ctx, "up", root=token, about=about)), "id": id_of(*about.values())}

    async def upload(self, ctx, dir: str, name: str, size: int, mtime: int, overwrite: bool) -> dict:
        file = (dir, name, size, mtime, overwrite)

        def look() -> tuple[int, str]:
            part = Upload(*file)  # checks name, folder and room; opened again when the body comes
            try:
                if not part.offset:  # asking alone leaves nothing behind
                    os.unlink(part.part, dir_fd=part.folder)
                return part.offset, os.path.dirname(part.path)
            finally:
                part.close()

        await self._stop_same(ctx.device, file)
        offset, folder = await in_thread(look)
        return {"url": self._url(Token(ctx, "up", file=file)), "offset": offset, "id": id_of(folder, name, size, mtime)}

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
            for token, request in list(self._running.values()):
                if device is None or token.ctx.device == device:
                    cut(request)

    async def cancel(self, id: str) -> None:
        """Stops it and deletes what has come so far."""
        row = self.book.rows.get(id)
        if not row or row["state"] not in OPEN:
            raise VpcError("not_found", "That is over already.")
        if id in self.copies.all:
            return self.copies.all[id].stop()
        parts = self.book.cancel(row)  # first, so that what ends now does not say that it waits
        if "peer" in row:
            self.copied.stopped.add(id)
        self._tokens = {key: one for key, one in self._tokens.items() if one.row is not row}
        await self._cut([task for task, (token, _) in self._running.items() if token.row is row])
        await in_thread(lambda: [drop_part(part) for part in parts])
        return None

    async def tidy(self) -> None:
        parts = self.book.tidy()
        if parts:
            await in_thread(lambda: [drop_part(part) for part in parts])

    # HTTP

    async def serve(self, request: web.Request) -> web.StreamResponse:
        what, key = request.path.strip("/").split("/", 1)
        token = self._tokens.get(key)
        if not token or token.what != what or token.until < self.app.clock.mono():
            return web.Response(status=404, text=OVER)
        if request.method == "HEAD":  # asked before the download by some clients: the token stays good
            return web.Response(headers=headers(token.name))
        mine = [task for task, (one, _) in self._running.items() if one is token]
        if what == "dl" and "to" in request.query:
            return await self._hand_over(request, key, token)
        if what == "dl" and (len(mine) >= EACH or (token.through and "Range" not in request.headers)):
            return web.Response(status=404, text=OVER)
        if what == "up":
            await self._cut(mine)  # a new try takes over from one that only seems to live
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
        try:
            if token.what == "dl":
                token.until = float("inf")
                try:
                    return await Down(self, request, token).run()
                finally:
                    if token.until:  # 0: the file is gone
                        token.until = self.app.clock.mono() + BROKEN
            token.copy = self.copied.about(request)
            answer = await Up(self, request, token).run()
            if "saved" in answer:
                self._tokens.pop(key, None)
            return web.json_response(answer)
        except web.HTTPException:
            raise
        except Exception as error:
            known = failure(error, self.app.pc, "a transfer")
            if token.what == "up" and known.code != "busy" and known.extra.get("reason") != "sum":
                self._tokens.pop(key, None)  # it would be refused again
            return refusal(known)

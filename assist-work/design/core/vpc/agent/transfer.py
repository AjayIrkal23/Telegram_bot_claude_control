"""Files over HTTP (contracts 15): GET /dl/<token> and PUT /up/<token>. A token is good once; the ones for files of
root are carried to vpc-root's `stream`. Whoever stops reading or sending for a minute is cut, a part file stays."""
import asyncio
import secrets
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

from aiohttp import web

from ..common.files import Upload
from ..common.protocol import VpcError
from .dispatch import Dispatch, failure
from .env import finished, in_thread
from .roottransfer import receive, send_on

FRESH = {"dl": 60, "up": 3600}          # seconds until the transfer has to begin
STALL = 60                              # seconds without a byte
AT_ONCE = 8                             # transfers that run side by side
TOKENS = 256
PIECE = 64 * 1024


@dataclass
class _Token:
    ctx: Any                            # of the action that asked for it
    what: str                           # dl or up, as in the path
    name: str = ""
    writer: Any = None
    size: int | None = None
    file: tuple | None = None           # the arguments of Upload
    root: str | None = None             # vpc-root's token
    until: float = field(default=0, init=False)


class Transfers:
    def __init__(self, app):
        self.app = app
        self._tokens: dict[str, _Token] = {}
        self._running: dict[asyncio.Task, tuple[_Token, web.Request]] = {}

    # tokens

    def _url(self, token: _Token) -> str:
        now = self.app.clock.mono()
        self._tokens = {key: one for key, one in self._tokens.items() if one.until > now}
        if len(self._tokens) >= TOKENS:
            raise VpcError("busy", "Too many transfers are waiting.")
        token.until = now + FRESH[token.what]
        key = secrets.token_urlsafe(24)
        self._tokens[key] = token
        return f"/{token.what}/{key}"

    def download(self, ctx, name: str, writer, size: int | None = None) -> str:
        return self._url(_Token(ctx, "dl", name=name, writer=writer, size=size))

    def download_as_root(self, ctx, name: str, token: str) -> str:
        return self._url(_Token(ctx, "dl", name=name, root=token))

    def upload_as_root(self, ctx, token: str) -> str:
        return self._url(_Token(ctx, "up", root=token))

    async def upload(self, ctx, dir: str, name: str, size: int, mtime: int, overwrite: bool) -> dict:
        file = (dir, name, size, mtime, overwrite)

        def look() -> int:
            part = Upload(*file)                # checks name, folder and room; opened again when the body comes
            part.close()
            return part.offset
        await self._stop_same(ctx.device, file)
        offset = await in_thread(look)
        return {"url": self._url(_Token(ctx, "up", file=file)), "offset": offset}

    async def _stop_same(self, device: str | None, file: tuple) -> None:
        """The app asks again because its connection broke; the old body may still seem to be on its way."""
        old = [task for task, (token, _) in self._running.items() if token.file == file and token.ctx.device == device]
        for task in old:
            _cut(self._running[task][1])
        if old:
            await asyncio.wait(old, timeout=5)

    def end(self, device: str | None = None, running: bool = True) -> None:
        """Takes the unused tokens of a device (None: of all), and with `running` cuts what is on its way."""
        self._tokens = {key: one for key, one in self._tokens.items() if device and one.ctx.device != device}
        for token, request in list(self._running.values()):
            if running and (device is None or token.ctx.device == device):
                _cut(request)

    # HTTP

    async def serve(self, request: web.Request) -> web.StreamResponse:
        what, key = request.path.strip("/").split("/", 1)
        token = self._tokens.get(key)
        if not token or token.what != what or token.until < self.app.clock.mono():
            return web.Response(status=404, text="This link is over. Ask for a new one in the app.")
        if request.method == "HEAD":            # asked before the download by some clients: the token stays good
            return web.Response(headers=_headers(token.name))
        if len(self._running) >= AT_ONCE:
            return self._refusal(VpcError("busy", "Too many transfers at once. Try again in a moment."))
        del self._tokens[key]
        task = self.app.spawn(self._down(request, token) if what == "dl" else self._up(request, token))
        self._running[task] = (token, request)
        task.add_done_callback(lambda ended: self._running.pop(ended, None))
        try:
            return await asyncio.shield(task)
        finally:                                # also when the browser has gone
            task.cancel()

    def _refusal(self, error: BaseException) -> web.Response:
        known = failure(error, self.app.pc, "a transfer")
        return web.json_response({"ok": False, "code": known.code, "msg": known.msg, "extra": known.extra}, status=400)

    async def _down(self, request, token: _Token) -> web.StreamResponse:
        size, writer, name = token.size, token.writer, token.name
        if token.root:
            try:
                size, writer = await receive(self.app.root, token)
            except VpcError as error:
                return self._refusal(error)
            if size is None and not name.endswith(".zip"):
                name += ".zip"
        response = web.StreamResponse(headers=_headers(name))
        if size is not None:
            response.content_length = size
        await response.prepare(request)
        loop, state = asyncio.get_running_loop(), {"sent": 0, "over": False}

        async def put(data: bytes) -> None:
            for start in range(0, len(data), PIECE):
                piece = data[start:start + PIECE]
                await asyncio.wait_for(response.write(piece), STALL)
                state["sent"] += len(piece)

        def write(data: bytes):
            """In the event loop: to be awaited. In a thread: returns when the browser has taken it."""
            if state["over"]:
                raise ConnectionResetError("the download is over")
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                return asyncio.run_coroutine_threadsafe(put(data), loop).result()
            return put(data)

        try:
            await writer(write)
            if size is not None and state["sent"] != size:
                raise VpcError("failed", "The file changed while it was sent.")
            await response.write_eof()
        except Exception as error:              # a cut download must not look like a whole one
            if not isinstance(error, (ConnectionError, asyncio.TimeoutError)):
                failure(error, self.app.pc, "a download")
            _cut(request)
        finally:
            state["over"] = True
        return response

    async def _up(self, request, token: _Token) -> web.Response:
        try:
            given = request.headers.get("X-Offset", "")
            if not (given.isascii() and given.isdecimal() and len(given) <= 18):
                raise VpcError("bad_args", "X-Offset is missing.")
            if token.root:
                return web.json_response(await send_on(self.app.root, token, int(given), pieces(request)))
            answer = await self._save(request, token.file, int(given))
            if "saved" in answer:
                await token.ctx.root.log("use", Dispatch.detail(token.ctx))
            return web.json_response(answer)
        except (VpcError, OSError, ValueError) as error:
            return self._refusal(error)

    async def _save(self, request, file: tuple, offset: int) -> dict:
        opening = asyncio.ensure_future(asyncio.to_thread(Upload, *file))
        try:
            part = await finished(opening)
        except asyncio.CancelledError:
            if not opening.exception():
                opening.result().close()        # else its lock would stay
            raise
        try:
            if offset != part.offset:
                return {"offset": part.offset}
            async for data in pieces(request):
                await in_thread(part.write, data)
            return await in_thread(part.finish)
        finally:
            part.close()                        # what has come stays, and the next try goes on there


def _headers(name: str) -> dict:
    quoted = quote(name.encode("utf-8", "replace"), safe="")
    return {"Content-Disposition": f"attachment; filename*=UTF-8''{quoted}", "Cache-Control": "no-store",
            "Content-Type": "application/octet-stream"}


def _cut(request) -> None:
    """Ends the connection; its handler is cancelled by that, and a thread that waits for the browser wakes up."""
    if request.transport:
        request.transport.abort()


async def pieces(request):
    """The body as it comes. It simply ends when the browser is cut off or falls silent."""
    while True:
        try:
            data = await asyncio.wait_for(request.content.readany(), STALL)
        except (asyncio.TimeoutError, web.RequestPayloadError, ConnectionError):
            return
        if not data:
            return
        yield data

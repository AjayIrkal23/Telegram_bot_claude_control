"""The server of the speed test and the public address (speed.cloudflare.com), with the same answers, and the mirror of
the wheels for pip (PEP 503). Plain HTTP on 127.0.0.1; standin.py puts TLS in front."""
import hashlib
import html
import re
from pathlib import Path

from aiohttp import web

ADDRESS = "203.0.113.9"                 # of the documentation range: nobody has it
MOST = 100_000_000


def normal(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


class Web:
    def __init__(self, wheels: Path | None):
        self.wheels, self.port, self.runner = wheels, 0, None
        self.more: list[Path] = []                  # the wheels of another Python, for a second PC

    async def __aenter__(self) -> "Web":
        app = web.Application(client_max_size=MOST)
        app.router.add_get("/__down", self._down)
        app.router.add_post("/__up", self._up)
        app.router.add_get("/cdn-cgi/trace", self._trace)
        app.router.add_get("/simple/{name}/", self._index)
        app.router.add_get("/wheels/{file}", self._wheel)
        self.runner = web.AppRunner(app, access_log=None, shutdown_timeout=1)
        await self.runner.setup()
        await web.TCPSite(self.runner, "127.0.0.1", 0).start()
        self.port = self.runner.addresses[0][1]
        return self

    async def __aexit__(self, *_) -> None:
        await self.runner.cleanup()

    async def _down(self, request: web.Request) -> web.StreamResponse:
        try:
            size = min(max(int(request.query.get("bytes", "0")), 0), MOST)
        except ValueError:
            raise web.HTTPBadRequest() from None
        answer = web.StreamResponse(headers={"Content-Length": str(size), "cf-ray": "1-TST",
                                             "server-timing": "cfReqDur;dur=0.1"})
        await answer.prepare(request)
        zeros = bytes(1 << 16)
        while size > 0:
            await answer.write(zeros[:size])
            size -= len(zeros)
        return answer

    async def _up(self, request: web.Request) -> web.Response:
        async for _ in request.content.iter_chunked(1 << 16):
            pass
        return web.Response()

    async def _trace(self, _) -> web.Response:
        return web.Response(text=f"ip={ADDRESS}\nloc=IN\ncolo=TST\n")

    def _all(self) -> dict[str, Path]:
        folders = [one for one in (self.wheels, *self.more) if one]
        return {path.name: path for folder in folders for path in folder.glob("*.whl")}

    async def _index(self, request: web.Request) -> web.Response:
        name = normal(request.match_info["name"])
        found = [path for file, path in sorted(self._all().items()) if normal(file.split("-")[0]) == name]
        if not found:
            raise web.HTTPNotFound()
        links = "".join(
            f'<a href="/wheels/{html.escape(path.name)}#sha256={hashlib.sha256(path.read_bytes()).hexdigest()}">'
            f"{html.escape(path.name)}</a><br>" for path in found)
        return web.Response(text=f"<!doctype html><html><body>{links}</body></html>", content_type="text/html")

    async def _wheel(self, request: web.Request) -> web.StreamResponse:
        path = self._all().get(request.match_info["file"])      # a name that is listed, so nothing else is read
        if not path:
            raise web.HTTPNotFound()
        return web.FileResponse(path)

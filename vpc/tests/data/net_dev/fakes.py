"""What the tests of the network and devices areas stand on: a `ctx` that runs nothing it was not told about, a clock,
and a speed test server on 127.0.0.1. No test reaches a radio, a sound device, a printer or the internet."""
import asyncio
import types

from aiohttp import web
from vpc.agent import changes


class Clock:
    """`sleep` waits until a test lets it go."""

    def __init__(self, now: float = 1_800_000_000.0):
        self.at, self.slept, self.gate = now, [], asyncio.Event()

    def now(self):
        return self.at

    async def sleep(self, seconds):
        self.slept.append(seconds)
        await self.gate.wait()


class FakeCtx:
    """runs: [(beginning of the argv, out) or (beginning, rc, out, err)]. The longest beginning that fits is taken;
    a command that no test named fails the test."""

    def __init__(self, runs=(), env=None, state_dir="", screens=0, config=None, clock=None):
        self.runs, self.ran, self.inputs = list(runs), [], []
        self.sent, self.logged, self.guards = [], [], []
        self.screens, self.config, self.pc = screens, config or {}, "mercy"
        self._env = env if env is not None else {"XDG_RUNTIME_DIR": "/run/user/1000"}
        self.app = types.SimpleNamespace(state_dir=str(state_dir), spawn=asyncio.ensure_future, clock=clock or Clock())
        self.root = types.SimpleNamespace(log=self._log)

    async def run(self, argv, stdin=None, timeout=20, env=None):
        self.ran.append(list(argv))
        self.inputs.append(stdin)
        for beginning, *answer in sorted(self.runs, key=lambda row: -len(row[0])):
            if argv[:len(beginning)] == list(beginning):
                if len(answer) == 1:
                    return 0, answer[0], ""
                return tuple(answer)
        raise AssertionError(f"this command was not expected: {argv}")

    async def env(self):
        return dict(self._env)

    def emit(self, message):
        self.sent.append(message)

    def active(self, kind):
        return self.screens if kind == "screen" else 0

    async def guard(self, kind, what, seconds, save, apply, restore, keep=None):
        changes._name(restore)                      # the real core takes no other kind of function
        saved = save()
        await apply()
        self.guards.append({"kind": kind, "what": what, "seconds": seconds, "saved": saved, "restore": restore})
        return {"id": "c1", "kind": "rev", "what": what, "seconds": seconds, "net": False}

    async def _log(self, event, detail):
        self.logged.append((event, detail))

    def commands(self, *beginning):
        return [argv for argv in self.ran if argv[:len(beginning)] == list(beginning)]


class Desktop(FakeCtx):
    """A desktop whose gsettings keeps what it is given; with `deaf` it keeps nothing and, like the real one, says
    nothing about it."""

    def __init__(self, deaf=False, **more):
        super().__init__(**more)
        self.deaf, self.held = deaf, {("org.gnome.system.proxy", "mode"): "'none'"}

    async def run(self, argv, stdin=None, timeout=20, env=None):
        await asyncio.sleep(0)
        if argv[:2] == ["gsettings", "set"]:
            self.ran.append(list(argv))
            if not self.deaf:
                self.held[argv[2], argv[3]] = argv[4]
            return 0, "", ""
        assert argv == ["gsettings", "list-recursively", "org.gnome.system.proxy"], argv
        return 0, "".join(f"{schema} {key} {value}\n" for (schema, key), value in self.held.items()), ""


def net_folder(root, hardware: dict, virtual=()):
    """/sys/class/net of a PC: a hardware port has a `device` folder. hardware: {name: what its `speed` says}."""
    for name, speed in hardware.items():
        folder = root / name
        (folder / "device").mkdir(parents=True)
        (folder / "statistics").mkdir()
        (folder / "statistics" / "rx_bytes").write_text("1000\n")
        (folder / "statistics" / "tx_bytes").write_text("500\n")
        (folder / "speed").write_text(speed)
    for name in virtual:
        (root / name).mkdir()


class SpeedServer:
    """`__down`, `__up` and the trace of Cloudflare, small. `refuse`: 403 for every download; `busy`: that many 429."""

    def __init__(self):
        self.asked, self.sent_to_us, self.refuse, self.busy, self.agents = [], [], False, 0, set()
        self.first_takes, self.connections = 0.0, set()      # the set-up of a connection, as TLS costs on a real line
        self.retry_after, self.lost = "0.05", ()             # `lost`: the numbers of the delay probes never answered
        self.probed, self.downloads = 0, 0
        self.drop = ()                                       # the numbers of the downloads cut off half way
        self.piece, self.down_pause = 65536, 0.0             # a slow line: small pieces with a rest between them
        self.up_pause, self.up_dead = 0.0, False             # slow to take an upload, or never taking one
        self.up_limited = False                              # 429 for uploads, and the line cut before a body is read
        self.closing = asyncio.Event()

    async def __aenter__(self):
        app = web.Application()
        app.router.add_get("/__down", self._down)
        app.router.add_post("/__up", self._up)
        app.router.add_get("/cdn-cgi/trace", self._trace)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        self.base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
        return self

    async def __aexit__(self, *error):
        self.closing.set()
        await self.runner.cleanup()

    async def _down(self, request):
        self.agents.add(request.headers.get("User-Agent"))
        if (peer := request.transport.get_extra_info("peername")) not in self.connections:
            self.connections.add(peer)
            await asyncio.sleep(self.first_takes)
        size = int(request.query["bytes"])
        self.asked.append(size)
        if self.refuse:
            return web.Response(status=403)
        if self.busy and size:
            self.busy -= 1
            return web.Response(status=429, headers={"Retry-After": self.retry_after})
        if not size:
            self.probed += 1
            if self.probed in self.lost:
                request.transport.close()                       # the line drops the probe
                return web.Response()
        headers = {"Server-Timing": "cfL4;desc=x, cfRequestDuration;dur=1.5", "cf-ray": "8a1b2c-MAA"}
        answer = web.StreamResponse(headers=headers)
        answer.content_length = size
        await answer.prepare(request)
        self.downloads += bool(size)
        cut = size // 2 if size and self.downloads in self.drop else -1
        piece = bytes(self.piece)
        while size and not self.closing.is_set():
            part = piece[:min(size, len(piece))]
            await answer.write(part)
            size -= len(part)
            if size <= cut:
                request.transport.close()
                break
            await asyncio.sleep(self.down_pause)
        return answer

    async def _up(self, request):
        if self.up_dead:
            await self.closing.wait()
        if self.up_limited:
            if request.content_length:
                request.transport.abort()
            return web.Response(status=429, headers={"Retry-After": self.retry_after})
        got = 0
        async for piece in request.content.iter_chunked(65536):
            got += len(piece)
            if not self.closing.is_set():
                await asyncio.sleep(self.up_pause)
        self.sent_to_us.append((got, int(request.headers["Content-Length"])))
        return web.Response(text="ok")

    async def _trace(self, request):
        return web.Response(text="fl=1\nip=203.0.113.7\nloc=IN\ncolo=MAA\n")

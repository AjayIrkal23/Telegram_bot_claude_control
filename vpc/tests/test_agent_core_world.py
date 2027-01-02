"""The world of the agent's tests: the real agent on private sockets, a fake vpc-root, a browser. No tests in here."""
import asyncio
import json
import shutil
import tempfile
import types
from pathlib import Path
from unittest.mock import Mock

import aiohttp
from test_agent_core_fakeroot import FakeRoot

from vpc.agent.app import App
from vpc.agent.areas import Areas
from vpc.agent.areas import core as core_area
from vpc.agent.context import VpcError
from vpc.root import ops

ORIGIN = "https://pc.docketrun.in"
WAIT = 5


class Browser:
    """One /ws/rpc connection. `seen` keeps every message that has come."""

    def __init__(self, world, ws):
        self.world, self.ws, self.seen, self.number = world, ws, [], 0

    async def send(self, **message):
        await self.ws.send_str(json.dumps(message))

    async def until(self, fits, seconds: float = WAIT) -> dict:
        """The first message, old or new, that fits; it is taken out."""
        async def look():
            while True:
                for message in self.seen:
                    if fits(message):
                        self.seen.remove(message)
                        return message
                received = await self.ws.receive()
                if received.type != aiohttp.WSMsgType.TEXT:
                    # the code of the close message; ws.close_code is 1006 when the reply to it no longer got through
                    self.code = received.data if received.type == aiohttp.WSMsgType.CLOSE else self.ws.close_code
                    raise ConnectionError(f"closed with {self.code}")
                self.seen.append(json.loads(received.data))
        return await asyncio.wait_for(look(), seconds)

    async def kind(self, name: str, seconds: float = WAIT) -> dict:
        return await self.until(lambda message: message["t"] == name, seconds)

    async def ask(self, kind: str, seconds: float = WAIT, **fields) -> dict:
        self.number += 1
        number = self.number
        await self.send(t=kind, id=number, **fields)
        return await self.until(lambda m: m["t"] == "res" and m["id"] == number, seconds)

    async def req(self, act: str, **args) -> dict:
        return await self.ask("req", act=act, args=args)

    async def signed(self, act: str, **args) -> dict:
        return await self.ask("root", body=json.dumps({"act": act, "args": args}), sig="s")

    async def nothing(self, fits, seconds: float = 0.3):
        """Nothing that fits comes."""
        try:
            message = await self.until(fits, seconds)
        except asyncio.TimeoutError:
            return
        raise AssertionError(f"came: {message}")

    async def closed(self, seconds: float = WAIT) -> int:
        """Reads on until the socket ends -> its close code."""
        try:
            await self.until(lambda message: False, seconds)
        except ConnectionError:
            pass
        return self.code

    async def close(self):
        await self.ws.close()


class World:
    def __init__(self, areas: dict | None = None, core: bool = True, **config):
        self.dir = tempfile.mkdtemp(prefix="vpca")              # short: a socket path holds 107 bytes
        self.clock_file = Path(self.dir, "clock")
        self.clock_file.write_text("0")
        Path(self.dir, "config.json").write_text(json.dumps({"build": "test.1", "caa": True}))
        self.config = {"pc": "mercy", "host": "pc.docketrun.in", "shared": False, "origins": [ORIGIN],
                       "state_dir": self.dir, "clock": str(self.clock_file), "root_socket": f"{self.dir}/root.sock",
                       "web_root": self.dir, "path": f"{self.dir}/agent.json"} | config
        self.modules = ({"core": core_area} if core else {}) | {
            name: module if isinstance(module, types.ModuleType) else types.SimpleNamespace(**module)
            for name, module in (areas or {}).items()}
        self.door = "door_bin" in config
        self.app = self._app()
        self.root = FakeRoot(self.config["root_socket"], self.app.clock)
        self.root.answers["log"], self.refused = self._line, []
        self.http: aiohttp.ClientSession | None = None
        self.kept: list = []

    def _app(self) -> App:
        app = App(self.config, Areas(self.modules))
        app.clock.poll = 0.02
        if not self.door:
            app.door.start = lambda: None
        return app

    async def __aenter__(self):
        await self.root.start()
        await self.app.start()
        self.http = aiohttp.ClientSession(connector=aiohttp.UnixConnector(f"{self.dir}/agent.sock", limit=0))
        return self

    def _line(self, message: dict):
        """An audit line as vpc-root takes it: one that it would refuse fails the test."""
        try:
            return ops.log(Mock(), message.get("ev"), message.get("detail"), message.get("sid"))
        except VpcError as error:
            self.refused.append(message)
            return error

    async def __aexit__(self, failed=None, *_):
        await self.http.close()
        await self.app.stop()
        await self.root.stop()
        shutil.rmtree(self.dir, ignore_errors=True)
        assert failed or not self.refused, f"vpc-root would refuse these audit lines: {self.refused}"

    async def restart(self):
        """The agent ends without a chance to clean up, and starts again."""
        self.app.stopping = True
        for task in list(self.app._tasks):
            task.cancel()
        await self.app.server.stop()
        await self.app.ctl.stop()
        self.app = self._app()
        self.root.clock = self.app.clock
        await self.app.start()

    def later(self, seconds: float):
        """The test clock goes on."""
        self.clock_file.write_text(str(float(self.clock_file.read_text()) + seconds))

    async def socket(self, path: str = "/ws/rpc", addr: str = "203.0.113.9:5000", origin: str = ORIGIN, **options):
        ws = await self.http.ws_connect(f"http://agent{path}", headers={"Origin": origin, "X-Vpc-Addr": addr},
                                        **options)
        self.kept.append(ws)            # aiohttp closes a socket that nobody holds
        return ws

    async def visitor(self, **options) -> Browser:
        """Connected, greeted, not logged in."""
        browser = Browser(self, await self.socket(**options))
        browser.hello = await browser.kind("hello")
        return browser

    async def browser(self, device: str = "phone", unlocked: bool = False, **options) -> Browser:
        """Logged in."""
        if unlocked:
            self.root.unlocked[device] = self.app.clock.now() + 14400
        browser = await self.visitor(**options)
        await browser.send(t="auth", device=device, sig="s", platform="android")
        browser.ready = await browser.kind("ready")
        browser.session = self.app.sessions[browser.ready["sid"]]
        return browser


def in_world(**options):
    """@in_world(areas={…}) async def test_x(w): … runs with a World of its own."""
    def wrap(function):
        def test():
            async def run():
                async with World(**options) as world:
                    await function(world)
            asyncio.run(run())
        test.__name__, test.__doc__ = function.__name__, function.__doc__
        return test
    return wrap


async def eventually(fits, seconds: float = WAIT):
    """Waits until fits() is true, and says which it was that never came."""
    end = asyncio.get_running_loop().time() + seconds
    while not (value := fits()):
        if asyncio.get_running_loop().time() > end:
            raise AssertionError("it never came true")
        await asyncio.sleep(0.01)
    return value

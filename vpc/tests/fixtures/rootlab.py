"""A vpc-root in test mode inside the test, for the tests of the root core and of the root verbs:

    from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401

    @scenario
    async def test_restart(lab):
        async with lab() as it:                         # lab(shared=True) is a PC that others use too
            await it.verb("svc.system", {"unit": "cron.service", "op": "restart"})      # the verb alone
            assert it.argvs() == [["systemctl", "restart", "--", "cron.service"]]

lab(answers=[{"argv": [...], "rc": 0, "out": "..."}]) are the recorded answers of commands (contracts 2, exec.json).
`await it.ready()` is a paired phone with an unlocked session, `await phone.act(id, args, seal=phone.seal(pin=PIN))` a
signed action of it through every check of the core."""

import asyncio
import functools
import json
import os
import shutil
import tempfile
from pathlib import Path

import pytest

from vpc.common import registry
from vpc.common.protocol import VpcError, b64u, lp, unb64u
from vpc.root import main, ops
from vpc.root.auth import pin
from vpc.root.config import Config
from vpc.tests.fixtures.rootdevices import BOT, HOSTS, OWNER, PIN, TOKEN, Browser, Phone, Telegram  # noqa: F401

SHIPPED_N, pin.N = pin.N, 2**14  # new PINs of the tests: 30 ms a check instead of 250


class Lab:
    """`browser` and `telegram` may be shared between tests; whoever makes them closes them."""

    def __init__(
        self,
        folder: Path,
        shared: bool = False,
        switches: dict | None = None,
        answers: list | None = None,
        browser: Browser | None = None,
        telegram: Telegram | None = None,
        record: bool = True,
    ):
        self.folder, self.browser, self.telegram = Path(folder), browser, telegram
        self.pc = "girni" if shared else "mercy"
        self.host = HOSTS[self.pc]
        self.events: list[dict] = []
        origins = [f"https://{HOSTS['mercy']}", *([f"https://{HOSTS['girni']}"] if shared else [])]
        self.fixtures = self.folder / "fixtures"
        self.settings = {
            "pc": self.pc,
            "host": self.host,
            "shared": shared,
            "user": "tester",
            "uid": os.getuid(),
            "owner_ids": [OWNER],
            "bot_ids": [BOT],
            "origins": origins,
            "switches": switches or {},
            "state_dir": str(self.folder / "state"),
            "clock": str(self.folder / "clock"),
            "fixtures": str(self.fixtures),
            **({"exec": "record"} if record else {}),
            "root_socket": str(self.folder / "root.sock"),
            **(
                {"tg_public_key": telegram.public, "bot_api": f"http://127.0.0.1:{telegram.server.server_port}"}
                if telegram
                else {}
            ),
        }
        self.fixtures.mkdir(parents=True, exist_ok=True)
        (self.folder / "clock").write_text("0")
        (self.folder / "bot.env").write_text(f"TELEGRAM_BOT_TOKEN={TOKEN}\n")
        (self.folder / "root.json").write_text(json.dumps(self.settings))
        self.answer(answers or [])

    def answer(self, answers: list) -> None:
        (self.fixtures / "exec.json").write_text(json.dumps(answers))

    async def __aenter__(self) -> "Lab":
        self.core, self.server = await main.start(Config(self.settings, self.folder, True))
        self.core.emit = self.events.append
        while not self.core.changes.ready:
            await asyncio.sleep(0.01)
        return self

    async def __aexit__(self, *_) -> None:
        await self.server.close()
        for task in list(self.core._tasks):
            task.cancel()
        await asyncio.gather(*self.core._tasks, return_exceptions=True)

    async def again(self) -> "Lab":
        """vpc-root is started again; time has not stood still."""
        await self.__aexit__()
        self.events.clear()
        return await self.__aenter__()

    def pass_time(self, seconds: float) -> None:
        path = self.folder / "clock"
        path.write_text(str(float(path.read_text()) + seconds))

    async def settle(self, passed, seconds: float = 5) -> None:
        """Waits until passed() is true."""
        for _ in range(int(seconds / 0.02)):
            if passed():
                return
            await asyncio.sleep(0.02)
        raise AssertionError("it did not happen in time")

    async def op(self, op: str, root: bool = False, **given):
        """As the socket would answer it, without the socket."""
        work, clean = ops.find({"op": op, **given}, root)
        data = work(self.core, **clean)
        return await data if asyncio.iscoroutine(data) else data

    async def admin(self, cmd: str, root: bool = True, **given):
        return await self.op("admin", root, cmd=cmd, **given)

    def phone(self, name: str = "phone", tg: bool = True, platform: str = "android", page: str = "mercy") -> Phone:
        return Phone(self, name, tg, platform, page)

    async def ready(self, name: str = "phone", **more) -> Phone:
        """A paired device with an unlocked session, on a PC with a PIN. The message "The PIN was set." is left out, so
        that a test of other messages sees only its own."""
        if not self.core.pins.is_set:
            with pytest.MonkeyPatch.context() as patch:
                patch.setattr(self.core.notices, "pin_set", lambda change: None)
                await self.admin("pin", new_pin=PIN)
        phone = self.phone(name, **more)
        await phone.pair()
        await phone.auth()
        await phone.unlock()
        return phone

    async def verb(self, act: str, args: dict | None = None, secret: dict | None = None, **more):
        """Runs one verb with checked arguments and without a device, as after all checks of the core."""
        rctx = self.core.context(None, act, **more)
        return await self.core.areas.verbs[act](rctx, registry.validate(act, args), secret or {})

    def argvs(self) -> list[list[str]]:
        """The commands that were recorded so far."""
        path = self.folder / "state" / "exec.log"
        lines = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [line["argv"] for line in lines if "argv" in line]

    def audit(self, *events: str) -> list[dict]:
        """The lines of the audit log, the oldest first."""
        lines = [
            json.loads(line)
            for path in sorted((self.folder / "state" / "log").glob("audit-*.log"))
            for line in path.read_text().splitlines()
        ]
        return [line for line in lines if not events or line["ev"] in events]


async def refused(work, code: str) -> VpcError:
    """The error of an awaited call, which has to be of this code."""
    try:
        await work
    except VpcError as error:
        assert error.code == code, (error.code, error.msg)
        return error
    raise AssertionError(f"it was allowed; expected {code}")


def scenario(test):
    """An async test as a plain one; pytest still sees the fixtures it asks for."""

    @functools.wraps(test)
    def run(*args, **given):
        asyncio.run(asyncio.wait_for(test(*args, **given), 60))

    return run


@pytest.fixture(scope="session")
def browser():
    made = Browser()
    yield made
    made.close()


@pytest.fixture
def telegram():
    made = Telegram()
    yield made
    made.close()


@pytest.fixture
def lab(browser, telegram):
    """lab(**settings of Lab): each in a folder of its own, short, because a socket's path holds 107 bytes."""
    folders = []

    def make(**given) -> Lab:
        folders.append(tempfile.mkdtemp(prefix="vpcr"))
        return Lab(Path(folders[-1]), browser=browser, telegram=telegram, **given)

    yield make
    for folder in folders:
        shutil.rmtree(folder, ignore_errors=True)


__all__ = [
    "BOT",
    "Browser",
    "Lab",
    "OWNER",
    "PIN",
    "Phone",
    "SHIPPED_N",
    "TOKEN",
    "Telegram",
    "b64u",
    "browser",
    "lab",
    "lp",
    "refused",
    "scenario",
    "telegram",
    "unb64u",
]

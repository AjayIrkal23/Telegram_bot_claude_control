"""The areas of the agent, one module each (contracts 18). A broken or missing one costs its own actions and nothing
else; one that only holds data (settings_rows.py) needs none of the tables."""
import asyncio
import importlib
import logging
import pkgutil

from ..context import Stream, Topic
from ..outbox import dump

log = logging.getLogger("vpc.agent")
WAIT = 10                               # seconds for an area to set itself up or to end
CAPS_WAIT = 3


class Areas:
    def __init__(self, modules=None):
        """modules: {name: module} for a test; None loads every module of this folder."""
        self.modules = self._load() if modules is None else modules
        self.handlers: dict = {}
        self.topics: dict = {}
        self.sockets: dict = {}
        self._caps: dict[str, dict] = {}
        for name, module in self.modules.items():
            for table, attribute, fits in ((self.handlers, "HANDLERS", callable), (self.sockets, "SOCKETS", callable),
                                           (self.topics, "TOPICS", lambda t: isinstance(t, (Topic, Stream)))):
                found = getattr(module, attribute, None) or {}
                for key, value in found.items() if isinstance(found, dict) else ():
                    if key in table or not fits(value):
                        log.error("area %s: %s %r is there twice or is not what it should be", name, attribute, key)
                    else:
                        table[key] = value

    @staticmethod
    def _load() -> dict:
        found = {}
        for entry in pkgutil.iter_modules(__path__):
            try:
                found[entry.name] = importlib.import_module(f"{__name__}.{entry.name}")
            except (Exception, SystemExit):
                log.exception("the area %s does not load; the others go on without it", entry.name)
        return found

    async def _each(self, attribute: str, argument, seconds: float) -> dict:
        async def one(name, function):
            try:
                return name, await asyncio.wait_for(function(argument), seconds)
            except asyncio.TimeoutError:
                log.error("area %s: %s took longer than %s s", name, attribute, seconds)
            except Exception:
                log.exception("area %s: %s failed", name, attribute)
            return name, None
        there = [(name, getattr(module, attribute)) for name, module in self.modules.items()
                 if callable(getattr(module, attribute, None))]
        return dict(await asyncio.gather(*(one(*pair) for pair in there)))

    async def setup(self, app) -> None:
        await self._each("setup", app, WAIT)

    async def teardown(self, app) -> None:
        await self._each("teardown", app, WAIT)

    async def caps(self, ctx) -> dict:
        """An area that does not answer this time keeps what it said last: a PC that is busy has not lost its Wi-Fi."""
        for name, caps in (await self._each("caps", ctx, CAPS_WAIT)).items():
            if caps is None:
                continue
            try:
                dump(caps)                      # goes out with every login: one NaN in it would keep every device out
            except (TypeError, ValueError):
                caps = None
            if isinstance(caps, dict):
                self._caps[name] = caps
            else:
                log.error("area %s: caps is no dict that can be sent", name)
        return {key: value for name in self.modules for key, value in self._caps.get(name, {}).items()}

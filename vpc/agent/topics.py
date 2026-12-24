"""Topics (contracts 10.4). A topic is read while somebody watches it, once for all who watch the same, and not at all
while every one of them still has the last figures in front of him unread."""
import asyncio
import json
import time

from ..common import registry
from ..common.protocol import APP_NAME, VpcError
from .context import Ctx, Stream
from .dispatch import failure
from .outbox import MESSAGE, dump

READ_LIMIT = 30
MOST = 64                               # topics that one browser may watch


class Sub:
    def __init__(self, session, number: int, topic: str, args: dict):
        self.session, self.number, self.topic, self.args = session, number, topic, args
        self.level = registry.TOPICS[topic]
        self.feed: Feed | None = None
        self.key = ("ev", number)

    def event(self, text: str) -> None:
        self.session.out.put(self._event(text), key=self.key)

    async def deliver(self, data) -> None:
        await self.session.out.deliver(self._event(_text(data)))

    def _event(self, text: str) -> str:
        return f'{{"t":"ev","id":{self.number},"data":{text}}}'

    def fail(self, error: VpcError) -> None:
        self.session.refuse(self.number, error)


def _text(data) -> str:
    try:
        text = dump(data)
    except (TypeError, ValueError) as error:
        raise VpcError("failed", "This answer cannot be sent.") from error
    if len(text) > MESSAGE:
        raise VpcError("failed", "This answer is too long to send.")
    return text


class Feed:
    """One running topic with those who watch it."""

    def __init__(self, app, name: str, source, ctx: Ctx, args: dict):
        self.app, self.name, self.source, self.ctx, self.args = app, name, source, ctx, args
        self.subs: set[Sub] = set()
        self.last: str | None = None
        self.task = app.spawn(self._stream() if isinstance(source, Stream) else self._read())

    async def _read(self) -> None:
        told = None                     # the error that the browsers know already
        while True:
            began = time.monotonic()
            if any(not sub.session.out.waits(sub.key) for sub in self.subs):
                try:
                    data = await asyncio.wait_for(self.source.read(self.ctx, self.args), READ_LIMIT)
                    self.last, told = _text(data), None
                    for sub in self.subs:
                        sub.event(self.last)
                except asyncio.TimeoutError:
                    told = self._tell(VpcError("timeout", f"{self.app.pc} did not answer in time."), told)
                except Exception as error:
                    told = self._tell(error, told)
            if self.source.every is None:
                return
            await asyncio.sleep(max(0.0, began + self.source.every - time.monotonic()))

    async def _stream(self) -> None:
        sub, = self.subs
        try:
            await self.source.run(self.ctx, self.args, sub.deliver)
        except Exception as error:
            self._tell(error, None)

    def _tell(self, error: Exception, told):
        """The same error is said once, not at every try."""
        now = (type(error), str(error))
        if now != told:
            answer = failure(error, self.app.pc, f"topic {self.name}")
            for sub in self.subs:
                sub.fail(answer)
        return now


class Topics:
    def __init__(self, app):
        self.app = app
        self.feeds: dict = {}

    async def watch(self, session, number: int, name, args) -> None:
        if not isinstance(name, str) or name not in registry.TOPICS:
            raise VpcError("not_found", "There is no such topic.")
        if not isinstance(args, dict):
            raise VpcError("bad_args", "args must be an object")
        if number in session.subs or len(session.subs) >= MOST:
            raise VpcError("busy", "Too many topics are open.")
        source = self.app.dispatch.topic(name)
        if source is None:
            raise VpcError("not_supported", f"This part of {APP_NAME} does not run on {self.app.pc}.")
        sub = session.subs[number] = Sub(session, number, name, args)       # an `unsub` may come while we ask
        try:
            await session.allow(sub.level)
        except VpcError:
            session.subs.pop(number, None)
            raise
        if session.subs.get(number) is sub:
            session.answer(number, None)
            self._join(sub, source)

    def _join(self, sub: Sub, source) -> None:
        session = sub.session
        alone = isinstance(source, Stream) or source.every is None or not source.shared
        key = (sub.topic, json.dumps(sub.args, sort_keys=True), session.unlocked, sub if alone else None)
        feed = self.feeds.get(key)
        if feed is None:
            ctx = Ctx(self.app, session) if alone else Ctx(self.app, unlocked=session.unlocked)
            feed = self.feeds[key] = Feed(self.app, sub.topic, source, ctx, sub.args)
            feed.key = key
        elif feed.last is not None:
            sub.event(feed.last)
        feed.subs.add(sub)
        sub.feed = feed

    def leave(self, sub: Sub) -> None:
        sub.session.subs.pop(sub.number, None)
        self._out(sub)

    def _out(self, sub: Sub) -> None:
        feed, sub.feed = sub.feed, None
        if feed:
            feed.subs.discard(sub)
            if not feed.subs:
                self.feeds.pop(feed.key, None)
                feed.task.cancel()

    def unlock_changed(self, session) -> None:
        """Ends what needs the unlock, and gives the rest the figures that belong to the new state."""
        for sub in list(session.subs.values()):
            if not session.unlocked and session.needs_unlock(sub.level):
                self.leave(sub)
            elif sub.feed and not isinstance(sub.feed.source, Stream):
                source = sub.feed.source
                self._out(sub)
                self._join(sub, source)

    async def read_once(self, name: str):
        """One reading without anybody watching, for the chat."""
        source = self.app.dispatch.topic(name)
        if source is None or isinstance(source, Stream):
            raise VpcError("not_supported", f"{name} cannot be read here.")
        return await asyncio.wait_for(source.read(self.app.ctx, {}), READ_LIMIT)

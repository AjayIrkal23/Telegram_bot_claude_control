"""The clock and the line of `listensim.py`: a loop whose time jumps, and the bot of a PC whose calls take time and can fail. No tests in here."""
from __future__ import annotations

import asyncio
import collections
import random
from types import SimpleNamespace

from telegram import Update
from telegram.error import BadRequest, Conflict, Forbidden, InvalidToken, NetworkError

from fakehttp import Refuse

ERRORS = {400: BadRequest, 403: Forbidden, 409: Conflict}


class Loop(asyncio.SelectorEventLoop):
    """Time jumps to the next thing that is due."""

    def __init__(self):
        super().__init__()
        self.now, real = 0.0, self._selector.select
        self._selector.select = lambda timeout=None: (setattr(self, "now", self.now + (timeout or 0)), real(0))[1]

    def time(self) -> float:
        return self.now


def now() -> float:
    return asyncio.get_running_loop().time()


class Reader:
    """A connection whose far end never hangs up."""

    async def read(self, _count):
        await asyncio.get_running_loop().create_future()


class Bot:
    """The calls of the listener, with the time and the faults of a real line."""
    token, base_url, id, username = "123456789:" + "S" * 35, "http://sim", 4242, "fake_bot"

    def __init__(self, world, pc):
        self.world, self.pc = world, pc

    async def call(self, method: str, **args):
        await asyncio.sleep(random.uniform(.05, .3))
        if not self.pc.net:
            await asyncio.sleep(5)
            raise NetworkError("no line") from OSError()
        try:
            answer = await self.world.tg.answer(self.token, method, {k: v for k, v in args.items() if v is not None}, Reader())
        except Refuse as e:
            raise InvalidToken() if e.code == 401 else ERRORS[e.code](str(e)) from None
        await asyncio.sleep(random.uniform(.05, .3))
        if not self.pc.net:
            raise NetworkError("the answer was lost") from OSError()     # Telegram has done it
        return answer

    async def get_updates(self, offset=None, limit=100, timeout=0, **_):
        return [Update.de_json(u, None) for u in await self.call("getupdates", offset=offset, limit=limit, timeout=timeout)]

    async def get_webhook_info(self):
        return SimpleNamespace(**await self.call("getwebhookinfo"))

    async def get_my_commands(self, scope=None, language_code=""):
        rows = await self.call("getmycommands", scope={"type": "chat", "chat_id": scope.chat_id}, language_code=language_code)
        return [SimpleNamespace(**row) for row in rows]

    async def set_my_commands(self, commands, scope=None, language_code=""):
        await self.call("setmycommands", commands=[{"command": c.command, "description": c.description} for c in commands],
                        scope={"type": "chat", "chat_id": scope.chat_id}, language_code=language_code)

    async def send_message(self, chat, text, **_):
        return SimpleNamespace(**await self.call("sendmessage", chat_id=chat, text=text))

    async def answer_callback_query(self, query, text=None, **_):
        self.world.refused[int(query)].append((now(), self.pc.name, "old"))
        await self.call("answercallbackquery", callback_query_id=query, text=text)

    async def delete_message(self, chat, message):
        await self.call("deletemessage", chat_id=chat, message_id=message)


class App:
    """What the listener needs of an Application. A request takes a moment, and `world.done` says where it was carried out."""
    post_init = None

    def __init__(self, world, pc):
        self.world, self.pc, self.bot = world, pc, Bot(world, pc)
        self.bot_data, self.chat_data = {}, collections.defaultdict(dict)

    async def initialize(self): pass
    async def start(self): pass
    async def stop(self): pass
    async def shutdown(self): pass

    async def process_update(self, update):
        self.world.done[update.update_id].append((now(), self.pc.name))
        await asyncio.sleep(random.uniform(.1, 3))

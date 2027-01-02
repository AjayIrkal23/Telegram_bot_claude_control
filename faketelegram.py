"""A Telegram for tests: plain HTTP on 127.0.0.1 that treats two listeners as Telegram's own server does (tdlib/telegram-bot-api 10.5: one long
poll for a token, the newer one wins, the older one gets 409; updates stay until an offset confirms them; a look with timeout=0 disturbs nobody).

    async with FakeTelegram() as tg: ...base_url(f"{tg.url}/bot")...; tg.say("/start"); tg.tap("h")
    python faketelegram.py          starts it alone and prints its address; GET /control/state, POST /control/{tap,say,quiet,webhook,revoke}
"""
from __future__ import annotations

import asyncio
import functools
import time

from fakehttp import Refuse, serve

TAP, DAY, LONGEST = 150, 86400, 50
CONFLICT = "Conflict: terminated by other getUpdates request; make sure that only one bot instance is running"
WEBHOOK = "Conflict: can't use getUpdates method while webhook is active; use deleteWebhook to delete the webhook first"
BOT = {"id": 4242, "is_bot": True, "first_name": "Fake", "username": "fake_bot"}
TEXTS = {"name": "name", "description": "description", "shortdescription": "short_description"}     # setMy… and getMy…


class FakeTelegram:
    def __init__(self, port: int = 0):
        self.port, self.url, self.skew = port, "", 0.0
        self.queue: list[tuple] = []        # (id, lives until, update)
        self.next, self.message = 1000, 100
        self.poll = None                    # the one long poll that waits: (future, offset, limit)
        self.asked: list[tuple] = []        # (monotonic time, method, args) of every call
        self.sent: list[dict] = []          # the args of sendMessage, with "message_id"
        self.answered: list[dict] = []      # the args of answerCallbackQuery
        self.commands: dict[tuple, list] = {}
        self.menu: dict[int, dict] = {}
        self.profile: dict = {}
        self.started: set[int] = set()      # chats that have written to the bot: only these can be written to
        self.revoked: set[str] = set()
        self.hook, self.silent, self.lost = "", False, []
        self.bad: set[str] = set()          # methods that are answered with 400
        self.before, self.calm = (None, -9.0), 0.0
        self.writers: set = set()
        self.held: list = []
        self.files: dict[str, bytes] = {}   # file_id -> what getFile and the download hand out

    async def __aenter__(self):
        self.server = await asyncio.start_server(functools.partial(serve, self), "127.0.0.1", self.port)
        self.url = f"http://127.0.0.1:{self.server.sockets[0].getsockname()[1]}"
        return self

    async def __aexit__(self, *_):
        self.server.close()
        for writer in list(self.writers):
            writer.close()
        await asyncio.sleep(0)

    # --- what a test does ---

    def push(self, lives: float = DAY, **update) -> int:
        number, self.next = self.next, self.next + 1
        self.queue.append((number, time.monotonic() + lives, {"update_id": number, **update}))
        if self.poll and not self.poll[0].done():
            (future, offset, limit), self.poll = self.poll, None
            future.set_result(self._take(offset, limit))
        return number

    def _message(self, user: int, message_id: int, **more) -> dict:
        return {"message_id": message_id, "date": int(time.time() + self.skew), "chat": {"id": user, "type": "private"}, **more}

    def say(self, text: str, user: int = 1, date: int | None = None, **more) -> int:
        self.started.add(user)
        self.message += 1
        command = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}] if text.startswith("/") else []
        message = self._message(user, self.message, text=text, entities=command,
                                **{"from": {"id": user, "is_bot": False, "first_name": "Owner"}}, **more)
        return self.push(message=message | ({"date": date} if date else {}))

    def give(self, name: str, data: bytes, user: int = 1) -> int:
        """He sends a file into the chat."""
        self.started.add(user)
        self.message += 1
        ident = f"file{self.message}"
        self.files[ident] = data
        return self.push(message=self._message(user, self.message, **{"from": {"id": user, "is_bot": False, "first_name": "Owner"}},
                                               document={"file_id": ident, "file_unique_id": ident, "file_name": name, "file_size": len(data)}))

    def tap(self, data: str, message: int = 1, user: int = 1) -> int:
        self.started.add(user)
        return self.push(TAP, callback_query={"id": str(self.next), "chat_instance": "1", "data": data,
                                              "from": {"id": user, "is_bot": False, "first_name": "Owner"},
                                              "message": self._message(user, message, **{"from": BOT}, text="panel")})

    @property
    def listeners(self) -> int:
        return int(bool(self.poll and not self.poll[0].done()))

    def texts(self) -> list[str]:
        return [m["text"] for m in self.sent]

    def revoke(self, token: str) -> None:
        self.revoked.add(token)

    def webhook(self, url: str) -> None:
        self.hook = url
        if url and self.listeners:
            self.poll[0].set_result(WEBHOOK)

    def quiet(self, on: bool) -> None:
        """No answer at all. When it ends, the connections that waited are cut."""
        self.silent = on
        for writer in ([] if on else self.held):
            writer.close()
        self.held = self.held if on else []

    def swallow(self, method: str) -> None:
        self.lost.append(method.lower())

    def pending(self) -> int:
        return len(self._take(0, 10**6))

    def state(self) -> dict:
        return {"pending": [u for _, _, u in self.queue], "sent": self.sent, "listeners": self.listeners, "webhook": self.hook,
                "commands": [[*key, value] for key, value in self.commands.items()], "menu": self.menu}

    # --- what Telegram does ---

    def _take(self, offset: int, limit: int) -> list[dict]:
        now = time.monotonic()
        self.queue = [u for u in self.queue if u[1] >= now and (offset <= 0 or u[0] >= offset)]
        return [u[2] for u in self.queue[:limit]]

    async def _updates(self, reader, offset: int = 0, limit: int = 100, timeout: int = 0) -> list[dict]:
        if self.hook:
            raise Refuse(409, WEBHOOK)
        now, timeout = time.monotonic(), min(timeout, LONGEST)
        if offset == self.before[0] and timeout < 3 and now < self.before[1] + 3:
            timeout = 3
        if offset == self.before[0] and now < self.before[1] + 0.5:
            limit = 1
        self.before = (offset, now)
        if (found := self._take(offset, limit)) or not timeout:
            return found
        if self.listeners:
            self._conflict(self.poll[0])
        future = asyncio.get_running_loop().create_future()
        self.poll = (future, offset, limit)
        gone = asyncio.ensure_future(reader.read(1))       # the listener has hung up: it waits no longer
        try:
            await asyncio.wait({future, gone}, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
            # A newer call has taken its place: it gets the 409 (perhaps 3 s later), its own time no longer counts.
            if not gone.done() and not future.done() and (not self.poll or self.poll[0] is not future):
                await asyncio.wait({future, gone}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            gone.cancel()
            await asyncio.wait({gone})
            if self.poll and self.poll[0] is future and not future.done():
                self.poll = None
        if not future.done():
            return []
        if isinstance(future.result(), str):
            raise Refuse(409, future.result())
        return future.result()

    def _conflict(self, old) -> None:
        now = time.monotonic()
        if now >= self.calm:
            self.calm = now + 3
            old.set_result(CONFLICT)
        else:
            asyncio.get_running_loop().call_later(3, lambda: old.done() or old.set_result(CONFLICT))

    async def answer(self, token: str, method: str, args: dict, reader):
        self.asked.append((time.monotonic(), method, args))
        if token in self.revoked:
            raise Refuse(401, "Unauthorized")
        if method in self.bad:
            raise Refuse(400, "Bad Request: not supported")
        chat = int(args.get("chat_id") or (args.get("scope") or {}).get("chat_id") or 0)
        scope = f"chat:{chat}" if chat else (args.get("scope") or {}).get("type", "default")
        key = (scope, args.get("language_code", ""))
        if method == "getupdates":
            return await self._updates(reader, int(args.get("offset", 0)), int(args.get("limit", 100)), int(args.get("timeout", 0)))
        if method == "getwebhookinfo":
            return {"url": self.hook, "has_custom_certificate": False, "pending_update_count": self.pending()}
        if method in ("setwebhook", "deletewebhook"):
            self.hook = args.get("url", "")
        elif method == "getme":
            return BOT
        elif method == "getfile":
            if (ident := args.get("file_id")) not in self.files:
                raise Refuse(400, "Bad Request: invalid file_id")
            return {"file_id": ident, "file_unique_id": ident, "file_size": len(self.files[ident]), "file_path": f"documents/{ident}"}
        elif method in ("sendmessage", "editmessagetext"):
            if chat not in self.started:
                raise Refuse(403, "Forbidden: bot can't initiate conversation with a user")
            if method == "sendmessage":
                self.message += 1
                self.sent.append(args | {"message_id": self.message})
            return self._message(chat, int(args.get("message_id") or self.message), text=args.get("text", ""), **{"from": BOT})
        elif method == "answercallbackquery":
            self.answered.append(args)
        elif method == "setmycommands":
            self.commands[key] = args["commands"]
        elif method == "getmycommands":
            return self.commands.get(key, [])
        elif method == "deletemycommands":
            self.commands.pop(key, None)
        elif method == "setchatmenubutton":
            self.menu[chat] = args.get("menu_button")
        elif method == "getchatmenubutton":
            return self.menu.get(chat) or {"type": "default"}
        elif method[5:] in TEXTS:
            field = TEXTS[method[5:]]
            if method.startswith("get"):
                return {field: self.profile.get(field, "")}
            self.profile[field] = args.get(field, "")
        elif method == "setmyprofilephoto":
            files = [v for v in args.values() if isinstance(v, bytes)]
            if not files or not all(f.startswith(b"\xff\xd8\xff") for f in files):
                raise Refuse(400, "Bad Request: PHOTO_EXT_INVALID")
            self.profile["photo"] = files[0]
        return True

    def control(self, what: str, args: dict):
        if what == "tap":
            return self.tap(args["data"], int(args.get("message", 1)), int(args.get("user", 1)))
        if what == "say":
            return self.say(args["text"], int(args.get("user", 1)))
        if what == "quiet":
            self.quiet(str(args.get("on")) in ("1", "true", "True"))
        elif what == "webhook":
            self.webhook(args.get("url", ""))
        elif what == "revoke":
            self.revoke(args["token"])
        return self.state()

async def _alone():
    async with FakeTelegram() as tg:
        print(tg.url, flush=True)
        await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(_alone())

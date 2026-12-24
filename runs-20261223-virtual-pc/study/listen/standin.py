"""A stand-in for the Bot API that treats two listeners as Telegram's own server does (tdlib/telegram-bot-api 10.5, Client.cpp: process_get_updates_query,
do_get_updates, abort_long_poll, fail_query_conflict; taps wait 150 s, messages a day). Plain HTTP on 127.0.0.1, a free port, gone with the program."""
import asyncio, json, time
from urllib.parse import parse_qs, urlsplit

TAP, DAY, LONGEST = 150, 86400, 50


class Telegram:
    def __init__(self, delay=0.0):
        self.queue, self.next, self.wait, self.quiet, self.before, self.log, self.delay = [], 1000, None, 0.0, (None, -9.0), [], delay
        self.webhook = ""

    def push(self, **update):
        end = time.monotonic() + (TAP if "callback_query" in update else DAY)
        self.queue.append((self.next, end, {"update_id": self.next, **update})); self.next += 1
        if self.wait and not self.wait[0].done():
            future, offset, limit = self.wait; self.wait = None; future.set_result(self._take(offset, limit))
        return self.next - 1

    def _take(self, offset, limit):
        now = time.monotonic(); self.queue = [u for u in self.queue if u[1] >= now and (offset <= 0 or u[0] >= offset)]
        return [u[2] for u in self.queue[:limit]]

    async def get_updates(self, offset=0, limit=100, timeout=0):
        if self.webhook: return 409, "Conflict: can't use getUpdates method while webhook is active; use deleteWebhook to delete the webhook first"
        now = time.monotonic(); timeout = min(timeout, LONGEST)
        if offset == self.before[0] and timeout < 3 and now < self.before[1] + 3: timeout = 3
        if offset == self.before[0] and now < self.before[1] + 0.5: limit = 1
        self.before = (offset, now); found = self._take(offset, limit)
        if found or not timeout: return 200, found
        if self.wait and not self.wait[0].done(): self._conflict(self.wait[0])
        future = asyncio.get_running_loop().create_future(); self.wait = (future, offset, limit)
        try: answer = await asyncio.wait_for(asyncio.shield(future), timeout)
        except asyncio.TimeoutError: return 200, []
        return (409, answer) if isinstance(answer, str) else (200, answer)

    def _conflict(self, old):
        text, now = "Conflict: terminated by other getUpdates request; make sure that only one bot instance is running", time.monotonic()
        if now >= self.quiet: self.quiet = now + 3; old.set_result(text)
        else: asyncio.get_running_loop().call_later(3, lambda: old.done() or old.set_result(text))

    async def answer(self, method, args):
        if method == "getupdates": return await self.get_updates(int(args.get("offset", 0)), int(args.get("limit", 100)), int(args.get("timeout", 0)))
        if method == "getwebhookinfo": return 200, {"url": self.webhook, "has_custom_certificate": False, "pending_update_count": len(self._take(0, 10**6))}
        if method == "deletewebhook":
            self.webhook = ""
            if args.get("drop_pending_updates", "").lower() == "true": self.queue = []
            return 200, True
        if method == "getme": return 200, {"id": 1, "is_bot": True, "first_name": "Stand-in", "username": "standin_bot"}
        self.log.append((time.monotonic(), method, args)); return 200, True

    async def serve(self, reader, writer):
        try:
            while head := await reader.readuntil(b"\r\n\r\n"):
                line, *headers = head.decode().split("\r\n"); length = next((int(h.split(":")[1]) for h in headers if h.lower().startswith("content-length")), 0)
                body = (await reader.readexactly(length)).decode(); method = urlsplit(line.split()[1]).path.rsplit("/", 1)[-1].lower()
                args = json.loads(body) if body.startswith("{") else {k: v[0] for k, v in parse_qs(body).items()}
                await asyncio.sleep(self.delay); status, result = await self.answer(method, args); await asyncio.sleep(self.delay)
                text = json.dumps({"ok": True, "result": result} if status == 200 else {"ok": False, "error_code": status, "description": result}).encode()
                writer.write(f"HTTP/1.1 {status} x\r\nContent-Type: application/json\r\nContent-Length: {len(text)}\r\n\r\n".encode() + text); await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError): pass
        finally: writer.close()

    async def start(self):
        self.server = await asyncio.start_server(self.serve, "127.0.0.1", 0); return self.server.sockets[0].getsockname()[1]

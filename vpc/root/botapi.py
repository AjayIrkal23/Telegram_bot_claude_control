"""Requests to Telegram's Bot API with vpc-root's own copy of the token. The token stands in the address, so no error
text of a request is ever written anywhere: only the method and the status."""
import asyncio
import http.client
import json
from urllib.parse import urlsplit

from .audit import journal

WAITS = (5, 15, 60, 300, 900)


class BotApi:
    def __init__(self, config):
        self.config, self.waits = config, WAITS
        self.on = bool(config.token and config.bot_api)

    async def post(self, method: str, payload: dict) -> tuple[int, dict]:
        """One try -> (HTTP status, answer), status 0 when nobody answered."""
        return await asyncio.get_running_loop().run_in_executor(None, self._post, method, payload)

    async def deliver(self, method: str, payload: dict, over=lambda: False) -> int | None:
        """The id of the message, None when it could not be sent. over(): nobody needs it any more."""
        status = 0
        for wait in (*self.waits, None):
            if method != "deleteMessage" and over():
                return None
            status, answer = await self.post(method, payload)
            if status == 200:
                result = answer.get("result")
                return result.get("message_id") if isinstance(result, dict) else None
            if wait is None or 400 <= status < 429 or 429 < status < 500:
                break                           # refused: the same again would be refused again
            after = answer.get("parameters", {}).get("retry_after") if status == 429 else None
            await asyncio.sleep(min(after, 900) if type(after) is int else wait)
        journal(f"a message for the chat could not be sent: {method}, status {status}")
        return None

    def _post(self, method: str, payload: dict) -> tuple[int, dict]:
        """(HTTP status, answer); status 0 when nobody answered. Runs in a thread. No proxy, no redirect."""
        api = urlsplit(self.config.bot_api)
        kind = http.client.HTTPSConnection if api.scheme == "https" else http.client.HTTPConnection
        conn = kind(api.netloc, timeout=15)
        try:
            conn.request("POST", f"{api.path.rstrip('/')}/bot{self.config.token}/{method}", json.dumps(payload),
                         {"Content-Type": "application/json"})
            answer = conn.getresponse()
            data = json.loads(answer.read(1 << 20))
            return answer.status, data if isinstance(data, dict) else {}
        except (OSError, http.client.HTTPException, ValueError):
            return 0, {}
        finally:
            conn.close()

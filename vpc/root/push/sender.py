"""One request to a push service (contracts 19.4): HTTP/1.1, checked TLS, no proxy, no redirect. The journal gets the
status and Apple's one-word reason, never an address, a text or a key."""
import asyncio
import http.client
import json
import re
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple
from urllib.parse import urlsplit

from vpc.common.protocol import b64u, unb64u

from . import address, message
from .crypto import PushKey, encrypt

TOKEN_LIFE, TOKEN_USED = 12 * 3600, 11 * 3600           # Apple wants no new one within an hour
TOOK, GONE = (200, 201, 202), (404, 410)
AFTER_MAX = 3600


class Answer(NamedTuple):
    status: int = 0                     # 0: nobody answered
    reason: str = ""
    after: int = 0                      # Retry-After in seconds

    @property
    def again(self) -> bool:
        return self.status in (0, 429) or self.status >= 500


def post(endpoint: str, headers: dict, body: bytes, timeout: float) -> Answer:
    """Runs in a thread."""
    at = urlsplit(endpoint)
    kind = http.client.HTTPSConnection if at.scheme == "https" else http.client.HTTPConnection
    conn = kind(at.netloc, timeout=timeout)
    try:
        conn.request("POST", at.path + (f"?{at.query}" if at.query else ""), body, headers)
        answer = conn.getresponse()
        after = answer.getheader("Retry-After") or ""
        return Answer(answer.status, _reason(answer.read(1024)),
                      min(int(after), AFTER_MAX) if re.fullmatch(r"\d{1,9}", after, re.A) else 0)
    except (OSError, http.client.HTTPException, ValueError):
        return Answer()
    finally:
        conn.close()


def _reason(data: bytes) -> str:
    try:
        said = json.loads(data)["reason"]
    except (ValueError, KeyError, TypeError, RecursionError):
        return ""
    return said if isinstance(said, str) and re.fullmatch(r"[A-Za-z]{1,40}", said) else ""


class Sender:
    def __init__(self, core):
        self.core, self.config, self.clock = core, core.config, core.clock
        self._key: PushKey | None = None
        self._tokens: dict[str, tuple[float, str]] = {}         # origin of the service -> (made at, JWT)
        # Threads of their own: a network that hangs must never hold up a PIN or a command.
        self._pool = ThreadPoolExecutor(8, "push")

    @property
    def key(self) -> PushKey:
        """Made when it is first needed."""
        if not self._key:
            self._key = PushKey(self.core.store.path("push_key").with_suffix(".pem"))
        return self._key

    def _token(self, service: str) -> str:
        made, token = self._tokens.get(service, (0, ""))
        now = self.clock.now()
        if not token or now - made >= TOKEN_USED:
            token = self.key.token(service, self.config.origins[0], self.clock.wall() + TOKEN_LIFE)
            self._tokens[service] = (now, token)
        return token

    async def send(self, sub: dict, text: bytes, note: message.Note, silent: bool, seconds: float, still) -> Answer:
        """still(): whether this subscription is in force and its address one of the known (Subs.holds), asked at the
        last moment before anything leaves the PC."""
        endpoint = sub["endpoint"]
        service = address.origin(endpoint)
        headers = {
            "Authorization": f"vapid t={self._token(service)}, k={b64u(self.key.public)}",
            "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": str(note.ttl),
            "Urgency": "normal" if silent or note.kind == "forward" else "high",
            "Topic": message.topic(self.config.pc, note)}
        body = encrypt(text, unb64u(sub["p256dh"]), unb64u(sub["auth"]))

        def work() -> Answer:
            if not still():
                return Answer(GONE[0])
            return post(endpoint, headers, body, seconds)
        task = asyncio.get_running_loop().run_in_executor(self._pool, work)
        done, _ = await asyncio.wait({task}, timeout=seconds)
        if not done:
            task.cancel()                       # one that waits for a thread never starts; one that runs ends by itself
            return Answer()
        answer = task.result()
        if answer.status == 403:
            self._tokens.pop(service, None)
        return answer

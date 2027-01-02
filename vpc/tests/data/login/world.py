"""A browser of the web login on the stack of the end-to-end run (vpc/tests/e2e): the real front, door, vpc-agent and
vpc-root, each a program of its own. It speaks what the app speaks (contracts 5.3, 25); only the page is missing."""
import asyncio
import hashlib
import json
import os
import shutil
import ssl
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import aiohttp
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from vpc.common.protocol import b64u, lp, unb64u

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "e2e"))
from client import MERCY, RAW, Device, _Here  # noqa: E402
from onepc import ask  # noqa: E402
from stack import PIN, Stack  # noqa: E402

USER, PASSWORD, WRONG = "blue.heron-73", "nine kettles hum at dawn 42", "another long sentence 4711"
HOME, OTHER = "mercy", "girni"          # the stack's names: the PC with the password, and one that takes its passes
NEEDS_GO = pytest.mark.skipif(not shutil.which("go"), reason="the front and the door are built with Go")


def run(test) -> None:
    asyncio.run(asyncio.wait_for(test, 150))


@pytest.fixture
def world():
    """A stack of its own for each test, with a web login on the home PC."""
    with Stack() as stack:
        stack.pcs[HOME].admin("login_set", user=USER, password=PASSWORD)
        yield stack


async def admin(stack, pc: str, cmd: str, **more):
    return await asyncio.to_thread(stack.pcs[pc].admin, cmd, **more)


async def chat(stack, pc: str, cmd: str, **more):
    return await asyncio.to_thread(stack.pcs[pc].chat, cmd, **more)


async def told(stack, words: str, seconds: float = 8) -> list[dict]:
    """The messages of the chat with these words, once there is one."""
    for _ in range(int(seconds / 0.05)):
        if found := [m for m in stack.telegram.messages() if words in m.get("text", "")]:
            return found
        await asyncio.sleep(0.05)
    raise AssertionError(f"the chat never heard: {words}")


class Web(Device):
    """A browser: no Telegram, its own address of this machine. `same` is the same browser on one more socket."""

    def __init__(self, stack, pc: str = HOME, origin: str | None = None, addr: str = "127.0.0.1", same=None):
        super().__init__(stack, pc, tg=False, origin=origin or f"https://{stack.pcs[pc].host}")
        self.addr = addr
        if same:
            self.key, self.pub = same.key, same.pub
        self.device = hashlib.sha256(self.pub).hexdigest()[:16]

    async def __aenter__(self) -> "Web":
        trust = ssl.create_default_context(cafile=str(self.stack.dir / "pc.pem"))
        self.http = aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(ssl=trust, resolver=_Here(), local_addr=(self.addr, 0)))
        return self

    async def connect(self) -> None:
        self.seen = []                          # nothing of the socket before
        await super().connect()

    async def said(self, *kinds: str, seconds: float = 10) -> dict:
        async def look() -> dict:
            while True:
                for message in self.seen:
                    if message["t"] in kinds:
                        self.seen.remove(message)
                        return message
                got = await self.ws.receive()
                if got.type != aiohttp.WSMsgType.TEXT:
                    raise ConnectionError(got.data)
                self.seen.append(json.loads(got.data))
        return await asyncio.wait_for(look(), seconds)

    async def ended(self, seconds: float = 10) -> list[dict]:
        """Everything that still comes until the PC closes the socket."""
        with pytest.raises(ConnectionError):
            await self.said("no such kind", seconds=seconds)
        return self.seen

    def sealed_login(self, user: str, password: str) -> dict:
        nonce, own = unb64u(self.hello["nonce"]), ec.generate_private_key(ec.SECP256R1())
        theirs = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb64u(self.hello["root_pub"]))
        key = HKDF(hashes.SHA256(), 32, nonce, b"vpc1 login").derive(own.exchange(ec.ECDH(), theirs))
        iv, words = os.urandom(12), json.dumps({"user": user, "password": password}).encode()
        ct = AESGCM(key).encrypt(iv, words, lp("vpc1 login", self.pc.host, self.pub))
        return {"epk": b64u(own.public_key().public_bytes(*RAW)), "iv": b64u(iv), "ct": b64u(ct)}

    def login_message(self, user: str = USER, password: str = PASSWORD, window: str | None = None) -> dict:
        return {"t": "login", "pub": b64u(self.pub), "browser": "chrome", "os": "linux", "own": True,
                "sig": self.sign(lp("vpc1 login try", self.pc.host, unb64u(self.hello["nonce"]))),
                "seal": self.sealed_login(user, password), **({"window": window} if window else {})}

    async def login(self, **given) -> dict:
        """A new socket and one try on it -> `signed_in` or `refused`."""
        await self.connect()
        await self.ws.send_json(self.login_message(**given))
        return await self.said("signed_in", "refused", seconds=30)

    async def auth(self, **more) -> dict:
        """On the socket that is open -> `ready` or `refused`."""
        nonce = unb64u(self.hello["nonce"])
        await self.ws.send_json({"t": "auth", "device": self.device, "platform": "browser",
                                 "sig": self.sign(lp("vpc1 auth", self.pc.host, nonce)), **more})
        answer = await self.said("ready", "refused")
        if answer["t"] == "ready":
            self.ready, self.seq, self.epoch = answer, 0, answer.get("epoch")
            self.root_pub = unb64u(answer["root_pub"])
        return answer

    async def signed_in(self) -> "Web":
        assert (await self.login())["t"] == "signed_in"
        assert (await self.auth())["t"] == "ready"
        return self

    async def by_number(self, phone) -> dict:
        """The first control of 25.4: the same key asks on a second socket, the phone types the number."""
        await self.connect()
        half, host = os.urandom(32), self.pc.host
        commit = hashlib.sha256(lp("vpc1 web commit", host, self.pub, half)).digest()
        await self.ws.send_json({"t": "web_begin", "pub": b64u(self.pub), "commit": b64u(commit)})
        asked = await self.said("web_challenge", "refused")
        await self.ws.send_json({"t": "web_reveal", "req": asked["req"], "n_b": b64u(half), "browser": "chrome",
                                 "os": "linux", "own": True})
        await self.said("web_wait")
        both = lp("vpc1 web pair", host, self.pub, half, unb64u(asked["root_pub"]), unb64u(asked["nonce_p"]))
        number = int.from_bytes(hashlib.sha256(lp("vpc1 web number", both)).digest()[:8], "big") % 10**8
        assert (await act(phone, "vpc.web.approve", {"number": f"{number:08d}"}))["ok"]
        assert (await self.said("web_result"))["approved"]
        return await self.auth()

    async def by_code(self) -> dict:
        """The other way of 25.4: a code from `sudo vpc pair`. -> `ready` of a browser with control."""
        await self.connect()
        await self.pair((await asyncio.to_thread(self.pc.admin, "pair"))["code"])
        return await self.auth()

    async def unlock(self) -> dict:
        return await self.ask("unlock", seal=self.seal(pin=PIN))


@asynccontextmanager
async def phone(stack, pc: str = HOME):
    """His phone, connected to that PC through Telegram's door and unlocked."""
    async with Device(stack, pc) as device:
        await device.connect()
        await device.pair((await admin(stack, pc, "pair"))["code"])
        await device.auth()
        assert (await device.ask("unlock", seal=device.seal(pin=PIN)))["ok"]
        yield device


async def act(device, name: str, args: dict | None = None, **secret) -> dict:
    """A signed action, proven with the PIN -> the answer."""
    seal = device.seal(pin=PIN, **({"secret": secret} if secret else {}))
    return await device.signed(name, args or {}, seal=seal)


def root_hello(stack, pc: str) -> dict:
    return ask(stack.pcs[pc].root_socket, {"id": 1, "op": "hello"}, "data")


async def trusted(stack, mine, theirs) -> None:
    """The other PC lets the login of the home PC look: both halves, from his phone on each (25.3)."""
    key = (await act(mine, "vpc.login.get"))["data"]["key"]
    assert (await act(theirs, "vpc.login.trust", {"host": stack.pcs[HOME].host, "key": key, "on": True}))["ok"]
    root_pub = (await asyncio.to_thread(root_hello, stack, OTHER))["root_pub"]
    assert (await act(mine, "vpc.login.show", {"host": stack.pcs[OTHER].host, "root_pub": root_pub}))["ok"]


def there(stack, web) -> Web:
    """The same browser at the other PC, on the page of the home PC."""
    return Web(stack, OTHER, origin=MERCY, addr=web.addr, same=web)


async def with_pass(web, other) -> dict:
    """Gets a pass for the other PC and signs in there with it -> the answer of `auth`."""
    given = (await web.ask("login_pass", host=other.pc.host))["data"]
    await other.connect()
    return await other.auth(pub=b64u(other.pub), **{"pass": given["pass"]})


async def restart_root(stack, pc: str, **settings) -> None:
    """vpc-root of that PC is stopped and started again, with these keys of root.json changed; waits for the agent."""
    one = stack.pcs[pc]
    stack.end(f"{pc}-root")
    path = one.dir / "root.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | settings))
    await asyncio.to_thread(one.start_root)
    for _ in range(200):
        try:
            async with Web(stack, pc) as probe:
                await probe.connect()
                return
        except (ConnectionError, aiohttp.ClientError):
            await asyncio.sleep(0.05)
    raise AssertionError(f"the agent of {pc} did not find its vpc-root again")

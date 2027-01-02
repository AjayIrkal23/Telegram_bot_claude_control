"""Signing in with name and password as a browser does it (contracts 25.2), for test_login_root_*.py."""
from vpc.common.protocol import b64u

USER, PASSWORD = "somebody", "a long enough sentence 42"
WRONG = "another long sentence 4711"


async def with_login(it, control: str = "phone"):
    """A phone with an unlocked session, and a PC that has a web login."""
    phone = await it.ready()
    await it.admin("login_set", user=USER, password=PASSWORD)
    if control == "pin":
        it.core.login.write(control="pin")
    return phone


def browser_of(it, name: str = "web", addr: str = "192.0.2.10", page: str = "mercy"):
    made = it.phone(name, tg=False, platform="browser", page=page)
    made.addr = addr
    return made


async def fields(it, who, user: str = USER, password: str = PASSWORD, own: bool = True, window: str | None = None,
                 nonce: str | None = None) -> dict:
    """What the op `login` gets from the agent."""
    nonce = nonce or (await it.op("nonce"))["nonce"]
    seal = it.browser("login_seal", name=who.name, root_pub=b64u(it.core.key.public), host=it.host, nonce=nonce,
                      user=user, password=password)
    return {"nonce": nonce, "pub": it.browser("pub", name=who.name), "seal": seal, "browser": "chrome", "os": "linux",
            "sig": it.browser("login_try", name=who.name, host=it.host, nonce=nonce), "own": own, "addr": who.addr,
            "origin": who.origin, **({"window": window} if window else {})}


async def sign_in(it, who, **more) -> dict:
    answer = await it.op("login", **await fields(it, who, **more))
    who.device = answer["device"]
    return answer


async def signed_in(it, name: str = "web", addr: str = "192.0.2.10", **more):
    """A browser that signed in and has a session: it may look."""
    who = browser_of(it, name, addr)
    await sign_in(it, who, **more)
    await who.auth()
    return who

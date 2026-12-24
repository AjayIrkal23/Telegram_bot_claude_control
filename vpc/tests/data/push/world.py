"""A vpc-root with a push service of its own behind it, for test_push_*.py."""

import contextlib
import hashlib
from types import SimpleNamespace
from unittest.mock import patch

from vpc.root.push import sender
from vpc.tests.data.push.service import PushService

ALL = ["access", "change", "job", "disk", "away"]


@contextlib.asynccontextmanager
async def world(lab, **given):
    """(the lab, the push service). Whatever a test does, no request goes to a real push service."""
    it, real = lab(**given), sender.post

    def only_here(endpoint, *rest):
        assert endpoint.startswith("http://127.0.0.1:"), "a test must not call a real push service"
        return real(endpoint, *rest)

    with PushService() as service, patch.object(sender, "post", only_here):
        it.settings["push_api"] = service.url
        async with it:
            yield it, service


async def subscribed(it, service, name: str = "phone", kinds=None, quiet: str = "", **more):
    """A browser that has switched notifications on; `.sub` is what it handed in, `.id` its device."""
    who = await it.ready(name, **{"tg": False, **more})
    key = (await who.act("push.get"))["result"]["key"]
    sub = service.subscribe(key)
    await hand_in(who, sub, kinds or ALL, quiet)
    return SimpleNamespace(who=who, id=who.device, sub=sub, key=key)


async def hand_in(who, sub, kinds=ALL, quiet=None):
    args = {"kinds": kinds, **({} if quiet is None else {"quiet": quiet})}
    return (await who.act("push.set", args, seal=who.seal(secret=sub)))["result"]


async def heard(it, service) -> None:
    """The first phone was told that a second one was connected; what follows is what the test is about."""
    await it.settle(lambda: service.kept)
    service.kept.clear()
    service.seen.clear()


def mark(sub: dict) -> str:
    return hashlib.sha256(sub["endpoint"].encode()).hexdigest()[:16]

"""What the area `push` finds in the core (contracts 18, 19), tried with a stand-in: the chat stays quiet only when a
phone really has the message, and never loses one that is about access."""

import asyncio
import sys
import types

import pytest

from vpc.root import areas, notices
from vpc.tests.fixtures.rootdevices import OWNER  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Asking, approve  # noqa: F401


class Push:
    def __init__(self, answer=True):
        self.answer, self.told, self.lapsed = answer, [], 0

    async def tell(self, kind, text, view="", tag="", silent=False):
        self.told.append((kind, text, view, tag, silent))
        return self.answer

    def lapse(self):
        self.lapsed += 1


def quiet(it) -> list[bool]:
    return [body["disable_notification"] for name, body in it.telegram.calls if name == "sendMessage"]


@scenario
async def test_what_a_phone_has_taken_comes_to_the_chat_without_a_sound(lab):
    async with lab() as it:
        it.core.push = push = Push()
        say = it.core.notices
        say.paired("phone", "android")
        say.web_added("Chrome on Windows", "0123456789abcdef")
        say.lockout("5 wrong PINs from phone; it waits 15 minutes.")
        say.code_changed()
        say.damaged(["state"])
        say.reverted("DNS")
        say.reverted("DNS", stuck=True)
        await it.settle(lambda: len(it.telegram.calls) == 7)
        assert quiet(it) == [True] * 7  # every one of them still stands in the chat
        assert [(kind, view, tag, silent) for kind, _, view, tag, silent in push.told] == [
            ("access", "paired", "paired", False),
            ("access", "paired", "paired", False),
            ("access", "paired", "lockout", False),
            ("access", "activity", "code", False),
            ("access", "activity", "code", False),
            ("change", "activity", "change", True),
            ("change", "activity", "change", True),
        ]
        assert push.told[0][1] == "New device: phone (android) can now control mercy."


@scenario
async def test_with_two_owners_it_is_offered_once_and_both_chats_have_it(lab):
    it = lab()
    it.settings["owner_ids"] = [OWNER, 5]
    async with it:
        it.core.push = push = Push()
        it.core.notices.lockout("5 wrong PINs")
        await it.settle(lambda: len(it.telegram.calls) == 2)
        assert len(push.told) == 1 and quiet(it) == [True, True]
        assert {body["chat_id"] for _, body in it.telegram.calls} == {OWNER, 5}


async def _never(self, **given):
    while True:
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:  # noqa: PERF203 - it does not even listen when it is told to stop
            if self.over:
                raise


async def _cancelled(self, **given):
    raise asyncio.CancelledError


async def _breaks(self, **given):
    raise RuntimeError("the address of a phone")


@pytest.mark.parametrize(
    "tell", [None, _never, _cancelled, _breaks, lambda self, **given: True, *("yes", 1, {}, None, False)]
)
@scenario
async def test_whatever_is_wrong_with_push_the_chat_rings(lab, tell, monkeypatch, capfd):
    monkeypatch.setattr(notices, "PUSH_MAX", 0.2)
    async with lab() as it:
        push = Push(tell)
        push.over = False
        if callable(tell):
            push.tell = types.MethodType(tell, push)
        it.core.push = types.SimpleNamespace() if tell is None else push
        it.core.notices.lockout("5 wrong PINs")
        it.core.notices.reverted("DNS", stuck=True)
        await it.settle(lambda: len(it.telegram.calls) == 2, 3)
        assert quiet(it) == [False, True]  # as in the table of contracts 16
        assert "the address" not in capfd.readouterr().err
        push.over = True


@scenario
async def test_the_real_limit_is_a_few_seconds_and_without_push_nothing_waits(lab):
    assert notices.PUSH_MAX <= 5
    async with lab() as it:
        it.core.push = None  # as when the area `push` could not be loaded
        it.core.notices.lockout("5 wrong PINs")
        await it.settle(lambda: quiet(it) == [False], 1)


@scenario
async def test_a_browser_that_asks_is_pushed_once_and_not_at_every_change_of_the_message(lab):
    async with lab() as it:
        phone = await it.ready()
        await it.settle(lambda: it.telegram.calls)
        it.core.push = push = Push()
        first = await Asking(it, "one").ask()
        await Asking(it, "two").ask()
        await it.settle(lambda: it.telegram.calls[-1][0] == "editMessageText")
        assert [(told[0], told[2], told[3], told[4]) for told in push.told] == [("access", "approve", "ask", False)]
        assert quiet(it)[1:] == [True]
        await approve(phone, first.number)
        await it.settle(lambda: push.told[-1][1] == "Chrome on Windows is connected.")


@scenario
async def test_a_forwarded_notification_stands_in_the_chat_only_when_no_phone_took_it(lab):
    async with lab() as it:
        it.core.push = push = Push(True)
        await it.op("forward", app="Mail", title="one", body="", chat=True)
        await it.settle(lambda: push.told)
        push.answer = False
        await it.op("forward", app="Mail", title="two", body="")
        await it.op("forward", app="Mail", title="three", body="", chat=False)
        await it.settle(lambda: len(push.told) == 3 and it.telegram.calls)
        await asyncio.sleep(0.1)
        assert it.telegram.texts() == ["<b>mercy</b>\nMail: two"]
        assert push.told[0] == ("forward", "Mail: one", "screen", "", True)


@scenario
async def test_what_the_agent_has_seen_goes_to_the_phones_only(lab):
    async with lab() as it:
        given = {"kind": "disk", "text": "The disk / is nearly full", "view": "overview", "tag": "disk:/"}
        it.core.push = None
        assert await it.op("notice", **given) is False  # nobody listens: nothing happens, and it says so
        it.core.push = push = Push()
        assert await it.op("notice", **given, silent=True) is True
        assert push.told == [("disk", given["text"], "overview", "disk:/", True)]
        it.core.push = Push(False)                      # no phone takes it
        assert await it.op("notice", **given) is False
        it.core.push = push
        for change in ({"kind": "access"}, {"kind": "change"}, {"view": "https://evil.example"}, {"text": "x" * 301}):
            await refused(it.op("notice", **{**given, **change}), "bad_args")
        for _ in range(17):                             # twenty an hour, the three above counted
            await it.op("notice", **given)
        await refused(it.op("notice", **given), "busy")
        assert it.telegram.calls == []


@scenario
async def test_a_caller_that_leaves_does_not_end_the_delivery_and_a_slow_phone_is_no_answer(lab, monkeypatch):
    monkeypatch.setattr(notices, "PUSH_MAX", 0.2)
    given = {"kind": "disk", "text": "The disk / is nearly full", "view": "overview", "tag": "disk:/"}

    class Slow(Push):
        async def tell(self, *args, **more):
            await asyncio.sleep(self.answer)
            return True

    async with lab() as it:
        it.core.push = Slow(0.05)
        leaving = asyncio.create_task(it.op("notice", **given))
        await asyncio.sleep(0.01)
        leaving.cancel()
        assert await it.op("notice", **given) is True   # the task that hands to the phones is still there
        it.core.push = Slow(60)
        assert await it.op("notice", **given) is False


@scenario
async def test_locking_everything_ends_the_subscriptions_and_a_broken_push_does_not_stop_it(lab):
    async with lab() as it:
        it.core.push = push = Push()
        await it.admin("lock_all")
        await it.admin("off")
        assert push.lapsed == 2
        push.lapse = lambda: 1 / 0
        await it.admin("on")
        assert await it.admin("lock_all") is True


@scenario
async def test_what_areas_have_to_end_ends_with_the_lock_and_one_that_fails_stops_nothing(lab):
    async with lab() as it:
        phone, ended = await it.ready(), []
        it.core.push = push = Push()
        it.core.on_lock += [lambda: 1 / 0, lambda: ended.append("chat")]
        await phone.act("vpc.lock_all")
        assert ended == ["chat"] and push.lapsed == 1
        assert (await it.op("check", sid=phone.sid))["unlocked"] is False
        await it.admin("off")
        assert ended == ["chat"] * 2 and push.lapsed == 2


@scenario
async def test_setup_of_an_area_runs_before_the_socket_opens_and_may_fail(lab, monkeypatch):
    async with lab() as it:
        seen = []

        async def later(core):
            seen.append(core)

        def broken(core):
            raise RuntimeError("no library")

        it.core.areas.setups = [broken, seen.append, later]
        await it.core.set_up()
        assert seen == [it.core, it.core]
    module = types.ModuleType("vpc.root.areas.extra")
    module.setup = seen.append
    monkeypatch.setitem(sys.modules, module.__name__, module)
    monkeypatch.setattr(
        areas.pkgutil, "iter_modules", lambda _: [types.SimpleNamespace(name=n) for n in ("core", "extra")]
    )
    assert areas.load().setups == [seen.append]

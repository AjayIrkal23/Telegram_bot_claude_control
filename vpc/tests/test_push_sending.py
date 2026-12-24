"""When a notification goes out, how it looks, when it is tried again and when the chat rings (contracts 19.4, 19.5)."""

import asyncio
import json
import time

import pytest

from vpc.root.push import message, pusher, sender
from vpc.tests.data.push.world import ALL, heard, subscribed, world
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Asking, approve


def chat(it) -> list[tuple[str, bool]]:
    return [
        (body["text"].split("\n", 1)[1], body["disable_notification"])
        for name, body in it.telegram.calls
        if name == "sendMessage"
    ]


async def nothing_more(service, seconds: float = 0.15) -> None:
    sent = len(service.seen)
    await asyncio.sleep(seconds)
    assert len(service.seen) == sent


# how it looks


@scenario
async def test_what_the_browser_gets(lab):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        began = it.core.clock.wall()
        assert await it.core.push.tell("job", "Upgrade 12 packages has ended.", "activity", "job:j1") is True
        assert await it.core.push.tell("access", "New device: x", "paired", "paired") is True
        job, access = (json.loads(one["text"]) for one in service.kept)
        at = job["notification"].pop("timestamp")
        assert began * 1000 - 1 <= at <= time.time() * 1000 + 1
        assert job == {
            "web_push": 8030,
            "notification": {
                "title": "mercy",
                "body": "Upgrade 12 packages has ended.",
                "lang": "en",
                "navigate": "https://pc.docketrun.in/?pc=mercy&view=activity",
                "tag": "mercy:job:j1",
                "silent": False,
                "icon": "/icons/mercy-192.png",
                "badge": "/icons/badge-96.png",
            },
        }
        assert access["notification"]["actions"] == [
            {"action": "lock", "title": "Lock everything", "navigate": "https://pc.docketrun.in/?view=lock"}
        ]
        first, second = service.kept
        assert first["endpoint"] == phone.sub["endpoint"] and first["size"] == 512
        assert {name: first["headers"][name] for name in ("TTL", "Urgency", "Content-Encoding", "Content-Type")} == {
            "TTL": "86400",
            "Urgency": "high",
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
        }
        assert (
            len(first["headers"]["Topic"]) == 32 != first["headers"]["Topic"]
            and first["headers"]["Topic"] != second["headers"]["Topic"]
        )
        assert first["claims"]["aud"] == service.url and first["claims"]["sub"] == "https://pc.docketrun.in"
        assert 11.9 * 3600 < first["claims"]["exp"] - began <= 12 * 3600


@pytest.mark.parametrize(
    ("kind", "view", "tag", "silent", "ttl", "urgency", "opens"),
    [
        ("access", "approve", "ask", False, "300", "high", "/?pc=mercy&view=approve"),
        ("away", "", "away:girni", False, "21600", "high", "/"),
        ("away", "", "away:girni", True, "21600", "normal", "/"),
        ("forward", "screen", "", True, "3600", "normal", "/?pc=mercy&view=screen"),
        ("disk", "https://evil.example/", "disk:/", False, "86400", "high", "/"),
        ("disk", "lock", "disk:/", False, "86400", "high", "/"),
    ],
)
@scenario
async def test_how_long_it_waits_how_urgent_it_is_and_where_a_tap_leads(
    lab, kind, view, tag, silent, ttl, urgency, opens
):
    async with world(lab) as (it, service):
        await subscribed(it, service, kinds=[*ALL, "forward"])
        await it.core.push.tell(kind, "x", view, tag, silent)
        (one,), (shown,) = service.kept, service.shown()
        assert (one["headers"]["TTL"], one["headers"]["Urgency"], shown["silent"]) == (ttl, urgency, silent)
        assert shown["navigate"] == "https://pc.docketrun.in" + opens


@scenario
async def test_each_page_opens_on_the_address_where_that_device_is_connected(lab):
    async with world(lab, shared=True) as (it, service):
        await subscribed(it, service, page="girni")
        await subscribed(it, service, "second", page="mercy")
        await heard(it, service)
        await it.core.push.tell("disk", "x", "overview", "disk:/")
        assert {one["navigate"] for one in service.shown()} == {
            "https://pc-girni.docketrun.in/?pc=girni&view=overview",
            "https://pc.docketrun.in/?pc=girni&view=overview",
        }
        assert {(one["title"], one["tag"], one["icon"]) for one in service.shown()} == {
            ("girni", "girni:disk:/", "/icons/girni-192.png")
        }


@scenario
async def test_strangers_text_stays_text_and_nothing_grows_too_long(lab):
    async with world(lab) as (it, service):
        await subscribed(it, service, kinds=["forward"])
        for text in ("Mail: a\nb\u202e\x07\x00c", "😀" * 600, '"\\' * 400):
            await it.core.push.tell("forward", text, "screen")
        first, second, third = service.shown()
        assert first["body"] == "Mail: a\nbc"
        assert second["body"] == "😀" * 500 and third["body"] == '"\\' * 250
        assert all(len(one["text"].encode()) <= 3000 for one in service.kept)
        assert len({one["tag"] for one in service.shown()}) == 3
    note = message.Note("access", "\U0001f600" * 600, "containers", "\x01" * 60, False, 1)  # the worst that can come
    assert len(message.build("m" * 12, "https://pc-girni.docketrun.in", note, False)) <= 3000


# who has it, and what the chat does then


@pytest.mark.parametrize(
    ("status", "taken"),
    [
        (200, True),
        (201, True),
        (202, True),
        (204, False),
        (302, False),
        (400, False),
        (403, False),
        (404, False),
        (410, False),
        (413, False),
        (429, False),
        (500, False),
    ],
)
@scenario
async def test_the_chat_is_silent_only_when_a_phone_has_it(lab, status, taken):
    async with world(lab) as (it, service):
        await subscribed(it, service)
        it.telegram.calls.clear()
        service.answer(status)
        it.core.notices.lockout("5 wrong PINs from phone; it waits 15 minutes.")
        await it.settle(lambda: chat(it))
        assert chat(it) == [("5 wrong PINs from phone; it waits 15 minutes.", taken)]
        await nothing_more(service)
        assert len(service.seen) == 1


@scenario
async def test_a_computer_a_phone_in_a_drawer_and_a_silent_service_do_not_silence_the_chat(lab, monkeypatch):
    async with world(lab) as (it, service):
        desk = await subscribed(it, service, "desk", platform="browser")
        assert await it.core.push.tell("access", "x") is False and len(service.kept) == 1
        await desk.who.act("push.off")
        phone = await subscribed(it, service)
        assert await it.core.push.tell("access", "x") is True
        it.pass_time(15 * 86400)
        assert await it.core.push.tell("access", "x") is False and len(service.kept) == 3
        it.core.devices.seen(phone.id)
        monkeypatch.setattr(pusher, "FIRST", 0.2)
        service.answer(201, seconds=1)
        began = time.monotonic()
        assert await it.core.push.tell("access", "x") is False and time.monotonic() - began < 0.8
        # a name that nobody resolves: the limit of the request does not help there
        monkeypatch.setattr(sender, "post", lambda *_: time.sleep(1))
        began = time.monotonic()
        assert await it.core.push.tell("access", "x") is False and time.monotonic() - began < 0.8


@scenario
async def test_one_phone_is_enough_and_a_slow_one_does_not_hold_up_the_others(lab):
    assert pusher.FIRST < 5
    async with world(lab) as (it, service):
        await subscribed(it, service)
        await subscribed(it, service, "second")
        await heard(it, service)
        service.answer(500)
        assert await it.core.push.tell("change", "DNS on mercy went back after 60 s.", "activity", "change") is True
        assert sorted(service.seen) == [201, 500]


@scenario
async def test_only_who_wants_to_hear_of_it_does(lab):
    async with world(lab) as (it, service):
        await subscribed(it, service, kinds=["disk"])
        assert await it.core.push.tell("access", "x") is False and await it.core.push.tell("job", "x") is False
        assert service.seen == []
        assert await it.core.push.tell("disk", "x") is True


@scenario
async def test_a_browser_that_asks_rings_once_and_opens_the_page_for_its_number(lab):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        it.telegram.calls.clear()
        first = await Asking(it, "one").ask()
        await Asking(it, "two").ask()
        await it.settle(lambda: service.kept and chat(it))
        assert [(one["tag"], one["navigate"]) for one in service.shown()] == [
            ("mercy:ask", "https://pc.docketrun.in/?pc=mercy&view=approve")
        ]
        assert chat(it)[0][1] is True
        await approve(phone.who, first.number)
        await it.settle(lambda: len(service.kept) == 2)
        assert service.shown()[1]["body"] == "Chrome on Windows is connected."


@scenario
async def test_what_the_agent_has_seen_goes_to_the_phone_and_never_into_the_chat(lab):
    async with world(lab) as (it, service):
        await subscribed(it, service)
        it.telegram.calls.clear()
        await it.op("notice", kind="job", text="npm in web has ended.", view="terminal", tag="term:t1")
        await it.settle(lambda: service.kept)
        service.answer(500)
        await it.op("notice", kind="disk", text="The disk / is nearly full.", view="overview", tag="disk:/")
        await it.settle(lambda: len(service.seen) == 2)
        await asyncio.sleep(0.05)
        assert chat(it) == [] and service.shown()[0]["navigate"].endswith("view=terminal")

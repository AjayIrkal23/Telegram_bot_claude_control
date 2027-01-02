"""A line that needs long for a connection: what was locked, given up or changed meanwhile (contracts 19.2, 19.5)."""

import asyncio
import socket
import threading
import time
from urllib.parse import urlsplit

import pytest

from vpc.root.push import message, pusher
from vpc.root.push.sender import Answer, post
from vpc.tests.data.push.service import PushService
from vpc.tests.data.push.world import hand_in, subscribed, world
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(pusher, "POLL", 0.01)


def slowly(monkeypatch, service, seconds: float) -> threading.Event:
    """Every connection to the push service takes so long from now on; the event says that one has begun."""
    real, begun = socket.create_connection, threading.Event()

    def connect(address, *rest, **more):
        if address[1] == service.server.server_port:
            begun.set()
            time.sleep(seconds)
        return real(address, *rest, **more)

    monkeypatch.setattr(socket, "create_connection", connect)
    return begun


@scenario
async def test_nothing_goes_out_when_everything_was_locked_while_it_was_connecting(lab, monkeypatch):
    async with world(lab) as (it, service):
        await subscribed(it, service)
        begun = slowly(monkeypatch, service, 0.3)
        telling = asyncio.ensure_future(it.core.push.tell("access", "x"))
        await it.settle(begun.is_set)
        it.core.lock_all()
        assert await telling is False
        await asyncio.sleep(0.1)
        assert service.seen == []


@scenario
async def test_what_was_given_up_does_not_arrive_beside_the_next_try(lab, monkeypatch):
    async with world(lab) as (it, service):
        await subscribed(it, service)
        with monkeypatch.context() as bad:
            bad.setattr(pusher, "FIRST", 0.1)
            bad.setattr(pusher, "SLOW", 0.1)                # the limit of a try that no chat waits for
            slowly(bad, service, 0.3)
            assert await it.core.push.tell("job", "x", "activity", "job:1") is False
            await asyncio.sleep(0.4)
        it.pass_time(16)
        await it.settle(lambda: service.kept)
        await asyncio.sleep(0.1)
        assert service.seen == [201]


@scenario
async def test_a_browser_that_is_connected_anew_meanwhile_keeps_its_subscription(lab, monkeypatch):
    async with world(lab) as (it, service):
        first = await subscribed(it, service, "first")
        again = await it.ready("again", tg=False)
        begun = slowly(monkeypatch, service, 0.3)
        telling = asyncio.ensure_future(it.core.push.tell("access", "x"))
        await it.settle(begun.is_set)
        await hand_in(again, first.sub)
        assert await telling is False
        assert it.core.devices.all[again.device]["push"]["sub"] == first.sub


@scenario
async def test_what_he_has_switched_off_meanwhile_is_not_tried_again(lab):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        service.answer(500, 500)
        await it.core.push.tell("job", "x", "activity", "job:1")
        await it.core.push.tell("disk", "x", "overview", "disk:/")
        await phone.who.act("push.set", {"kinds": ["access", "disk"]})
        it.pass_time(16)
        await it.settle(lambda: it.core.push._waiting == {})
        assert [one["tag"] for one in service.shown()] == ["mercy:disk:/"]


def test_a_network_whose_ipv6_is_announced_but_dead_takes_the_other_way(monkeypatch):
    """Apple's name has eight addresses of IPv6 before the first of IPv4."""
    real = socket.getaddrinfo
    with PushService() as fake, socket.create_server(("127.0.0.1", 0), backlog=0) as dead:
        waiting = [socket.socket() for _ in range(4)]           # its queue is full: nobody answers who knocks now
        for one in waiting:
            one.setblocking(False)
            one.connect_ex(dead.getsockname())
        ways = [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::ffff:127.0.0.1", dead.getsockname()[1], 0, 0))] * 8
        ways += [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", fake.server.server_port))]
        monkeypatch.setattr(socket, "getaddrinfo",
                            lambda host, *rest, **more: ways if host == "push.test" else real(host, *rest, **more))
        try:
            path, end = urlsplit(fake.subscribe("")["endpoint"]).path, time.monotonic() + 1.5
            fake.answer(201, seconds=0.7)                       # longer than one address gets
            answer = post(f"http://push.test{path}", {}, b"", 1.5, lambda: time.monotonic() < end)
            assert answer.status == 400                         # it was reached: the fake wants a signature
            del ways[8:]
            begun = time.monotonic()
            assert post(f"http://push.test{path}", {}, b"", 1.5) == Answer() and time.monotonic() - begun < 2.5
        finally:
            for one in waiting:
                one.close()


def test_words_stay_apart_and_scripts_that_join_their_letters_stay_whole():
    note = message.Note("forward", "a\tb\u00a0c\u2028d\u202ee \u0915\u094d\u200d\u0937\n\x07f", "", "t", False, 1)
    assert b'"body":"a b c de \xe0\xa4\x95\xe0\xa5\x8d\xe2\x80\x8d\xe0\xa4\xb7\\nf"' in message.build("m", "", note, False)

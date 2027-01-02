"""A full disk and another PC that is silent, and that nothing is looked at for nobody (contracts 19.6)."""

import asyncio
import json
import ssl
import subprocess
import time

import pytest
from test_agent_core_world import World

from vpc.agent.areas import push
from vpc.agent.context import VpcError
from vpc.agent.push import away
from vpc.common import pcs
from vpc.tests.data.push.watched import WANTED, watched

GB = 1024**3


# disks


def disk(free: float, total: float = 466, mount: str = "/") -> dict:
    return {"mount": mount, "fs": "ext4", "total": int(total * GB), "used": int((total - free) * GB)}


@watched
async def test_a_disk_speaks_once_and_again_only_after_it_was_free(w):
    async def look(*disks):
        w.disks = list(disks)
        await w.step(300)
        return len(w.told())

    assert await look(disk(24)) == 0
    assert await look(disk(9.9), disk(1, 15, "/boot"), disk(9, 100, "/home")) == 2
    assert w.told() == [
        ("disk", "The disk / is nearly full: 9 GB of 466 free.", "overview", "disk:/", False),
        ("disk", "The disk /home is nearly full: 9 GB of 100 free.", "overview", "disk:/home", False),
    ]
    assert await look(disk(8), disk(9, 100, "/home")) == 2
    assert await look(disk(30)) == 2 and await look(disk(9)) == 2  # not free enough in between: 1.5 times the limit
    await w.restart()
    assert await look(disk(9)) == 2
    assert await look(disk(36)) == 2 and await look(disk(9)) == 3
    assert await look(disk(90, 2000, "/data")) == 4  # less than 5 %


# another PC


@pytest.fixture
def pages(monkeypatch):
    """Which PCs answer; `asked` is every question."""
    up, asked = {"pc.docketrun.in": True, "pc-girni.docketrun.in": True}, []

    async def answers(addr, host):
        asked.append((addr, host))
        return up[host]

    monkeypatch.setattr(away, "answers", answers)
    up["asked"] = asked
    return up


FRONT = {"front": {"addr": "pc.docketrun.in:443", "cert_sha256": "", "key": ""}}


def test_another_pc_is_told_after_five_minutes_once_and_when_it_is_back(pages):
    @watched(**FRONT)
    async def scenario(w):
        await w.step(60)
        heard = w.app.clock.now()
        pages["pc-girni.docketrun.in"] = False
        await w.step(60, 4)
        assert w.told() == []
        await w.step(60)
        since = time.strftime("%H:%M", time.localtime(heard))
        assert w.told() == [("away", f"girni has not answered since {since}.", "", "away:girni", False)]
        await w.step(60, 3)
        await w.restart()
        await w.step(60, 7)
        assert len(w.told()) == 1
        pages["pc-girni.docketrun.in"] = True
        await w.step(60, 3)
        assert w.told()[1:] == [("away", "girni answers again.", "", "away:girni", True)]
        assert {addr for addr, _ in pages["asked"]} == {"pc.docketrun.in:443"}

    scenario()


def test_nobody_is_told_when_the_server_or_our_own_line_is_down_or_it_never_answered(pages):
    @watched(**FRONT)
    async def scenario(w):
        await w.step(60)
        pages["pc.docketrun.in"] = pages["pc-girni.docketrun.in"] = False
        await w.step(60, 8)
        assert w.told() == []
        pages["pc.docketrun.in"] = True
        await w.step(60)
        assert len(w.told()) == 1

    @watched(**FRONT)
    async def never(w):
        pages["pc-girni.docketrun.in"] = False
        await w.step(60, 8)
        assert w.told() == []

    scenario()
    never()


@pytest.mark.parametrize("code", ["failed", "busy"])
def test_a_silent_pc_is_told_later_when_vpc_root_did_not_take_it(pages, code):
    @watched(**FRONT)
    async def scenario(w):
        await w.step(60)
        pages["pc-girni.docketrun.in"] = False
        w.root.answers["notice"] = VpcError(code, "not now")
        await w.step(60, 5)
        w.root.answers["notice"] = True
        await w.step(60, 3)
        assert len(w.told()) == 2 and w.told()[0] == w.told()[1]

    scenario()


def test_the_list_is_read_at_each_look_and_a_pc_that_is_taken_out_is_not_missed(pages, tmp_path, monkeypatch):
    monkeypatch.setattr(pcs, "_given", None)                 # the agent says its own, and it is undone afterwards
    listed = tmp_path / "pcs.json"
    listed.write_text('{"peers": []}')

    @watched(pcs=str(listed), **FRONT)
    async def scenario(w):
        await w.step(60, 2)
        assert pages["asked"] == []
        girni = {"name": "girni", "host": "pc-girni.docketrun.in", "away": True}
        listed.write_text(json.dumps({"peers": [girni]}))
        await w.step(60, 2)
        assert pages["asked"] == []                         # away: it is not installed at the moment (27.4)
        listed.write_text(json.dumps({"peers": [], "others": [girni | {"away": False}]}))
        await w.step(60, 2)
        assert ("pc.docketrun.in:443", "pc-girni.docketrun.in") in pages["asked"]

    scenario()


def test_after_lock_everything_nothing_is_left_of_a_pc_that_was_silent(pages):
    @watched(**FRONT)
    async def scenario(w):
        await w.step(60)
        pages["pc-girni.docketrun.in"] = False
        await w.step(60, 6)
        assert len(w.told()) == 1
        w.root.answers["read"] = {"wanted": []}
        await w.step(60, 3)
        w.root.answers["read"] = {"wanted": WANTED}
        await w.step(60, 2)
        pages["pc-girni.docketrun.in"] = True
        await w.step(60, 3)
        assert len(w.told()) == 1

    scenario()


def test_a_line_that_comes_back_between_the_two_questions_is_no_alarm(pages, monkeypatch):
    @watched(**FRONT)
    async def scenario(w):
        await w.step(60)
        pages["pc.docketrun.in"] = pages["pc-girni.docketrun.in"] = False
        await w.step(60, 6)

        async def answers(addr, host):
            found, pages[host] = pages[host], True
            pages["pc.docketrun.in"] = True
            return found

        monkeypatch.setattr(away, "answers", answers)
        await w.step(60, 3)
        assert w.told() == []

    scenario()


def test_an_answer_is_a_200_from_that_name_whatever_its_certificate(tmp_path):
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:prime256v1",
            "-nodes",
            "-days",
            "1",
            "-keyout",
            tmp_path / "k",
            "-out",
            tmp_path / "c",
            "-subj",
            "/CN=somebody",
        ],
        check=True,
        capture_output=True,
    )

    async def scenario():
        got = []
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(tmp_path / "c", tmp_path / "k")
        context.sni_callback = lambda sock, name, ctx: got.append(name)

        async def serve(reader, writer):
            got.append((await reader.readline()).decode().strip())
            writer.write(serve.answer)
            writer.close()

        server = await asyncio.start_server(serve, "127.0.0.1", 0, ssl=context)
        addr = f"127.0.0.1:{server.sockets[0].getsockname()[1]}"
        serve.answer = b"HTTP/1.1 200 OK\r\n\r\nok"
        assert await away.answers(addr, "pc-girni.docketrun.in") is True
        assert got == ["pc-girni.docketrun.in", "GET /healthz HTTP/1.1"]
        for answer in (b"HTTP/1.1 502 Bad Gateway\r\n\r\n", b""):
            serve.answer = answer
            assert await away.answers(addr, "x") is False
        server.close()
        assert await away.answers(addr, "x") is False and await away.answers("nonsense", "x") is False

    asyncio.run(scenario())


# when nobody wants to hear


def test_nothing_is_read_while_nobody_wants_it_or_the_pc_is_off(pages):
    @watched(wanted=[], **FRONT)
    async def nobody(w):
        w.terms = [{"id": "t1", "command": "npm", "viewers": 0}]
        await w.step(60, 6)
        assert w.reads == [] and pages["asked"] == [] and w.told() == []
        w.root.answers["read"] = {"wanted": ["disk"]}
        await w.step(301, 2)
        assert set(w.reads) == {"slow"} and pages["asked"] == []

    @watched(**FRONT)
    async def off(w):
        w.root.event("off")
        await asyncio.sleep(0.1)
        w.reads.clear()
        await w.step(300, 3)
        assert w.reads == [] and w.told() == []

    nobody()
    off()


def test_without_the_parts_that_give_the_figures_nothing_breaks():
    async def scenario():
        async with World(areas={"push": push}) as w:
            w.root.answers |= {"read": {"wanted": WANTED}, "notice": True}
            await asyncio.sleep(0.1)
            for _ in range(3):
                w.later(301)
                await asyncio.sleep(0.1)
            assert w.root.of("notice") == [] and w.root.of("read")

    asyncio.run(scenario())

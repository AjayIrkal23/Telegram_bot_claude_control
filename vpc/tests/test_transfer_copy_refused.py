"""From one PC to the other (contracts 22.6): his files go to no other place, whatever somebody hands over, and every
lock and [Stop] on either side ends it."""

import asyncio
import os
import sys
from pathlib import Path

from test_agent_core_world import eventually

import chatfiles

sys.path.insert(0, str(Path(__file__).with_name("data") / "transfer"))
from both import HOST, Both, between  # noqa: E402
from line import Line, certificate  # noqa: E402

EVIL = f"https://evil.example.com/up/{'a' * 32}"


@between
async def test_files_go_only_to_a_pc_of_the_list(p):
    p.make(x=10)
    wrong = "mercy", "", "evil.example.com", HOST, f"girni.{HOST}", "girni@evil.example.com", EVIL, "GIRNI", "girni\n"
    for to in wrong:
        status, said = await p.hand_over(["x"], to=to)
        assert (status, said["code"]) == (400, "refused"), to
    good = await p.address("x", 10)
    ways = (f"{good}/../../dl/x", f"../{good}", f"{good}?x=1", f"{good}#", f"@evil.example.com/{good}", f"{good}%2f..")
    for up in (EVIL, *ways, "", f"{good}.{good}", f"{good}\r\nHost: evil", good + "é"):
        status, said = await p.hand_over(["x"], up=[up])
        assert (status, said["code"]) == (400, "bad_args"), up
    odd = ({"of": "0"}, {"of": "2001"}, {"of": "-1"}, {"of": "x"}, {"at": "1"}, {"all": ""}, {"all": "٣"})
    for more in (*odd, {"copy": ""}, {"copy": "../x"}, {"copy": "A" * 12}):
        assert (await p.hand_over(["x"], up=[good], **more))[1]["code"] == "bad_args", more
    assert not p.line.heard and not p.w.app.transfers.copies.all and not p.arrived()
    # a word of the query that nobody knows changes nothing: the address is put together from the list alone
    more = {"host": "evil.example.com", "url": EVIL, "addr": "127.0.0.1:1", "peer_ca": "/etc/x", "from": "evil"}
    assert (await p.hand_over(["x"], up=[good], **more))[0] == 200
    await p.over("done")
    assert p.line.heard and b"evil" not in b"".join(p.line.heard)
    # the address and the Origin are those of the PC it goes to, which every PC accepts (contracts 22.6)
    said = b"".join(p.line.heard).lower()
    assert f"origin: https://{HOST}\r\n".encode() in said and b"pc.docketrun.in" not in said


@between
async def test_somebody_elses_copy_is_not_joined(p):
    p.make(x=3_000_000, y=10)
    p.line.slow = 0.02
    await p.hand_over(["x"], copy="c" * 12, of="2")
    p.a = await p.w.browser("laptop", unlocked=True)
    up = [await p.address("y", 10)]
    assert (await p.hand_over(["y"], up=up, copy="c" * 12, of="2", at="1"))[1]["code"] == "refused"
    p.a = await p.w.browser(unlocked=True)
    assert (await p.hand_over(["y"], up=up, copy="c" * 12, of="3", at="1"))[1]["code"] == "refused"
    row = p.w.app.transfers.book.begin("d" * 12, "up", "his upload", "/d", 5)
    assert (await p.hand_over(["y"], up=up, copy="d" * 12))[1]["code"] == "not_found"
    assert row["name"] == "his upload"


@between
async def test_four_copies_at_once_and_no_fifth(p):
    p.make(**{f"f{n}": 10 for n in range(5)})
    for n in range(4):  # each waits for a second file that the page has not handed over yet
        assert (await p.hand_over([f"f{n}"], of="2"))[0] == 200
    status, said = await p.hand_over(["f4"], of="2")
    assert (status, said["code"]) == (400, "busy") and len(p.w.app.transfers.copies.all) == 4


@between
async def test_an_address_of_root_is_never_one_of_a_copy(p):
    p.g.root.acts["rfiles.upload"] = {"result": {"token": "T", "offset": 0}}
    args = {"dir": "/etc", "name": "x", "size": 3, "mtime": 1, "overwrite": False}
    url = (await p.b.signed("rfiles.upload", **args))["data"]["url"]
    about = {"params": {"copy": "0" * 12, "from": "mercy", "of": "1", "all": "3"}, "headers": {"X-Offset": "0"}}
    async with p.g.http.put(f"http://agent{url}", data=b"abc", **about) as answer:
        assert answer.status == 400 and (await answer.json())["code"] == "refused"
    assert not p.g.root.of("stream") and not p.g.app.transfers.book.rows


@between
async def test_a_redirect_is_not_followed(p):
    p.make(x=10, y=10)
    other = await Line(p.cert, f"{p.g.dir}/agent.sock").start()
    for status in (b"301", b"302", b"303", b"307", b"308"):
        where = f"https://{HOST}:{other.port}/up/{'a' * 32}".encode()
        end = b"\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
        p.line.answer = b"HTTP/1.1 " + status + b" X\r\nLocation: " + where + end
        p.line.heard.clear()
        assert (await p.hand_over(["x", "y"]))[0] == 200
        assert (await p.over("failed"))["code"] == "address"
        assert not other.heard and 1 <= len(p.line.heard) <= 2  # and none of the other files is tried either
    await other.stop()


def test_another_certificate_gets_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(chatfiles, "BOOK", tmp_path / "went.json")
    monkeypatch.setenv("VPC_TEST", "1")

    async def run():
        async with Both(tmp_path) as p:
            p.make(x=10)
            nobody, elsewhere = certificate(p.there, HOST), certificate(tmp_path, "evil.example.com")
            # the right name, signed by nobody whom we know; then one that we know, but for another host
            for theirs, known in ((nobody, p.cert), (elsewhere, elsewhere)):
                line = await Line(theirs, f"{p.g.dir}/agent.sock").start()
                p.w.app.config |= {"front": {"addr": f"127.0.0.1:{line.port}"}, "peer_ca": str(known)}
                assert (await p.hand_over(["x"]))[0] == 200
                assert (await p.over("failed"))["code"] == "certificate", theirs.name
                assert not line.heard  # not even the address was said
                await line.stop()
            monkeypatch.delenv("VPC_TEST")  # outside the tests no setting names an authority of its own
            p.w.app.config |= {"front": {"addr": f"127.0.0.1:{p.line.port}"}, "peer_ca": str(p.cert)}
            await p.hand_over(["x"])
            assert (await p.over("failed"))["code"] == "certificate"
            assert not p.line.heard

    asyncio.run(run())


@between
async def test_lock_everything_on_either_side_ends_it(p):
    for side in ("here", "there"):
        made = p.make(**{f"{side}{n}": 3_000_000 for n in range(4)})
        p.line.slow = 0.02
        await p.hand_over(list(made))
        await eventually(lambda: p.row()["done"] > 500_000)
        (p.w if side == "here" else p.g).root.event("lock_all")
        row = await p.over("cancelled" if side == "here" else "failed")
        assert row.get("code") == (None if side == "here" else "stopped")
        assert not p.w.app.transfers.copies.all and row["files_done"] < 4
        await eventually(lambda: not p.g.app.transfers._running)
        heard = len(p.line.heard)
        await asyncio.sleep(1.5)  # longer than the pause before another try
        assert len(p.line.heard) == heard
        if side == "here":  # girni's own addresses would still be good
            p.a = await p.w.browser(unlocked=True)


@between
async def test_he_can_stop_it_on_either_side(p):
    for side, page, id in (("here", p.a, "a" * 12), ("there", p.b, "b" * 12)):
        made = p.make(**{f"{side}{n}": 3_000_000 for n in range(4)})
        p.line.slow = 0.02
        await p.hand_over(list(made), copy=id)
        await eventually(lambda id=id: p.row()["done"] > 500_000 and (p.row(p.g) or {}).get("id") == id)
        assert (await page.req("transfers.cancel", id=id))["ok"]
        row = await p.over("cancelled" if side == "here" else "failed")
        assert row.get("code") == (None if side == "here" else "stopped")
        await eventually(lambda: not p.g.app.transfers._running)
        if side == "there":
            assert not [name for name in os.listdir(p.there) if name.startswith(".there")]  # its parts are gone
        heard = len(p.line.heard)
        await asyncio.sleep(1.5)
        assert len(p.line.heard) == heard and not p.g.app.transfers._running
    # whatever mercy would still send: no other file of a copy that he has stopped on girni is taken there
    about = {"params": {"copy": "b" * 12, "from": "mercy", "of": "4", "all": "3"}, "headers": {"X-Offset": "0"}}
    about["data"] = b"abc"
    async with p.g.http.put(f"http://agent/up/{await p.address('late', 3)}", **about) as answer:
        assert answer.status == 400 and (await answer.json())["extra"] == {"reason": "stopped"}
    assert "late" not in p.arrived()


@between
async def test_a_stranger_cannot_write_into_the_list_of_the_target(p):
    """What comes with a file only stands in the list, and only for a PC of ours."""
    mine = {"copy": "0" * 12, "from": "mercy", "of": "1", "all": "3"}
    for wrong in ({"copy": "x"}, {"from": "evil"}, {"from": "girni"}, {"from": ""}, {"of": "-1"}, {"all": "9" * 30}):
        url = await p.address("x", 3)
        about = {"data": b"abc", "params": mine | wrong, "headers": {"X-Offset": "0"}}
        async with p.g.http.put(f"http://agent/up/{url}", **about) as answer:
            assert answer.status == 400, wrong
    assert not p.g.app.transfers.book.rows and not p.arrived()

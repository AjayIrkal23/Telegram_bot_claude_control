"""The topic `transfers`, stopping, clearing, a restart (contracts 10.3, 10.4, 22.1)."""

import asyncio
import json
import os

import pytest
from test_agent_core_transfer import DATA, cut_after, file_args, get, put
from test_agent_core_world import World, eventually, in_world

import chatfiles
from vpc.agent.areas import files, transfers

AREAS = {"files": files, "transfers": transfers}
ROW = {"id", "dir", "name", "folder", "state", "via", "started"}


@pytest.fixture(autouse=True)
def book(tmp_path, monkeypatch):
    monkeypatch.setattr(chatfiles, "BOOK", tmp_path / "went.json")
    monkeypatch.setattr(transfers, "CHAT", 0.3)


async def watch(b, **args):
    b.number += 1
    number = b.number
    await b.send(t="sub", id=number, topic="transfers", args=args)

    async def rows(fits=lambda rows: True):
        while True:
            found = (await b.until(lambda m: m["t"] == "ev" and m["id"] == number))["data"]["rows"]
            if fits(found):
                return found

    return rows


def parts(w):
    return [name for name in os.listdir(w.dir) if name.endswith(".vpc-part")]


@in_world(areas=AREAS)
async def test_an_upload_that_is_cut_and_goes_on_is_one_row(w):
    b = await w.browser(unlocked=True)
    rows = await watch(b)
    assert await rows() == []
    answer = (await b.req("files.upload", **file_args(w)))["data"]
    await cut_after(w, answer["url"], 0, DATA[:1_000_000])
    (row,) = await rows(lambda found: found and found[0]["state"] == "waiting")
    assert set(row) == ROW | {"size", "done", "device"}
    assert (row["id"], row["dir"], row["name"], row["folder"]) == (answer["id"], "up", "a b.bin", w.dir)
    assert (row["done"], row["size"], row["via"], row["device"]) == (1_000_000, len(DATA), "app", "Ajay's phone")
    again = (await b.req("files.upload", **file_args(w)))["data"]
    assert again["id"] == answer["id"] and again["offset"] == 1_000_000
    await put(w, again["url"], DATA[1_000_000:], 1_000_000)
    (row,) = await rows(lambda found: found[0]["state"] == "done")
    assert row["done"] == len(DATA) and row["ended"] >= row["started"]
    other = (await b.req("files.upload", **file_args(w, "a b.bin", mtime=5, overwrite=True)))["data"]
    assert other["id"] != answer["id"]  # another file of that name is another row


@in_world(areas=AREAS)
async def test_one_that_is_stopped_leaves_nothing_and_cannot_go_on(w):
    b = await w.browser(unlocked=True)
    rows = await watch(b)
    answer = (await b.req("files.upload", **file_args(w)))["data"]
    reader, writer = await asyncio.open_unix_connection(f"{w.dir}/agent.sock")
    writer.write(
        f"PUT {answer['url']} HTTP/1.1\r\nHost: agent\r\nX-Offset: 0\r\nContent-Length: {len(DATA)}\r\n\r\n".encode()
        + DATA[:500_000]
    )
    await rows(lambda found: found and found[0]["done"] == 500_000)
    assert parts(w)
    assert (await b.req("transfers.cancel", id=answer["id"]))["ok"]
    assert not parts(w) and not w.app.transfers._running
    (row,) = await rows(lambda found: found[0]["state"] != "running")
    assert row["state"] == "cancelled" and row["ended"]
    assert not w.app.transfers._tokens  # its address is over too
    assert (await b.req("transfers.cancel", id=answer["id"]))["code"] == "not_found"
    assert (await b.req("transfers.cancel", id="0" * 12))["code"] == "not_found"
    waits = (await b.req("files.upload", **file_args(w, "waits")))["data"]
    await cut_after(w, waits["url"], 0, DATA[:1000])
    await eventually(lambda: not w.app.transfers._running)
    assert parts(w)
    assert (await b.req("transfers.cancel", id=waits["id"]))["ok"] and not parts(w)
    writer.close()


@in_world(areas=AREAS)
async def test_the_rest_of_an_upload_is_kept_for_a_day(w):
    b = await w.browser(unlocked=True)
    answer = (await b.req("files.upload", **file_args(w)))["data"]
    await cut_after(w, answer["url"], 0, DATA[:1000])
    await eventually(lambda: not w.app.transfers._running)
    w.later(86400 - 100)
    await w.app.transfers.tidy()
    assert parts(w) and w.app.transfers.book.shown([])[0]["state"] == "waiting"
    w.later(200)
    await eventually(lambda: not parts(w))  # the area looks by itself
    assert w.app.transfers.book.shown([])[0]["state"] == "cancelled"


def test_the_list_after_a_restart(tmp_path):
    async def run():
        async with World(areas=AREAS) as w:
            b = await w.browser(unlocked=True)
            done = (await b.req("files.upload", **file_args(w, "done", size=3)))["data"]
            await put(w, done["url"], b"abc")
            answer = (await b.req("files.upload", **file_args(w)))["data"]
            reader, writer = await asyncio.open_unix_connection(f"{w.dir}/agent.sock")
            head = f"PUT {answer['url']} HTTP/1.1\r\nHost: agent\r\nX-Offset: 0\r\nContent-Length: {len(DATA)}\r\n\r\n"
            writer.write(head.encode() + DATA[:600_000])
            await eventually(lambda: w.app.transfers.book.rows.get(answer["id"], {}).get("done") == 600_000)
            await w.app.transfers.book.save()  # while it runs; then the agent dies
            kept = json.loads(open(f"{w.dir}/transfers.json").read())
            assert "/up/" not in json.dumps(kept) and answer["url"][4:] not in json.dumps(kept)
            await w.restart()
            b = await w.browser(unlocked=True)
            rows = await (await watch(b))()
            assert [(row["name"], row["state"], row["done"]) for row in rows] == [
                ("a b.bin", "waiting", 600_000),
                ("done", "done", 3),
            ]
            again = (await b.req("files.upload", **file_args(w)))["data"]
            assert (again["offset"], again["id"]) == (600_000, answer["id"])
            assert (await put(w, again["url"], DATA[600_000:], 600_000))[0] == 200
            assert [row["state"] for row in w.app.transfers.book.shown([])] == ["done", "done"]
            writer.close()

    asyncio.run(run())


@in_world(areas=AREAS)
async def test_downloads_a_zip_and_what_vpc_root_sends(w):
    b = await w.browser(unlocked=True)
    os.mkdir(f"{w.dir}/docs")
    with open(f"{w.dir}/docs/x.bin", "wb") as file:
        file.write(DATA)
    one = (await b.req("files.download", items=[f"{w.dir}/docs/x.bin"]))["data"]
    zipped = (await b.req("files.download", items=[f"{w.dir}/docs"]))["data"]
    assert set(one) == {"url", "name", "id"}
    assert (await get(w, one["url"]))[2] == DATA and (await get(w, zipped["url"]))[0] == 200

    async def carry(message, reader, writer):
        writer.write(b"root:x")

    w.root.answers["stream"], w.root.streams["stream"] = {"size": 6}, carry
    w.root.acts["rfiles.download"] = {"result": {"token": "R", "name": "shadow"}}
    root = (await b.signed("rfiles.download", items=["/etc/shadow"]))["data"]
    assert set(root) == {"url", "name", "id"} and (await get(w, root["url"]))[2] == b"root:x"
    await eventually(lambda: not w.app.transfers._running)  # the browser has its last byte a moment before
    by_id = {row["id"]: row for row in w.app.transfers.book.shown([])}
    assert {id: (row["name"], row["folder"], row["state"]) for id, row in by_id.items()} == {
        root["id"]: ("shadow", "/etc", "done"),
        zipped["id"]: ("docs.zip", w.dir, "done"),
        one["id"]: ("x.bin", f"{w.dir}/docs", "done"),
    }
    assert by_id[one["id"]]["size"] == by_id[one["id"]]["done"] == len(DATA)
    assert "size" not in by_id[zipped["id"]] and by_id[zipped["id"]]["done"] > 0  # a zip has no size before its end
    assert by_id[root["id"]]["root"] is True


@in_world(areas=AREAS)
async def test_a_download_that_breaks_waits_and_a_zip_has_failed(w):
    b = await w.browser(unlocked=True)
    os.mkdir(f"{w.dir}/docs")
    with open(f"{w.dir}/docs/x.bin", "wb") as file:
        file.write(os.urandom(20_000_000))
    for items, state, code in (([f"{w.dir}/docs/x.bin"], "waiting", None), ([f"{w.dir}/docs"], "failed", "cut")):
        answer = (await b.req("files.download", items=items))["data"]
        reader, writer = await asyncio.open_unix_connection(f"{w.dir}/agent.sock")
        writer.write(f"GET {answer['url']} HTTP/1.1\r\nHost: agent\r\n\r\n".encode())
        await reader.read(1000)
        writer.close()
        await eventually(lambda: not w.app.transfers._running)
        row = next(row for row in w.app.transfers.book.shown([]) if row["id"] == answer["id"])
        assert (row["state"], row.get("code")) == (state, code)
    w.later(901)
    await w.app.transfers.tidy()
    assert {row["state"] for row in w.app.transfers.book.shown([])} == {"cancelled", "failed"}


@in_world(areas=AREAS)
async def test_what_went_through_the_chat_stands_there_too_until_he_clears_the_list(w):
    b = await w.browser(unlocked=True)
    rows = await watch(b)
    assert await rows() == []
    theirs = {
        "id": "c1",
        "dir": "up",
        "name": "Photo.jpg",
        "folder": "/d",
        "size": 5,
        "done": 5,
        "state": "done",
        "via": "chat",
        "device": None,
        "started": 100,
        "ended": 101,
        "key": "secret",
    }
    chatfiles.BOOK.write_text(json.dumps({"rows": [theirs]}))
    (row,) = await rows(lambda found: found)  # nobody tells the agent: it looks again and again
    assert row == {key: value for key, value in theirs.items() if key not in ("key", "device")}
    answer = (await b.req("files.upload", **file_args(w, size=3)))["data"]
    await put(w, answer["url"], b"abc")
    waits = (await b.req("files.upload", **file_args(w, "waits")))["data"]
    await cut_after(w, waits["url"], 0, DATA[:1000])
    assert [row["name"] for row in await rows(lambda found: len(found) == 3)] == ["waits", "a b.bin", "Photo.jpg"]
    assert (await b.req("transfers.clear"))["ok"]
    assert [row["name"] for row in await rows(lambda found: len(found) < 3)] == ["waits"]
    assert json.loads(chatfiles.BOOK.read_text())["rows"]  # the bot needs its own book
    live = await watch(b, live=True)
    assert [row["name"] for row in await live()] == ["waits"]


@in_world(areas=AREAS)
async def test_the_topic_is_silent_while_nothing_happens_and_needs_the_unlock(w):
    b = await w.browser(unlocked=True)
    await (await watch(b))()
    await b.nothing(lambda m: m["t"] == "ev", 2.5)
    locked = await w.browser("laptop")
    assert (await locked.ask("sub", topic="transfers", args={}))["code"] == "locked"
    assert (await locked.req("transfers.clear"))["code"] == "locked"
    assert (await locked.req("transfers.cancel", id="x"))["code"] == "locked"

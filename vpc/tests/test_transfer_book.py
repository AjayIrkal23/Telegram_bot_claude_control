"""The book behind the topic `transfers`: how much it keeps, what it may delete, what never stands in it;
and files.room (contracts 22.1)."""

import json
from unittest.mock import patch

import pytest
from test_agent_core_world import in_world

import chatfiles
from vpc.agent.areas import files, transfers
from vpc.agent.transferbook import drop_part
from vpc.common.files import Upload
from vpc.common.protocol import VpcError

AREAS = {"files": files, "transfers": transfers}


@pytest.fixture(autouse=True)
def book(tmp_path, monkeypatch):
    monkeypatch.setattr(chatfiles, "BOOK", tmp_path / "went.json")


@in_world(areas=AREAS)
async def test_the_list_stays_small(w):
    book = w.app.transfers.book
    waits = book.begin("w", "up", "waits", "/d", 1)
    book.end(waits, "waiting")
    for n in range(300):
        book.end(book.begin(f"{n:012x}", "up", f"f{n}", "/d", 1), "done")
    await book.save()
    kept = json.loads(open(f"{w.dir}/transfers.json").read())["rows"]
    assert len(kept) == 200 and kept[0]["name"] == "waits" and kept[-1]["name"] == "f299"
    assert len(book.shown([])) == 60 and book.shown([])[0]["name"] == "waits"


@in_world(areas=AREAS)
async def test_an_upload_that_fails_in_no_foreseen_way_says_so_in_words(w):
    b = await w.browser(unlocked=True)
    answer = (await b.req("files.upload", dir=w.dir, name="a.bin", size=3, mtime=1, overwrite=False))["data"]
    with patch.object(Upload, "finish", side_effect=ZeroDivisionError):
        async with w.http.put(f"http://agent{answer['url']}", data=b"abc", headers={"X-Offset": "0"}) as heard:
            told = await heard.json()
    assert told["code"] == "failed"
    assert told["msg"] == f"Something went wrong on {w.app.pc}. The log of vpc-agent says what."
    row = w.app.transfers.book.rows[answer["id"]]
    assert (row["state"], row["code"]) == ("failed", "failed")


@in_world(areas=AREAS)
async def test_room(w):
    b = await w.browser(unlocked=True)
    found = (await b.req("files.room", path=w.dir))["data"]
    assert set(found) == {"free", "total"} and 0 < found["free"] <= found["total"]
    assert (await b.req("files.room", path=f"{w.dir}/none"))["extra"]["reason"] == "gone"
    assert (await b.req("files.room", path="etc"))["code"] == "bad_args"


def test_a_part_file_is_the_only_thing_that_is_ever_deleted(tmp_path):
    """The book lies in a file. Whatever stands in it, no other file of his goes."""
    mine, link = tmp_path / "report.pdf", tmp_path / "x.vpc-part"
    mine.write_text("x")
    link.symlink_to(mine)
    for path in (mine, link, tmp_path / "none.vpc-part", tmp_path):
        drop_part(str(path))
    assert mine.exists() and link.is_symlink()


@in_world(areas=AREAS)
async def test_a_password_in_a_signed_action_reaches_no_list_and_no_log(w):
    """vpc-root's answers for files go through the same place as those for every signed action."""
    b = await w.browser(unlocked=True)
    w.root.acts["net.wifi.join"] = {"result": {}}
    w.root.acts["rfiles.upload"] = VpcError("refused", "No.")
    await b.signed("net.wifi.join", ssid="Home", password="hunter2-secret")
    await b.signed("rfiles.upload", dir="/etc", name="x", size=1, mtime=1, overwrite=False, password="hunter2-secret")
    await w.app.transfers.book.save()
    told = json.dumps(
        [w.root.lines(), w.app.jobs.rows(), w.app.transfers.book.shown([]), open(f"{w.dir}/transfers.json").read()]
    )
    assert "hunter2" not in told

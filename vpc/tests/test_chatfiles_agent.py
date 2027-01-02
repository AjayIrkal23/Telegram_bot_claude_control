"""Looking through the files of this PC from the chat, and the folders that take files from it, through the real agent
(contracts 9, 22.4, 22.5): chat_files and chat.folder."""
import asyncio
import json
import os
import re
import shutil
from pathlib import Path

from test_agent_core_chat import chat
from test_agent_core_world import World
from test_chatfiles_world import here  # noqa: F401

import chatfiles
from vpc.agent.areas import chatfiles as area
from vpc.agent.context import VpcError
from vpc.tests.fixtures.rootlab import PIN, browser, lab, scenario, telegram  # noqa: F401


def test_without_his_yes_there_is_nothing(here):
    async def work(w):
        w.yes()
        page = await w.find("Downloads")
        file = next(row["id"] for row in page["rows"] if row["type"] == "file")
        await w.ask("mark", id=file)
        w.no()
        for do in ("open", "mark", "clear", "send", "nonsense"):
            for more in ({}, {"id": page["id"]}, {"id": file, "chat": 1}):
                assert await w.ask(do, **more) == {"until": None}
        w.yes()                                             # another yes: words and marks of the first mean nothing
        for given in (page["id"], file, str(w.home), "../..", 5, [], ""):
            for do in ("open", "mark"):
                assert await w.ask(do, id=given) == {"error": "That list is from before."}
        home = (await w.ask("open"))["rows"][0]["id"]
        w.yes()                                             # also when nobody has asked between the two
        assert await w.ask("open", id=home) == {"error": "That list is from before."}
        assert (await w.ask("open"))["marked"] == {"n": 0, "bytes": 0}
        assert "error" in await w.ask("send", chat=1)
        w.root.answers["read"] = VpcError("failed", "It does not answer.")
        assert set(await w.ask("open")) == {"error"}
        assert w.api.asked == []
    here(work)


def test_places_folders_and_pages(here):
    async def work(w):
        (w.home / "Downloads/<b>&.txt").write_text("x")
        for i in range(17):
            (w.home / f"CODE/api/n{i:02}.txt").write_text("x" * i)
        w.yes()
        page = await w.ask("open")
        assert [row["name"] for row in page["rows"] if row["type"] == "dir"] == ["Home", "Downloads", "CODE"]
        assert page["until"] == w.until and page["up"] is None and page["id"] is None and page["pages"] == 1
        assert all(re.fullmatch(r"[\w-]{8}", row["id"]) for row in page["rows"])
        down = await w.find("Downloads")
        assert [(row["name"], row["type"], row["size"]) for row in down["rows"]] == [
            ("deep", "dir", 0), ("<b>&.txt", "file", 1), ("report.pdf", "file", 400)]  # nothing hidden, no link
        assert down["label"] == "Downloads" and down["up"] is None
        assert [row["name"] for row in (await w.find("Home"))["rows"]] == ["CODE", "Downloads", "bot.env"]
        assert (await w.find("Home", "Downloads"))["id"] == down["id"]                          # one word for one path
        deep = await w.find("Downloads", "deep")
        assert deep["label"] == "deep" and deep["up"] == down["id"] and deep["rows"] == []
        api = await w.find("CODE", "api")
        assert (api["pages"], len(api["rows"])) == (3, 8)
        last = await w.ask("open", id=api["id"], page=99)
        assert last["page"] == 2 and [row["name"] for row in last["rows"]] == ["n16.txt"]
        marked = await w.ask("mark", id=last["rows"][0]["id"])
        assert (marked["id"], marked["page"], marked["rows"][0]["marked"]) == (api["id"], 2, True)
        assert marked["marked"] == {"n": 1, "bytes": 16}
        assert (await w.ask("mark", id=marked["rows"][0]["id"]))["marked"] == {"n": 0, "bytes": 0}
        assert "error" in await w.ask("mark", id=api["id"])
        assert "error" in await w.ask("open", id=marked["rows"][0]["id"])
        for page in ("1", 1.5, True):
            assert "error" in await w.ask("open", page=page)
    here(work)


def test_folders_that_he_allows(here):
    async def work(w):
        monkey = Path(w.dir, "chat-folders.json")
        chatfiles.ALLOWED = monkey                          # put back by the fixture
        b = await w.browser(unlocked=True)
        code, down = str(w.home / "CODE"), str(w.home / "Downloads")
        assert (await b.req("chat.folder", path=code, on=True))["data"] == {"folders": [code]}
        assert (await b.req("chat.folder", path=down + "/", on=True))["data"] == {"folders": [code, down]}
        assert (await b.req("chat.folder", path=code, on=True))["data"] == {"folders": [down, code]}
        assert [one["label"] for one in chatfiles.targets()] == ["From Telegram", "Downloads", "CODE"]
        for bad in (".ssh", "Downloads/linked", "/etc", "bot.env", "/nowhere"):
            assert (await b.req("chat.folder", path=str(w.home / bad), on=True))["code"] == "refused", bad
        os.rename(code, code + ".old")                      # one that is gone can still be taken off the list
        assert (await b.req("chat.folder", path=code, on=False))["data"] == {"folders": [down]}
        w.root.unlocked.clear()
        assert (await b.req("chat.folder", path=code, on=True))["code"] == "locked"
        assert json.loads(monkey.read_text()) == {"folders": [down]}
        assert {line["detail"]["act"] for line in w.root.lines()} == {"chat.folder"}
    here(work)


def test_a_damaged_list_of_folders_is_written_anew(here):
    async def work(w):
        file = Path(w.dir, "chat-folders.json")
        b = await w.browser(unlocked=True)
        code = str(w.home / "CODE")
        for damaged in ("[]", "5", '{"folders": 5}', '{"folders": [3, null]}', "no JSON"):
            file.write_text(damaged)
            assert (await b.req("chat.folder", path=code, on=True))["data"] == {"folders": [code]}, damaged
            assert json.loads(file.read_text()) == {"folders": [code]}
    here(work)


def test_every_device_sees_how_long_it_lasts(here):
    async def work(w):
        phone, laptop = await w.browser(unlocked=True), await w.browser("laptop", unlocked=True)

        async def both() -> list:
            answers = await asyncio.gather(phone.req("chat.files"), laptop.req("chat.files"))
            return [answer["data"] for answer in answers]
        assert await both() == [{"until": None}] * 2
        w.yes()
        lines = len(w.root.lines())
        assert await both() == [{"until": w.until}] * 2                                         # and not the word of it
        w.taken_back()
        assert await both() == [{"until": None}] * 2 and len(w.root.lines()) == lines
        w.root.answers["read"] = VpcError("failed", "It does not answer.")
        assert (await phone.req("chat.files"))["code"] == "failed"                              # no "no" that is a guess
        w.root.unlocked.clear()
        assert (await phone.req("chat.files"))["code"] == "locked"
    here(work)


@scenario
async def test_a_restart_of_vpc_root_ends_it_and_the_agent_says_so(lab, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    async with lab() as it:
        w = World(areas={"chatfiles": area}, root_socket=str(it.folder / "root.sock"))
        await w.app.start()

        async def until():
            return (await area.HANDLERS["chat.files"](w.app.ctx, {}))["until"]
        try:
            it.core.emit = lambda event: None
            phone = await it.ready()
            given = await phone.act("vpc.chat.files", {"minutes": 60}, seal=phone.seal(pin=PIN))
            assert abs(await until() - given["result"]["until"]) <= 1
            await phone.act("vpc.chat.close")
            assert await until() is None and await chat(w, "chat_files", do="open") == {"ok": {"until": None}}
            await phone.act("vpc.chat.files", {"minutes": 60}, seal=phone.seal(pin=PIN))
            await it.again()
            for _ in range(100):                            # the agent needs a moment to connect again
                try:
                    assert await until() is None
                    break
                except VpcError:
                    await asyncio.sleep(0.1)
            else:
                raise AssertionError("the agent did not come back")
            assert await chat(w, "chat_files", do="open") == {"ok": {"until": None}}
        finally:
            await w.app.stop()
            shutil.rmtree(w.dir)


@scenario
async def test_with_the_real_root_service(lab, tmp_path, monkeypatch):
    """His PIN on the phone opens it for the chat, Lock everything from the chat ends it."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(chatfiles, "BOOK", tmp_path / "went.json")
    async with lab() as it:
        w = World(areas={"chatfiles": area}, root_socket=str(it.folder / "root.sock"))
        await w.app.start()
        try:
            it.core.emit = lambda event: None
            phone = await it.ready()
            assert await chat(w, "chat_files", do="open") == {"ok": {"until": None}}
            given = await phone.act("vpc.chat.files", {"minutes": 5}, seal=phone.seal(pin=PIN))
            page = (await chat(w, "chat_files", do="open"))["ok"]
            assert abs(page["until"] - given["result"]["until"]) <= 1
            assert [row["name"] for row in page["rows"]] == ["Home"]
            home = page["rows"][0]["id"]
            assert "ok" in await chat(w, "chat_files", do="open", id=home)
            assert await chat(w, "lock_all") == {"ok": True}
            assert await chat(w, "chat_files", do="open", id=home) == {"ok": {"until": None}}
            await phone.unlock()
            await phone.act("vpc.chat.files", {"minutes": 5}, seal=phone.seal(pin=PIN))
            assert "error" in await chat(w, "chat_files", do="open", id=home)
            it.pass_time(301)
            assert await chat(w, "chat_files", do="open") == {"ok": {"until": None}}
        finally:
            await w.app.stop()
            shutil.rmtree(w.dir)


def test_the_core_keeps_its_own_commands(here):
    """An area adds commands to the chat's socket; it cannot take one of the core's."""
    async def work(w):
        async def mine(ctx, args):
            return "mine"
        area.CTL["lock_all"] = area.CTL["x"] = mine
        try:
            assert await chat(w, "lock_all") == {"ok": True} and w.root.of("admin")[-1]["cmd"] == "lock_all"
            assert await chat(w, "x") == {"ok": "mine"}
        finally:
            del area.CTL["lock_all"], area.CTL["x"]
        assert "error" in await chat(w, "x")
    here(work)

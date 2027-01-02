"""Every page of the chat with names that nobody expects, against a chat that refuses what Telegram refuses (chatrules.py)."""
import asyncio
import re

import pytest
from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup, WebAppInfo
from telegram.error import BadRequest

import chatrules
import panel
import ui
import views
from agent import mark
from fakeassist import DEVICES, GIRNI, MERCY, STATUS, assist_on
from fakechat import CHATS, FRESH, INFO, OPENED, SESSION, Chat, FakePc, fill, stand
from pcs import PCS

NASTY = ["a<b>&amp;\"'", "x" * 250, " ", "\n\n", "\u202ertl", "👩\u200d👩\u200d👧" * 20, "no utf-8 \udcff", "‹ PCs", "f:mercy:0:x",
         "%s {0}", "\x00\x07", "<b", "-"]


@pytest.fixture
def hostile(monkeypatch):
    """Two PCs on which everything that has a name has a bad one: the PCs, folders, sessions, chats, devices, accounts."""
    monkeypatch.setattr(ui, "ALLOWED", {1})
    found = [FakePc(0, "a very long name: with <colon> & more", True, info=INFO), FakePc(1, "π" * 30, False, info=FRESH)]
    stand(monkeypatch, *found)
    sessions = [{**SESSION, "name": f"rc-{n}", "label": n, "folder": f"/r/{n}", "dead": i % 2 == 1, "tail": n * 30,
                 "url": None if i % 3 else SESSION["url"]} for i, n in enumerate(NASTY)]
    rows = [{**DEVICES["rows"][i % 2], "id": f"{i:016x}", "label": n} for i, n in enumerate(NASTY)]
    for pc, host in zip(found, (MERCY, GIRNI)):
        fill(pc, names=NASTY, running=sessions, session=lambda key: next((s for s in sessions if mark(s["name"]) == key), None),
             chats=[{"id": f"i{i}", "title": n, "mtime": 0} for i, n in enumerate(NASTY)], stop=None, clear=None, whoami="x<y>@z",
             github="a<b", login={"url": None, "screen": "<<<"}, github_login={"code": None, "screen": "<<"}, stop_older=1, targets=[],
             keep_files=None, kept_files=None)
        pc.answers["info"] = {**pc.answers["info"], "account": NASTY[0], "github": "<&"}
        assist_on(pc, host, devices={"browser_door": True, "rows": rows}, chat_files={"until": None},
                  status={**STATUS, "viewers": [{"label": n, "screen": True, "terminal": True} for n in NASTY]})
    return found


def taken_by(data: str) -> None:
    """As the listener does it: a tap on a button that names a PC is taken by the bot of that PC."""
    parts = data.split(":")
    if len(parts) > 1 and (pc := PCS.tagged(parts[1])):
        PCS.me = pc


def test_every_page_with_names_nobody_expects_is_one_that_telegram_takes(hostile):
    """Every button of every page is tapped, breadth first."""
    async def run():
        chat = Chat()
        await chat.command("/start")
        seen, todo = set(), ["h", "va"]
        while todo:
            data = todo.pop(0)
            if (kind := re.sub(r":1\d{9}$", ":now", data)) in seen or data == "z":
                continue
            seen.add(kind)
            taken_by(data)
            popups = await chat.press(data)
            shown = chat.text()
            assert not re.search("did not work|◐", shown), (data, shown)
            assert not re.search("went wrong|from before|had trouble", str(popups)) and all(len(p) <= 200 for p in popups), (data, popups)
            todo += [b.callback_data for b in chat.buttons() if b.callback_data]
        assert len(seen) > 150 and {data.split(":")[0] for data in seen} >= {"m", "l", "p", "n", "s", "x", "y", "ss", "vs", "vd", "vy"}
        for command in ("/projects", "/sessions", "/status", "/lock", "/guard", "/start@somebot now"):
            await chat.command(command)
        await asyncio.gather(*panel.TASKS, return_exceptions=True)

    asyncio.run(run())


def test_a_folder_without_a_visible_name_does_not_cost_the_whole_list(two):
    """Telegram refuses a page for one button without a word: the project list of that PC could not be opened at all."""
    async def run():
        fill(two[0], names=(" ", "api", "\u200b"))
        chat = Chat()
        await chat.command("/start")
        await chat.tap("mercy")
        await chat.tap("Projects")
        assert chat.labels()[:3] == ["(blank name)", "api", "(blank name)"]
        await chat.tap("(blank name)")
        assert "New session" in chat.labels()

    asyncio.run(run())


def test_the_past_chats_that_take_long_are_waited_for_in_sight(two, monkeypatch):
    """Resume reads them again before it starts claude; on a full disk that is seconds, and the page stood still."""
    monkeypatch.setattr(panel, "SOON", 0.01)

    async def run():
        gate = asyncio.Event()

        async def slow(path):
            await gate.wait()
            return CHATS

        fill(two[0], chats=slow, open_chat=OPENED)
        chat = Chat()
        await chat.command("/start")
        tap = asyncio.create_task(chat.press(f"c:mercy:{mark('api')}:{mark('id0')}"))
        await chat.until(lambda: "◐" in chat.text() and "api" in chat.text())
        gate.set()
        await tap
        assert "● Resumed" in chat.text() and two[0].did("open_chat") == [{"path": "/r/api", "chat": "id0"}]

    asyncio.run(run())


def test_a_page_that_failed_leads_back_to_where_there_is_something():
    text, rows = views.broke(None, "a < b", "va")
    assert "a &lt; b" in text and [b.callback_data for row in rows for b in row] == ["va", "h"]
    text, rows = views.broke("mercy", "x", "l:mercy:0")
    assert text.startswith("<b>mercy</b>") and [b.callback_data for row in rows for b in row] == ["l:mercy:0", "m:mercy"]


@pytest.mark.parametrize("text, button", [
    ("<b>open", None), ("a & b", None), ("<b>a</i>", None), ("<br>", None), ("", None), ("<b> </b>", None), ("x" * 4097, None),
    ("👍" * 2049, None), ("x", Btn(" ", callback_data="h")), ("x", Btn("x", callback_data="π" * 33)),
    ("x", Btn("x", web_app=WebAppInfo("http://pc.docketrun.in/tg/"))), ("x", Btn("x", url="nowhere")), ("x", Btn("x"))])
def test_the_chat_of_the_tests_refuses_what_telegram_refuses(text, button):
    with pytest.raises(BadRequest):
        chatrules.check(text, button and InlineKeyboardMarkup([[button]]), True)


def test_the_chat_of_the_tests_takes_what_telegram_takes():
    keys = InlineKeyboardMarkup([[Btn("x", callback_data="π" * 32), Btn("x", web_app=WebAppInfo(f"https://{MERCY}/tg/?pc=a%20b"))]])
    chatrules.check("<b>a &lt; b</b> <tg-time unix=\"1\" format=\"r\">now</tg-time>\n" + "x" * 4000, keys, True)
    chatrules.check("a & b < c", None, False)

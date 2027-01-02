"""The one panel: /start, your PCs filled in as they answer, slow and late answers, what Telegram refuses, a restart."""
import asyncio
import json

from telegram.error import RetryAfter, TimedOut

import panel
import ui
from fakechat import FRESH, INFO, Chat, FakePc, stand


def test_start_shows_the_panel_at_once_and_fills_in_each_pc(two):
    async def run():
        gate = asyncio.Event()

        async def slowly():
            await asyncio.wait_for(gate.wait(), 5)
            return FRESH

        two[1].answers["info"] = lambda: slowly()
        chat = Chat()
        task = asyncio.create_task(chat.command("/start"))
        await chat.until(lambda: "mercy" in chat.labels() and "asking girni" in chat.text())
        assert chat.labels() == ["mercy", "girni"]           # already usable while girni is asked
        gate.set()
        await task
        assert chat.labels() == ["mercy", "girni", "Face Guard", "↻ Refresh"] and "asking" not in chat.text()
        assert "2 sessions · 19 of 31 GB free" in chat.text() and "Not logged in to Claude or GitHub" in chat.text()
        await asyncio.gather(*panel.TASKS)
        assert len(chat.bot_messages()) == 1 and chat.his_messages() == []

    asyncio.run(run())


def test_with_one_pc_that_does_not_answer_there_is_no_card(monkeypatch):
    monkeypatch.setattr(ui, "ALLOWED", {1})
    alone = FakePc(0, "mercy", True)
    stand(monkeypatch, alone)

    async def run():
        chat = Chat()
        await chat.command("/start")
        assert chat.labels() == ["↻ Check again"] and "No PC answers" in chat.text() and "mercy does not answer." in chat.text()
        alone.answers["info"] = RuntimeError("no module named x")
        await chat.tap("Check again")
        assert chat.labels() == ["↻ Check again"] and "✕ mercy: no module named x" in chat.text()
        alone.answers["info"] = INFO
        await chat.tap("Check again")
        assert chat.labels() == ["mercy", "↻ Check again"] and "Which PC?" in chat.text()

    asyncio.run(run())


def test_start_again_moves_the_one_panel_to_the_bottom(two):
    async def run():
        chat = Chat()
        await chat.command("/start")
        first = chat.panel_id
        await chat.command("/start")
        await asyncio.gather(*panel.TASKS)
        assert chat.panel_id > first and first not in chat.messages
        assert len(chat.bot_messages()) == 1 and chat.his_messages() == []
        sent = [text for kind, text in chat.history if kind == "send"]
        assert sent.count("Removing the old keyboard.") == 1  # once, and the message itself is gone again

    asyncio.run(run())


def test_an_old_panel_that_cannot_be_deleted_loses_its_buttons(two):
    async def run():
        chat = Chat()
        await chat.command("/start")
        first = chat.panel_id
        chat.messages[first].old = True                      # older than 48 hours
        await chat.command("/start")
        assert chat.messages[first].markup is None and "old message" in chat.text(first)
        assert chat.panel_id != first

    asyncio.run(run())


def test_a_slow_answer_never_lands_on_a_newer_page(two):
    async def run():
        chat, gate, asked = Chat(), asyncio.Event(), []
        await chat.command("/start")

        async def slowly():
            await asyncio.wait_for(gate.wait(), 5)
            return INFO

        def info():                                          # the first one that asks waits, a later one is answered
            asked.append(1)
            return slowly() if len(asked) == 1 else INFO

        two[0].answers["info"] = info
        home = chat.panel_id
        slow = asyncio.create_task(chat.press("m:mercy"))
        await chat.until(lambda: len(asked) == 1)
        await chat.press("h", home)                          # he changes his mind
        assert "Your PCs" in chat.text()
        gate.set()
        await slow
        assert "Your PCs" in chat.text() and "Claude:" not in chat.text()

    asyncio.run(run())


def test_a_slow_pc_shows_that_it_is_asked(two, monkeypatch):
    monkeypatch.setattr(panel, "SOON", 0.05)

    async def run():
        chat = Chat()
        await chat.command("/start")

        async def slowly():
            await asyncio.sleep(0.3)
            return FRESH

        two[1].answers["info"] = lambda: slowly()
        two[1].here = True                                   # the tap moves the chat to girni's bot, which draws the page
        await chat.tap("girni")
        assert any(kind == "edit" and "◐ Asking girni" in text for kind, text in chat.history)
        assert "Claude: ○ not logged in" in chat.text()

    asyncio.run(run())


def test_refresh_says_what_it_found_and_an_unchanged_page_is_no_error(two):
    async def run():
        chat = Chat()
        await chat.command("/start")
        await chat.tap("mercy")
        assert await chat.tap("Refresh") == ["Nothing new"]
        two[0].answers["info"] = {**INFO, "busy": 80}
        assert await chat.tap("Refresh") == ["Updated"]
        assert "CPU  ████████░░  80 %" in chat.text()

    asyncio.run(run())


def test_a_panel_that_is_gone_or_too_old_to_edit_comes_again_at_the_bottom(two):
    async def run():
        chat = Chat()
        await chat.command("/start")
        first = chat.panel_id
        data = chat.button("mercy").callback_data
        kept = chat.messages.pop(first)                      # deleted on another device
        chat.messages[first] = kept
        chat.fail["edit_message_text"] = [__import__("telegram").error.BadRequest("Message can't be edited")]
        await chat.press(data)
        assert chat.panel_id > first and "● mercy" in chat.text()

    asyncio.run(run())


def test_telegram_asking_to_slow_down_is_waited_out(two):
    async def run():
        chat = Chat()
        await chat.command("/start")
        chat.fail["edit_message_text"] = [RetryAfter(0), TimedOut()]
        popups = await chat.tap("mercy")
        assert "● mercy" in chat.text() and popups == ["Telegram asks to slow down. One moment."]

    asyncio.run(run())


def test_after_a_restart_the_bot_still_knows_its_panel_and_the_pc(two):
    async def run():
        two[0].answers["projects"] = {"root": "/r", "names": ["alpha", "beta"]}
        chat = Chat()
        await chat.command("/start")
        await chat.tap("mercy")
        before = chat.panel_id
        saved = json.loads(panel.STATE.read_text())["1"]
        assert saved["message"] == before and saved["pc"] == "mercy"
        chat.restart()
        await chat.type("alp")                               # still a search on mercy, in the same message
        assert chat.panel_id == before and "1 of 2 folders" in chat.text() and two[1].did("projects") == []
        chat.restart()
        await chat.command("/start")
        assert before not in chat.messages and len(chat.bot_messages()) == 1

    asyncio.run(run())


def test_typed_words_search_the_pc_he_is_on_and_disappear(two):
    async def run():
        two[1].answers["projects"] = {"root": "/r", "names": ["PPL_COUNT", "other"]}
        chat = Chat()
        await chat.command("/start")
        await chat.type("ppl")                               # no PC chosen yet
        assert "Tap a PC first" in chat.text() and chat.his_messages() == [] and two[1].did("projects") == []
        two[1].here = True
        await chat.tap("girni")
        await chat.type("ppl")
        assert chat.labels()[0] == "PPL_COUNT" and "other" not in chat.labels()
        await chat.type("zzz")
        assert "No folder matches" in chat.text() and "All projects" in chat.labels()
        assert chat.his_messages() == [] and len(chat.bot_messages()) == 1 and two[0].did("projects") == []

    asyncio.run(run())


def test_a_search_moves_the_panel_down_when_something_arrived_under_it(two):
    async def run():
        two[0].answers["projects"] = {"root": "/r", "names": ["alpha"]}
        chat = Chat()
        await chat.command("/start")
        await chat.tap("mercy")
        first = chat.panel_id
        await chat.type("a")
        await chat.type("al")
        assert chat.panel_id == first                        # his own words, removed again, move nothing
        chat._add("Face Guard alert", None, old=False, fixed=False, mine=False, kw={})
        await chat.type("alp")
        assert chat.panel_id > first and first not in chat.messages and "alpha" in chat.labels()

    asyncio.run(run())


def test_a_stranger_gets_nothing(two, monkeypatch):
    monkeypatch.setattr(ui, "ALLOWED", {7})

    async def run():
        chat = Chat()
        await chat.command("/start")
        await chat.type("alpha")
        assert [m.text for m in chat.bot_messages()] == [ui.DENY_TEXT] * 2
        data = chat._add("old panel", None, old=False, fixed=False, mine=False, kw={})
        assert await chat.press("m:mercy", data) == await chat.press("fg:unlock", data) == [ui.DENY_TEXT]
        assert two[0].calls == two[1].calls == []

    asyncio.run(run())


def test_buttons_and_keys_of_the_version_before_open_the_panel(two):
    async def run():
        chat = Chat()
        await chat.type("📂 Projects")                       # the old reply keyboard is still on his phone
        await asyncio.gather(*panel.TASKS)
        assert "Your PCs" in chat.text() and len(chat.bot_messages()) == 1
        for old in ("pc:1", "x:rc-api", "s1:rc-api", "acct:switch:1", "gh:1", "c:5:1"):
            assert await chat.press(old) == ["That button is from before. Here is the first page."]
            assert "Your PCs" in chat.text()
        for gone in ("p:1766400000:0", "o:1766400001:3", "m:gurni"):       # in the form of today, about a PC that is not there
            assert await chat.press(gone) == ["That PC is not in your list any more."]
            assert "Your PCs" in chat.text()
        assert {op for pc in two for op, _ in pc.calls} == {"info"}

    asyncio.run(run())

"""Sessions in the chat: output and stop, a start that he leaves or that fails, a PC that goes away, the size of buttons."""
import asyncio
from dataclasses import replace

import session_ui
from agent import mark
from fakechat import OPENED, SESSION, Chat, fill, on_projects
from pcs import PCS
from session_views import screen_text


def test_sessions_output_and_a_stop_that_needs_a_second_tap(two):
    async def run():
        gate = asyncio.Event()

        async def stopping():
            await asyncio.wait_for(gate.wait(), 5)

        ended = {"name": "rc-old", "folder": "/r/old", "label": "old", "dead": True}
        two[0].answers |= {"running": [SESSION, ended], "session": lambda key: SESSION if key == mark("rc-api") else None,
                           "stop": lambda names: stopping()}
        chat = Chat()
        await chat.command("/start")
        await chat.tap("mercy")
        await chat.tap("Sessions")
        assert chat.labels() == ["● api", "○ old (ended)", "Clear ended", "‹ mercy", "↻ Refresh"] and "1 running. Tap one." in chat.text()
        await chat.tap("● api")
        await chat.tap("Output")
        assert "<pre>&gt; hello\n⏺ Done.  right</pre>" in chat.messages[chat.panel_id].text   # no box lines, no wide gaps
        await chat.tap("‹ api")
        await chat.tap("Stop")
        assert "Stop this session?" in chat.text() and two[0].did("stop") == []
        assert chat.button("Stop it").api_kwargs == {"style": "danger"}
        panel_id, yes = chat.panel_id, chat.button("Stop it").callback_data
        first = asyncio.create_task(chat.press(yes))
        await chat.until(lambda: two[0].did("stop") and "◐ Stopping…" in chat.text())
        second = asyncio.create_task(chat.press(yes, panel_id))
        await chat.until(lambda: "Already stopping it." in chat.toasts)
        gate.set()
        await asyncio.gather(first, second)
        assert two[0].did("stop") == [{"names": ["rc-api"]}] and "✓ Stopped." in chat.text() and chat.notes() == []
        await chat.press(f"s:mercy:{mark('rc-gone')}")       # a button of a session that has ended since
        assert chat.toasts[-1] == "That session has ended." and "Tap one." in chat.text()

    asyncio.run(run())


def test_clear_takes_what_has_ended_off_the_list_and_never_stops_one(two):
    async def run():
        ended = [{"name": f"rc-{n}", "folder": f"/r/{n}", "label": n, "dead": True} for n in ("old", "web")]
        there = [SESSION, *ended]
        two[0].answers |= {"running": lambda: list(there), "clear": lambda names: there.__setitem__(slice(None), [s for s in there if s["name"] not in names]),
                           "session": lambda key: {**next(s for s in there if mark(s["name"]) == key), "since": 0, "url": None, "tail": ""}}
        chat = Chat()
        await chat.command("/start")
        await chat.tap("mercy")
        await chat.tap("Sessions")
        await chat.tap("○ old")
        old = chat.button("Clear").callback_data
        await chat.tap("Clear")                              # this one alone
        assert two[0].did("clear") == [{"names": ["rc-old"]}] and chat.labels()[:3] == ["● api", "○ web (ended)", "Clear ended"]
        await chat.tap("Clear ended")
        assert two[0].did("clear")[1:] == [{"names": ["rc-web"]}] and chat.labels() == ["● api", "‹ mercy", "↻ Refresh"]
        there.append({**ended[0], "dead": False})            # the project was started again, and an old button is tapped
        await chat.press(old)
        assert two[0].did("clear")[2:] == [] and two[0].did("stop") == [] and chat.toasts[-1] == "It runs again, or is gone already."
        assert "● old" in chat.labels()

    asyncio.run(run())


def test_a_start_that_he_has_left_comes_as_a_note_beside_the_panel(two, monkeypatch):
    monkeypatch.setattr(session_ui, "TICK", 0.02)

    async def run():
        gate = asyncio.Event()

        async def opening():
            await asyncio.wait_for(gate.wait(), 5)
            return OPENED

        fill(two[0], open_chat=lambda path, chat: opening())
        chat = Chat()
        await on_projects(chat)
        await chat.tap("api")
        start = asyncio.create_task(chat.tap("New session"))
        await chat.until(lambda: "◐ Starting Claude…" in chat.text())
        await chat.tap("‹ Projects")
        gate.set()
        await start
        assert "Type a name to search" in chat.text()        # the page he is on stays
        note, = chat.notes()
        assert chat.text(note) == "● api is ready on mercy." and chat.labels(note) == ["Open in Claude", "OK"]
        await chat.tap("OK", note)
        assert chat.notes() == [] and len(chat.bot_messages()) == 1

    asyncio.run(run())


def test_the_output_is_readable_on_a_phone():
    tail = "⏺ Done.      right\n\n╭──────╮\n▄▄▄▀▀█\n> \n  42 passed"
    assert screen_text(tail) == "⏺ Done.  right\n  42 passed" and screen_text("────\n> ") == "(nothing on its screen)"


def test_a_second_tap_on_new_session_joins_the_first(two):
    async def run():
        gate = asyncio.Event()

        async def opening():
            await asyncio.wait_for(gate.wait(), 5)
            return OPENED

        fill(two[0], open_chat=lambda path, chat: opening())
        chat = Chat()
        await on_projects(chat)
        await chat.tap("api")
        data, panel_id = chat.button("New session").callback_data, chat.panel_id
        first = asyncio.create_task(chat.press(data))
        await chat.until(lambda: two[0].did("open_chat"))
        second = asyncio.create_task(chat.press(data, panel_id))
        await asyncio.sleep(0.05)
        gate.set()
        await asyncio.gather(first, second)
        assert len(two[0].did("open_chat")) == 1 and "● Started." in chat.text() and chat.notes() == []

    asyncio.run(run())


def test_a_failed_start_says_why_and_can_be_tried_again(two):
    async def run():
        fill(two[0], open_chat={"session": "rc-api", "url": None, "state": "exited", "reused": False,
                                "tail": "Loading\nError: not logged in\nPane is dead (status 1)"})
        chat = Chat()
        await on_projects(chat)
        await chat.tap("api")
        await chat.tap("New session")
        assert "✕ Error: not logged in" in chat.text() and "<blockquote expandable>" in chat.messages[chat.panel_id].text
        two[0].answers["open_chat"] = RuntimeError("tmux is missing " + "x" * 9000)   # longer than a message may be
        await chat.tap("Try again")
        assert "✕ Could not start: tmux is missing" in chat.text() and len(two[0].did("open_chat")) == 2
        assert len(chat.text()) < 700

    asyncio.run(run())


def test_a_pc_that_goes_offline_in_the_middle_can_be_tried_again(two):
    async def run():
        two[1].here = True                                  # the bot works on the PC that it runs on
        fill(two[1])
        chat = Chat()
        await on_projects(chat, "girni")
        looking = two[1].answers.pop("find")                 # it goes away
        await chat.tap("api")
        assert "girni\n✕ Does not answer." in chat.text() and chat.labels() == ["↻ Try again", "‹ PCs"]
        two[1].answers["find"] = looking
        await chat.tap("Try again")
        assert chat.labels() == ["New session", "Resume a chat", "‹ Projects"]
        two[1].answers["find"] = RuntimeError("disk is full")
        await chat.tap("‹ Projects")
        await chat.tap("web")
        assert "✕ That did not work." in chat.text() and "disk is full" in chat.text()

    asyncio.run(run())


def test_a_start_without_claude_says_how_to_install_it(two):
    async def run():
        fill(two[0], open_chat={"session": "rc-api", "url": None, "state": "exited", "reused": False,
                                "tail": "zsh:1: command not found: claude\nPane is dead (status 127)"})
        chat = Chat()
        await on_projects(chat)
        await chat.tap("api")
        await chat.tap("New session")
        command = "curl -fsSL https://claude.ai/install.sh | bash"
        assert f"✕ claude is not installed on this PC. Install it with:\n{command}" in chat.text()
        assert f"<code>{command}</code>" in chat.messages[chat.panel_id].text       # on a line of its own, to copy

    asyncio.run(run())


def test_two_long_folder_names_stay_apart_by_their_ends(two):
    async def run():
        names = [f"client-reporting-dashboard-for-the-factory-{n}" for n in ("north", "south")]
        fill(two[0], names=names)
        chat = Chat()
        await on_projects(chat)
        shown = [label for label in chat.labels() if "…" in label]
        assert [label.endswith(end) for label, end in zip(shown, ("north", "south"))] == [True, True] and max(map(len, shown)) <= 40

    asyncio.run(run())


def test_a_page_about_a_pc_that_the_bot_is_not_on_is_not_answered_here(two):
    async def run():
        chat = Chat()
        await chat.command("/start")
        for data in ("ss:girni:0", "a:girni", "gl:girni", "fl:girni"):
            await chat.press(data)
            assert "girni\n✕ Does not answer." in chat.text()
        assert {op for pc in two for op, _ in pc.calls} <= {"info"}     # the cards only: nothing of mercy under girni's name

    asyncio.run(run())


def test_every_button_fits_in_64_bytes(two):
    async def run():
        long = "Ünïcode folder with a very long name " * 6
        two[0].name = "a-very-long-host-name-of-a-pc"
        PCS.me = replace(PCS.me, name=two[0].name)
        PCS.all = [PCS.me, *PCS.all[1:]]                    # conftest.py puts the list back
        live = {**SESSION, "name": "rc-" + "x" * 58, "label": long}
        chats = [{"id": "d" * 36, "title": long, "mtime": 0} for _ in range(30)]
        fill(two[0], names=[f"{long}{i}" for i in range(40)], chats=lambda path: chats, running=[live] * 20,
             session=lambda key: live, stop=None, whoami="me@example.com (Max)", github="")
        chat, datas = Chat(), set()
        await chat.command("/start")

        def keep():
            datas.update(b.callback_data for b in chat.buttons() if b.callback_data)
            assert all(len(b.text) <= 40 for b in chat.buttons())

        for step in ("a-very-long", "Projects", "›", long[:10], "Resume a chat", "›", "‹ ", "‹ Projects", "‹ a-very",
                     "Sessions", "›", "●", "Output", "‹ ", "Stop"):
            await chat.tap(step)
            keep()
        await chat.type(long[:150])                          # a search far longer than a button can carry
        keep()
        await chat.tap("›")                                  # a page of a search carries the search
        keep()
        await chat.tap("All projects")
        assert max(len(data.encode()) for data in datas) <= 64

    asyncio.run(run())

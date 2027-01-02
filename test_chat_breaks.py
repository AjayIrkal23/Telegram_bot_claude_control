"""The line to Telegram breaks in the middle, and taps come side by side: one panel stays, no end is lost, and a lock locks all the same."""
import asyncio
import random

import httpx
import pytest
from telegram.error import BadRequest, NetworkError, TelegramError, TimedOut

import panel
import session_ui
from agent import mark
from fakeassist import GIRNI, MERCY, assist_on, changed
from fakechat import OPENED, SESSION, Chat, fill
from marks import MARKS

DEVICE = "a" * 16
FLOWS = {"start": "/start", "projects": "/projects", "status": "/status", "lock": "/lock", "search": "api", "speed": lambda: "vq:mercy",
         "new session": lambda: f"n:mercy:{mark('api')}", "stop": lambda: f"y:mercy:{mark('rc-api')}:{MARKS.new('y', 'mercy', mark('rc-api'))}",
         "lock button": lambda: f"vk:mercy:{MARKS.new('vk', 'mercy')}", "off": lambda: f"vz:mercy:{MARKS.new('vz', 'mercy')}",
         "remove": lambda: f"vy:mercy:{DEVICE}:{MARKS.new('vy', 'mercy', DEVICE)}"}


class Line(Chat):
    """Counts the calls to Telegram and lets those fail whose number is in `broken`."""

    def __init__(self, broken=(), error=NetworkError):
        super().__init__()
        self.count, self.broken, self.error = 0, broken, error

    def _trip(self, method):
        super()._trip(method)
        self.count += 1
        if self.count in self.broken:
            raise self.error("the line is gone")


def everything(two):
    """Both PCs with projects, a session and Docketrun Assist; what takes its time there takes a moment here."""
    async def moment(answer):
        await asyncio.sleep(0.01)
        return answer
    for pc, host in zip(two, (MERCY, GIRNI)):
        fill(pc, session=lambda key: SESSION, running=[SESSION], open_chat=lambda path, chat=None: moment(OPENED), stop=lambda names: moment(None))
        assist_on(pc, host)
    return two


@pytest.fixture(autouse=True)
def notes_stay(monkeypatch):
    monkeypatch.setattr(panel, "NOTE", 0)       # else idle() waits until they have removed themselves


async def idle():
    while panel.TASKS:
        await asyncio.gather(*panel.TASKS, return_exceptions=True)
        await asyncio.sleep(0)


async def go(chat, flow):
    what = FLOWS[flow]
    await (chat.press(what()) if callable(what) else chat.command(what) if what.startswith("/") else chat.type(what))


@pytest.mark.parametrize("flow", FLOWS)
def test_one_call_that_fails_leaves_nothing_behind(two, monkeypatch, flow):
    """Each call of each flow in turn. No page may stay at "working", and the next /start finds one panel and nothing else."""
    monkeypatch.setattr(panel, "AGAIN", (0, 0, 0))
    monkeypatch.setattr(session_ui, "TICK", 0.004)
    everything(two)

    async def run(broken=()):
        chat = Line()
        await chat.command("/start")
        await chat.tap("mercy")
        await idle()
        chat.count, chat.broken = 0, broken
        try:
            await go(chat, flow)
        except TelegramError:                       # his command did not reach a page at all: he sees that nothing came
            assert "send_message" not in str(chat.history[-1:])
        await idle()
        used, chat.broken = chat.count, ()
        pages = [chat.text(i) for i, m in chat.messages.items() if m.markup]
        assert not any("◐" in page for page in pages), (broken, pages)
        await chat.command("/start")
        await idle()
        assert len(chat.messages) == 1 and "Your PCs" in chat.text(), (broken, [m.text for m in chat.messages.values()])
        return used

    for number in range(1, asyncio.run(run()) + 1):
        asyncio.run(run((number,)))


@pytest.mark.parametrize("how", ["/lock", "button"])
def test_a_lock_does_not_wait_for_the_chat(two, monkeypatch, how):
    """Telegram takes nothing at all. The PCs are locked, and he hears of it when it answers again."""
    monkeypatch.setattr(panel, "AGAIN", (0, 0))
    everything(two)

    async def run():
        chat = Chat()
        await chat.command("/start")
        await idle()
        chat.fail = {method: [NetworkError("the line is gone")] * 50 for method in ("send_message", "edit_message_text", "delete_message")}
        if how == "/lock":
            await chat.command("/lock")
        else:
            await chat.press(FLOWS["lock button"]())
        assert changed(two[0]) == ["lock_all"] == changed(two[1])
        await idle()
        chat.fail = {}
        await chat.command("/start")
        await idle()
        assert [chat.text(i) for i in chat.notes()] == ["mercy › Lock everything\n✓ Locked: mercy, girni."]

    asyncio.run(run())


def test_an_end_that_was_told_beside_the_panel_also_ends_the_page_that_says_working(two, monkeypatch):
    monkeypatch.setattr(panel, "AGAIN", (0, 0.2))
    everything(two)

    async def run():
        chat = Chat()
        await chat.command("/start")
        chat.fail["edit_message_text"] = [BadRequest("message is not modified"), NetworkError("the line is gone")]
        await chat.press(FLOWS["stop"]())
        state = chat.ctx.chat_data["panel"]
        assert len(state.owed) == 1 and chat.notes() == []      # not beside the panel at once: it is tried again in the panel
        await panel.tell_owed(chat, state, list(state.owed))    # what his next tap does
        await idle()
        assert "✓ Stopped." in chat.text() and len(chat.notes()) == 1 and state.owed == []

    asyncio.run(run())


def test_a_new_message_is_sent_again_only_when_it_surely_never_left(two):
    async def run():
        chat = Chat()
        failed = NetworkError("httpx.ConnectError: Temporary failure in name resolution")
        failed.__cause__ = httpx.ConnectError("Temporary failure in name resolution")
        state = panel.panel_for(chat.ctx, 1)
        chat.fail["send_message"] = [failed]
        assert await panel.Screen(chat, state, "h").show(("Which PC?", [])) and len(chat.messages) == 1
        state.message = None
        for unknown in (NetworkError("Bad Gateway"), TimedOut()):               # it may be there already
            chat.fail["send_message"] = [unknown]
            with pytest.raises(NetworkError):
                await panel.Screen(chat, state, "h").show(("Which PC?", []))
        assert len(chat.messages) == 1

    asyncio.run(run())


def test_while_telegram_is_silent_only_one_removal_is_tried(two):
    """Each would wait for its own timeout, and the panel with it."""
    async def run():
        chat = Chat()
        state = panel.panel_for(chat.ctx, 1)
        old = [chat._add("old", old=False, fixed=False, mine=False) for _ in range(4)]
        state.doomed, chat.fail["delete_message"] = list(old), [TimedOut()] * 4
        await panel.Screen(chat, state, "h").show(("Which PC?", []))
        assert len(chat.fail["delete_message"]) == 3 and state.doomed == old
        chat.fail.clear()
        state.move_down()
        await panel.Screen(chat, state, "h").show(("Which PC?", []))
        assert len(chat.messages) == 1 and state.doomed == []

    asyncio.run(run())


def test_a_page_that_telegram_refuses_is_said(two):
    """A command has no popup: without this he would sit before "◐ Asking mercy…" for good."""
    everything(two)

    async def run():
        chat = Chat()
        await chat.command("/start")
        await chat.tap("mercy")
        chat.fail["send_message"] = [BadRequest("Can't parse entities")]
        await chat.command("/sessions")
        assert "✕ That did not work." in chat.text() and "Can't parse entities" in chat.text() and chat.labels() == ["↻ Try again", "‹ mercy"]
        await chat.tap("Try again")
        assert "1 running. Tap one." in chat.text()

    asyncio.run(run())


def test_a_tap_on_an_older_panel_leaves_one_panel(two):
    """After the other PC has listened, each bot has its own panel in the chat."""
    async def run():
        chat = Chat()
        await chat.command("/start")
        older = chat.panel_id
        chat.restart()
        panel.STATE.unlink()                                                    # the other bot, which knows nothing of this one's
        two[1].here = True                                                      # which has the chat now
        await chat.command("/start")
        assert older in chat.messages
        await chat.press("m:girni", older)
        assert "● girni" in chat.text(older)                                    # where he looks
        await chat.command("/start")
        await idle()
        assert len(chat.bot_messages()) == 1

    asyncio.run(run())


def test_many_taps_and_commands_at_once_leave_one_panel(two):
    everything(two)

    class Slow(Chat):
        async def send_message(self, *args, **kw):
            await asyncio.sleep(chance.random() / 200)
            sent = await super().send_message(*args, **kw)
            await asyncio.sleep(chance.random() / 200)      # it stands in the chat, and the bot does not know its number yet
            return sent

        async def edit_message_text(self, *args, **kw):
            await asyncio.sleep(chance.random() / 200)
            await super().edit_message_text(*args, **kw)

        async def delete_message(self, *args):
            await asyncio.sleep(chance.random() / 200)      # he still sees it and taps on it
            await super().delete_message(*args)

    async def one(chat):
        await asyncio.sleep(chance.random() / 20)
        shown = [i for i, m in chat.messages.items() if m.markup]
        if not shown or chance.random() < 0.3:
            return await chat.command(chance.choice(["/start", "/projects", "/status"]))
        at = chance.choice(shown)
        if keys := [b.callback_data for b in chat.buttons(at) if b.callback_data and b.callback_data[:2] in ("m:", "h", "l:", "vs", "vd", "va")]:
            await chat.press(chance.choice(keys), at)

    async def run():
        chat = Slow()
        await chat.command("/start")
        await asyncio.gather(*(one(chat) for _ in range(40)))
        await idle()
        for _ in range(2):
            await chat.command("/start")
            await idle()
        assert len(chat.messages) == 1, [m.text for m in chat.messages.values()]

    for seed in range(8):
        chance = random.Random(seed)
        asyncio.run(run())

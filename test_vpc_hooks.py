"""Docketrun Assist outside its pages: the commands and the menu button of the chat. The buttons under messages are in test_vpc_tap.py."""
import asyncio
import json
from collections import defaultdict
from types import SimpleNamespace

from telegram import MenuButtonDefault, MenuButtonWebApp, WebAppInfo
from telegram.error import BadRequest, NetworkError

import agent
import menu
import vpc_menu
from fakeassist import GIRNI, MERCY, assist_on, changed
from fakechat import Chat, known_as


def both(two, **mercy):
    assist_on(two[0], MERCY, **mercy)
    assist_on(two[1], GIRNI)
    return two


def installed():
    agent.AGENT_JSON.write_text(json.dumps({"host": MERCY}))


class Menu:
    """The bot's side of the menu button, of the "/" menu and of a note. `shown`: the address that the button opens now."""

    def __init__(self, *fails, shown: str | None = None):
        self.set, self.commands, self.said, self.fails, self.shown = [], [], [], list(fails), shown

    def _trip(self):
        if self.fails:
            raise self.fails.pop(0)

    async def get_chat_menu_button(self, chat_id):
        return MenuButtonWebApp("Assist", WebAppInfo(self.shown)) if self.shown else MenuButtonDefault()

    async def set_chat_menu_button(self, chat_id, menu_button):
        self._trip()
        web = getattr(menu_button, "web_app", None)
        self.shown = web.url if web else None
        self.set.append((chat_id, menu_button.text, web.url) if web else (chat_id, "commands"))

    async def set_my_commands(self, commands):
        self._trip()
        self.commands.append([name for name, _ in commands])

    async def send_message(self, chat_id, text, **kw):
        self.said.append(text)
        return SimpleNamespace(message_id=len(self.said))


def app_of(bot: Menu) -> SimpleNamespace:
    return SimpleNamespace(bot=bot, chat_data=defaultdict(dict))


def test_status_is_always_listed_and_lock_while_some_pc_has_the_app(two):
    def listed():
        return [name for name, _ in menu.commands()]

    assert listed() == ["start", "projects", "sessions", "guard", "status"]
    known_as("girni", host=GIRNI)
    assert listed() == ["start", "projects", "sessions", "guard", "status", "lock"]
    known_as("girni", host="")
    installed()                                                     # the app is on this PC, and the list does not know yet
    assert listed()[-1] == "lock"
    known_as("mercy", guard=False)
    assert "guard" not in listed()


def test_the_slash_menu_is_sent_until_telegram_has_it_and_again_when_assist_comes(two):
    async def run():
        his = Menu(NetworkError("down"))
        app = app_of(his)
        plain = ["start", "projects", "sessions", "guard", "status"]
        await menu.on_listen(app, True)
        assert his.commands == [] and his.set == [(1, "commands")]    # no PC has the app: the button is the "/" menu
        for _ in range(3):                                            # beats: once is enough
            await menu.on_listen(app, False)
        assert his.commands == [plain]
        installed()
        for _ in range(3):
            await menu.on_listen(app, False)
        assert his.commands == [plain, [*plain, "lock"]]
        await menu.on_listen(app, True)                               # a takeover: the other PC may have set its own
        assert len(his.commands) == 3

    asyncio.run(run())


def test_status_of_both_and_lock_from_the_chat(two):
    async def run():
        both(two)
        chat = Chat()
        await chat.command("/status")
        assert "mercy on" in chat.text() and "RAM 14 of 30 GB · CPU 12 % · Disk 61 %" in chat.text()
        assert "● girni\nno sessions, 19 GB RAM free, CPU 12 %" in chat.text()      # another PC: its card over the peer link
        assert chat.labels() == ["mercy", "girni", "‹ PCs", "↻ Refresh"] and not changed(two[0])
        await chat.tap("Refresh")
        two[1].here = True                                            # girni takes the tap: the chat moves to it
        await chat.tap("girni")
        assert chat.text().startswith("girni › Status")
        await chat.command("/lock")                                   # no question: it only takes access away
        assert "✓ Locked: girni, mercy." in chat.text() and changed(two[0]) == ["lock_all"] == changed(two[1])
        assert len(chat.bot_messages()) == 1

    asyncio.run(run())


def test_lock_says_who_was_not_reached_and_leaves_out_a_pc_without_assist(two):
    async def run():
        both(two)
        two[1].app["lock_all"] = RuntimeError("Docketrun Assist is not running on girni.")
        chat = Chat()
        await chat.command("/lock")
        assert "✓ Locked: mercy. Not reached from here: girni" in chat.text()
        assert chat.button("Lock girni").callback_data == "vpc:lock:girni"
        two[1].answers = {}                                           # girni is switched off
        assert await chat.press("vpc:lock:girni") == ["Locked: mercy. Not reached from here: girni."]
        known_as("girni", host="")                                    # the app is not set up there
        two[1].answers = {"app_page": None, "info": {}}
        await chat.command("/lock")
        assert "girni" not in chat.text() and "✓ Locked: mercy." in chat.text()
        agent.AGENT_JSON.unlink()
        known_as("mercy", host="")
        await chat.command("/lock")
        assert "✓" not in chat.text() and "○ No PC has Docketrun Assist." in chat.text()

    asyncio.run(run())


def test_a_pc_that_cannot_lock_itself_says_why_and_can_try_again(two):
    async def run():
        assist_on(two[0], MERCY)
        two[0].app["lock_all"] = RuntimeError("Docketrun Assist is not running on mercy.")
        chat = Chat()
        await chat.command("/lock")
        assert "✕ Nothing was locked." in chat.text() and "✕ Docketrun Assist is not running on mercy." in chat.text()
        popup, = await chat.press("vpc:lock:mercy")     # the button under a message says it in the same words
        assert popup.startswith("Nothing was locked.")
        two[0].app["lock_all"] = True
        await chat.tap("Try again")
        assert "✓ Locked: mercy." in chat.text()

    asyncio.run(run())


def test_the_status_command_says_what_each_pc_is(two):
    async def run():
        assist_on(two[0], MERCY)
        two[1].answers["app_page"] = None
        chat = Chat()
        await chat.command("/status")
        assert "○ girni: no Docketrun Assist there." in chat.text() and chat.labels() == ["mercy", "‹ PCs", "↻ Refresh"]
        known_as("girni", host=GIRNI)                                 # it has the app, and it is off
        two[1].answers = {}
        await chat.tap("Refresh")
        assert "○ girni: not reached from here" in chat.text() and "girni" in chat.labels()

    asyncio.run(run())


def url(host: str, pc: str = "mercy") -> str:
    return f"https://{host}/tg/?pc={pc}"


def test_the_menu_button_leads_to_the_page_that_loads(two):
    async def run():
        both(two)
        agent.AGENT_JSON.unlink()
        his = Menu()
        app = app_of(his)
        await vpc_menu.listening(app, True)
        assert his.set == []                                  # no Assist here, and another PC has it: the button stays
        installed()
        await vpc_menu.listening(app, True)
        await vpc_menu.listening(app, False)                  # nothing has changed: nothing is sent
        assert his.set == [(1, "Assist", url(MERCY))]
        two[0].page["up"] = False
        await vpc_menu.listening(app, False)
        assert his.set[-1] == (1, "Assist", url(GIRNI))
        two[1].page["up"] = False
        await vpc_menu.listening(app, False)                  # none loads: it stays
        assert len(his.set) == 2
        two[0].page["up"] = True
        await vpc_menu.listening(app, False)
        assert his.set[-1] == (1, "Assist", url(MERCY))
        await vpc_menu.listening(app, True)                   # a takeover: Telegram is asked, and it has the right one
        assert len(his.set) == 3
        his.shown = url(GIRNI, "girni")                       # the other one has set its own since
        await vpc_menu.listening(app, True)
        assert his.set[-1] == (1, "Assist", url(MERCY)) and len(his.set) == 4 and his.said == []

    asyncio.run(run())


def test_a_menu_button_that_none_of_his_pcs_set_is_replaced_and_told_once(two):
    async def run():
        both(two)
        his = Menu(shown="https://elsewhere.example/")
        app = app_of(his)
        await vpc_menu.listening(app, True)
        await vpc_menu.listening(app, False)
        assert his.set == [(1, "Assist", url(MERCY))] and his.said == [vpc_menu.FOREIGN]

    asyncio.run(run())


def test_a_pc_that_stands_by_takes_the_button_once_the_one_with_the_chat_is_gone_for_a_minute(two):
    async def run():
        both(two)
        two[1].here = True
        known_as("mercy", listened=100)
        his = Menu(shown=url(MERCY))
        app = app_of(his)
        assert await vpc_menu.while_gone(app, None, 5.0) is None          # it is there
        two[0].answers = {}
        since = await vpc_menu.while_gone(app, None, 10.0)
        assert since == 10.0 and await vpc_menu.while_gone(app, since, 69.0) == since and not his.set
        assert await vpc_menu.while_gone(app, since, 70.0) == float("inf")
        assert his.set == [(1, "Assist", url(GIRNI, "girni"))]

    asyncio.run(run())


def test_a_menu_button_that_telegram_does_not_take_is_tried_again_unless_the_chat_is_unknown(two):
    async def run():
        both(two)
        installed()
        his = Menu(NetworkError("down"), BadRequest("Chat not found"))
        app = app_of(his)
        await vpc_menu.listening(app, True)
        await vpc_menu.listening(app, False)                                  # the network is back, the chat is unknown
        await vpc_menu.listening(app, False)                                  # which is not asked about every 10 s
        assert his.set == [] and his.fails == []

    asyncio.run(run())

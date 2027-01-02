"""A PC that does not take what is for it: what the chat shows of it, trying again, and taking it off the list (pcs_ui.py)."""
import asyncio
from types import SimpleNamespace

import pytest
from telegram import InlineKeyboardButton as Btn

import board
import pcs_ui
import peerway
import ui
from fakeassist import GIRNI
from fakechat import Chat, known_as
from fakepcs import entry
from marks import MARKS
from pcs import PCS


def absent(chat: Chat, tapped: str | None = None, typed: str | None = None, on: int | None = None) -> list[str]:
    """What listener.py calls when girni does not answer: a tap with this data (on the panel unless `on` says otherwise), or these typed
    words. Returns the popups."""
    popups = []

    async def answer(text=None, show_alert=False):
        popups.append(text)

    query = None
    if tapped:
        shown = on or chat.panel_id
        query = SimpleNamespace(data=tapped, message=SimpleNamespace(message_id=shown, reply_markup=chat.messages[shown].markup),
                                answer=answer)
    update = chat._update(chat._his(typed) if typed else None, query)
    app = SimpleNamespace(chat_data={1: chat.ctx.chat_data}, bot=chat)
    asyncio.run(pcs_ui.absent(app, update, PCS.named("girni")))
    return popups


def start(two) -> Chat:
    chat = Chat()
    asyncio.run(chat.command("/start"))
    two[1].calls.clear()
    return chat


def test_it_is_said_in_its_place_and_nothing_is_done(two):
    chat = start(two)
    popups = absent(chat, "m:girni")
    assert popups == ["girni does not answer. It may be off or without network."]
    assert "✕ girni does not answer. It may be off" in chat.text() and "may or may not" not in chat.text()
    assert chat.labels() == ["↻ Try again", "Take it off the list", "‹ PCs"]
    assert [b.callback_data for b in chat.buttons()] == ["xr:girni", "xq:girni", "h"] and not two[1].calls


def test_a_request_that_changes_something_may_have_been_done_there(two):
    chat = start(two)
    absent(chat, "so:girni:5:abc")
    assert "What you tapped may or may not have been done there. Look when it is back." in chat.text()


def test_a_message_of_vpc_root_keeps_its_text_and_buttons(two):
    chat = start(two)
    note = chat.root_says("A browser wants to control girni.")
    before = chat.labels(note)
    absent(chat, "vpc:deny:girni")
    assert chat.labels(note) == before and chat.text(note) == "A browser wants to control girni."


def test_an_alert_of_face_guard_keeps_its_text_and_buttons(two):
    chat = start(two)
    panel = chat.panel_id
    alert = chat.root_says("Somebody else is at the screen.", Btn("Lock", callback_data="fg:lock"), Btn("Unlock", callback_data="fg:unlock"))
    before = chat.labels(alert)
    absent(chat, "fg:lock", on=alert)
    assert chat.labels(alert) == before and chat.text(alert) == "Somebody else is at the screen."
    assert "girni does not answer." in chat.text(panel)


def test_the_face_guard_page_of_an_older_panel_is_the_panel_again(two):
    chat = start(two)
    page = chat.root_says("girni · Face Guard", Btn("‹ girni", callback_data="m:girni"))    # its way back tells it from an alert
    absent(chat, "fg:lock", on=page)
    assert "girni does not answer." in chat.text(page)


def test_lock_with_no_app_here_says_that_nothing_is_locked(two):
    known_as("girni", host=GIRNI)
    chat = start(two)
    absent(chat, typed="/lock")
    assert "✕ Nothing is locked: mercy has no app and girni does not answer." in chat.text()
    assert chat.labels() == ["Lock girni", "↻ Try again", "Take it off the list", "‹ PCs"]
    assert chat.button("Lock girni").callback_data == "vpc:lock:girni" and not two[1].calls
    # one blue button: the next step after a lock that did not happen is the lock
    assert [b.text for b in chat.buttons() if (b.api_kwargs or {}).get("style") == "primary"] == ["Lock girni"]


def test_only_the_pc_that_was_asked_is_said_not_to_answer(two, monkeypatch):
    known_as("girni", host=GIRNI)
    monkeypatch.setattr(PCS, "all", [*PCS.all, entry("lab")])     # a third PC with an address, which nobody asked
    chat = start(two)
    absent(chat, typed="/lock")
    assert "mercy has no app and girni does not answer." in chat.text() and "lab" not in chat.text()


def test_try_again_reaches_the_pc_and_draws_its_page(two):
    chat = start(two)
    absent(chat, "m:girni")
    two[1].here = True                          # as the listener does it: girni takes the tap
    asyncio.run(chat.tap("Try again"))
    assert "● girni" in chat.text() and "‹ PCs" in chat.labels()


@pytest.fixture
def taken(two, monkeypatch):
    """board.forget and peerway.forget record what they were asked."""
    asked = []

    async def forget(bot, owner, ident):
        asked.append(("board", ident))
        return True

    async def unlink(name):
        asked.append(("peer", name))
        return True

    monkeypatch.setattr(board, "forget", forget)
    monkeypatch.setattr(peerway, "forget", unlink)
    return asked


def test_taking_a_pc_off_the_list_is_asked_first_and_done_once(two, taken):
    chat = start(two)
    absent(chat, "m:girni")
    asyncio.run(chat.tap("Take it off the list"))
    assert "Take girni off the list?" in chat.text() and "get a new token" in chat.text() and not taken
    ident, question = PCS.named("girni").id, chat.panel_id
    off = chat.button("Take it off").callback_data

    async def sure():
        await chat.press(off)

    asyncio.run(sure())
    assert taken == [("board", ident), ("peer", "girni")] and "girni is off the list." in chat.text() and "Your PCs" in chat.text()
    assert asyncio.run(chat.press(off, question)) == ["Done already."] and len(taken) == 2


def test_an_old_question_is_asked_again(two, taken):
    chat = start(two)
    absent(chat, "m:girni")
    asyncio.run(chat.tap("Take it off the list"))
    MARKS.kept.clear()                          # 60 s have passed, or the bot has started again
    assert asyncio.run(chat.tap("Take it off")) == ["That question is old. Here it is again."]
    assert "Take girni off the list?" in chat.text() and not taken


def test_when_telegram_does_not_take_it_that_is_said(two, taken, monkeypatch):
    async def no(bot, owner, ident):
        return False

    monkeypatch.setattr(board, "forget", no)
    chat = start(two)
    absent(chat, "m:girni")
    asyncio.run(chat.tap("Take it off the list"))
    asyncio.run(chat.tap("Take it off"))
    assert "✕ Telegram did not take that. Try again." in chat.text() and not taken


def test_the_list_is_the_first_allowed_users_whoever_asks(two, monkeypatch):
    """It stands in the chat of the first of ALLOWED_USER_IDS (contracts 26.5): read or marked in another chat, nothing is taken off."""
    asked = []

    async def refresh(bot, owner, force=False):
        asked.append(owner)
        return True

    async def forget(bot, owner, ident):
        asked.append(owner)
        return True

    monkeypatch.setattr(PCS, "refresh", refresh)
    monkeypatch.setattr(board, "forget", forget)
    monkeypatch.setattr(ui, "ALLOWED", {0, 1})          # the first of them is 0; this chat is the one of 1
    chat = start(two)
    absent(chat, "m:girni")
    asyncio.run(chat.tap("Take it off the list"))
    asyncio.run(chat.tap("Take it off"))
    assert asked == [0, 0, 0]                           # /start, the mark, and the look after it


def test_a_removal_that_failed_is_told_also_when_he_has_gone_elsewhere(two, taken, monkeypatch):
    """He has confirmed it and takes it for done: a PC that should be off the list and is not must not pass in silence."""
    chat = start(two)

    async def no(bot, owner, ident):
        await chat.press("h")                           # it takes seconds, and he has tapped on meanwhile
        return False

    monkeypatch.setattr(board, "forget", no)
    absent(chat, "m:girni")
    asyncio.run(chat.tap("Take it off the list"))
    asyncio.run(chat.tap("Take it off"))
    note, = chat.notes()
    assert "Telegram did not take that" in chat.text(note) and "girni" in chat.text(note) and "Your PCs" in chat.text()


def test_a_pc_with_another_bot_has_to_be_told_there(two, taken, monkeypatch):
    async def rows():
        return [{"name": "studio", "host": "studio.example.test", "online": True, "bot_id": 77}]

    monkeypatch.setattr(peerway, "rows", rows)
    chat = start(two)
    chat.id = 9
    absent(chat, "m:girni")
    asyncio.run(chat.tap("Take it off the list"))
    asyncio.run(chat.tap("Take it off"))
    assert "At studio it has to be done there, because it uses another bot." in chat.text() and not chat.notes()

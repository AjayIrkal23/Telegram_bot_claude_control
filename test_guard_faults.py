"""Face Guard when something is not as usual: another PC listens, an alert from last week, a daemon that stops answering halfway."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from telegram import CallbackQuery, Chat as TelegramChat, InaccessibleMessage, Update, User
from telegram.error import BadRequest

import face_guard
import guard_ui
import ui
from fakechat import Chat, known_as
from test_guard import STATUS, alert, daemon


@pytest.mark.parametrize("button", ["gd:girni", "fg:lock", "fg:unlock", "fg:status"])
def test_a_button_of_the_other_pc_never_acts_on_this_one(two, monkeypatch, button):
    """After a takeover the panel of the other PC's bot is still in the chat, with the Face Guard buttons of that PC."""
    calls = daemon(monkeypatch)

    async def run():
        chat = Chat()
        await chat.command("/guard")
        panel = chat.messages[chat.panel_id]
        panel.markup = type(panel.markup)([[type(b)(b.text, callback_data=b.callback_data.replace("mercy", "girni")) for b in row]
                                           for row in panel.markup.inline_keyboard])
        calls.clear()
        await chat.press(button)
        assert calls == [] and "girni › Face Guard" in chat.text() and "only girni itself can ask it" in chat.text()

    asyncio.run(run())


def test_a_pc_that_the_list_says_has_no_face_guard_is_not_asked(two, monkeypatch):
    calls = daemon(monkeypatch)
    known_as("mercy", guard=False)

    async def run():
        chat = Chat()
        await chat.command("/guard")
        assert calls == [] and "○ Face Guard is not set up on this PC." in chat.text() and chat.labels() == ["‹ mercy"]

    asyncio.run(run())


@pytest.mark.parametrize("data, called, says", [
    ("fg:lock", ("POST", "/api/lock"), "✓ Lock sent."), ("fg:status", ("GET", "/api/status"), "Locked"),
    ("fg:ok:0123456789ab", ("POST", "/api/learning/items/0123456789ab/approve"), "✓ Learned.")])
def test_an_alert_that_telegram_does_not_hand_out_any_more(monkeypatch, data, called, says):
    """After 48 hours the message of a tap is only its number: nothing can be edited, and he still has to hear what happened."""
    calls = daemon(monkeypatch)
    monkeypatch.setattr(ui, "ALLOWED", {1})

    async def run():
        bot = AsyncMock()
        query = CallbackQuery("1", User(1, "a", False), "x", data=data, message=InaccessibleMessage(TelegramChat(7, "private"), 5))
        query.set_bot(bot)
        await guard_ui.on_guard_button(Update(1, callback_query=query), SimpleNamespace(bot=bot, chat_data={}))
        assert calls[0] == called and bot.edit_message_text.await_count == 0
        sent = bot.send_message.await_args
        assert 7 in (*sent.args, sent.kwargs.get("chat_id")) and says in str(sent)

    asyncio.run(run())


def test_an_alert_that_cannot_be_edited_gets_an_answer_of_its_own(two, monkeypatch):
    daemon(monkeypatch)

    async def run():
        chat = Chat()
        ident = alert(chat)

        async def refused(*args, **kw):
            raise BadRequest("Message can't be edited")

        chat.edit_message_text = refused
        await chat.press("fg:lock", ident)
        assert "✓ Lock sent." in chat.text(chat.last) and chat.last != ident

    asyncio.run(run())


def test_a_lock_that_was_sent_is_said_though_the_state_does_not_come(two, monkeypatch):
    """"Does not answer" alone would tell him that his screen is open."""
    async def run():
        chat = Chat()
        daemon(monkeypatch)
        await chat.command("/guard")

        async def call(method, path):
            if method == "GET":
                raise face_guard.Unreachable("no answer <within> 5 s")
            return {}

        monkeypatch.setattr(face_guard, "call", call)
        await chat.tap("Lock")
        assert "✓ Lock sent." in chat.text() and "no answer <within> 5 s" in chat.text() and "Unlock" in chat.labels()
        ident = alert(chat)
        await chat.press("fg:unlock", ident)
        assert "✓ Unlock sent." in chat.text(ident) and "no answer <within> 5 s" in chat.text(ident)

    asyncio.run(run())


def test_what_the_client_says_fits_on_a_page_and_is_plain(monkeypatch):
    real = httpx.AsyncClient

    def answers(handler):
        monkeypatch.setattr(face_guard.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))

    answers(lambda request: httpx.Response(500, json={"error": "x" * 9000}))
    with pytest.raises(face_guard.Unreachable) as long:
        asyncio.run(face_guard.call("POST", "/api/lock"))
    assert len(str(long.value)) < 300 and "HTTP 500" in str(long.value)

    def slow(request):
        raise httpx.ReadTimeout("", request=request)

    answers(slow)
    with pytest.raises(face_guard.Unreachable, match="no answer within 5 s"):
        asyncio.run(face_guard.call("GET", "/api/status"))


def test_the_state_as_it_was(two, monkeypatch):
    """The usual way stays: a lock, then the state."""
    calls = daemon(monkeypatch, STATUS)

    async def run():
        chat = Chat()
        await chat.command("/guard")
        await chat.tap("Lock")
        assert calls == [("GET", "/api/status"), ("POST", "/api/lock"), ("GET", "/api/status")] and "Camera: ok" in chat.text()

    asyncio.run(run())

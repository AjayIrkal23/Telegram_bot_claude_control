"""Taking a PC off the list while he taps on (pcs_ui.off_list): what was done and what is left to do is said all the same."""
import asyncio

import pytest

import board
import home_ui
import peerway
from test_pcs_ui import absent, start, taken  # noqa: F401 - `taken` is a fixture


def asked_to_take_girni_off(two):
    """The chat at the question, with the button that does it and the panel that holds it."""
    chat = start(two)
    chat.id = 9
    absent(chat, "m:girni")
    asyncio.run(chat.tap("Take it off the list"))
    return chat, chat.button("Take it off").callback_data, chat.panel_id


@pytest.mark.parametrize("while_it, tapped", [("marks", "h"), ("marks", "Take it off"), ("draws the page", "h")])
def test_a_tap_in_between_does_not_swallow_what_was_done(two, taken, monkeypatch, while_it, tapped):
    """The page with the two sentences is not drawn then, so they come beside the panel."""
    chat, off, panel = asked_to_take_girni_off(two)
    asked = []

    async def he_taps(now: str) -> None:
        asked.append(now)
        if now == while_it and asked.count(now) == 1:
            await chat.press(off if tapped == "Take it off" else tapped, panel)

    async def forget(bot, owner, ident):
        await he_taps("marks")
        return True

    async def rows():                                   # asked for the second sentence, and again by the first page
        if "looked" in asked:
            await he_taps("draws the page")
        asked.append("looked")
        return [{"name": "studio", "host": "studio.example.test", "online": True, "bot_id": 77}]

    monkeypatch.setattr(board, "forget", forget)
    monkeypatch.setattr(peerway, "rows", rows)
    asyncio.run(chat.press(off, panel))
    note, = chat.notes()
    assert "girni is off the list." in chat.text(note) and "At studio it has to be done there" in chat.text(note)


def test_a_tap_after_the_page_was_drawn_brings_no_second_message(two, taken, monkeypatch):
    """He has read it while another PC is still asked: nothing is said twice."""
    chat, off, panel = asked_to_take_girni_off(two)
    asked = []

    async def card(entry, row):                         # slow the first time: the page is drawn before it has come
        asked.append(entry.name)
        if len(asked) == 1:
            await chat.until(lambda: "girni is off the list." in chat.text(panel))
            await chat.press("h", panel)
        return "tap to go there"

    monkeypatch.setattr(home_ui, "SOON", 0.05)
    monkeypatch.setattr(home_ui, "_other", card)
    asyncio.run(chat.press(off, panel))
    assert len(asked) == 2 and not chat.notes()

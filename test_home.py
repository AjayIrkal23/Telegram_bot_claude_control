"""The first page and the page of a PC: with one, two and twenty PCs, with and without Docketrun Assist (ui-chat.md 1 and 2)."""
import asyncio

import pytest

import face_guard
import pcs
import peerway
import ui
from fakeassist import GIRNI, MERCY, assist_on
from fakechat import FRESH, INFO, Chat, FakePc, known_as, stand
from pcs import PCS


def found(monkeypatch, *names: str) -> list[FakePc]:
    """PCs with these names; the bot runs on the first."""
    made = [FakePc(i, name, i == 0, info=INFO if i == 0 else FRESH) for i, name in enumerate(names)]
    monkeypatch.setattr(ui, "ALLOWED", {1})
    stand(monkeypatch, *made)
    return made


def chat_of(*flow) -> Chat:
    """/start, then these taps."""
    chat = Chat()

    async def run():
        await chat.command("/start")
        for label in flow:
            await chat.tap(label)

    asyncio.run(run())
    return chat


def test_one_pc_without_the_app_has_its_card_and_the_figures(monkeypatch):
    found(monkeypatch, "mercy")
    chat = chat_of()
    assert "Which PC?" in chat.text() and chat.labels() == ["mercy", "↻ Check again"]
    chat = chat_of("mercy")
    assert "Status" in chat.labels() and not [b for b in chat.buttons() if b.web_app]
    chat = chat_of("mercy", "Status")
    assert "The app is not set up on mercy." in chat.text() and "RAM" in chat.text()


def test_one_pc_with_the_app_opens_it_from_its_page(monkeypatch):
    mine, = found(monkeypatch, "mercy")
    assist_on(mine, MERCY)
    chat = chat_of("mercy")
    assert [b.web_app.url.split("/tg/")[1] for b in chat.buttons() if b.web_app] == ["?pc=mercy", "?pc=mercy&view=screen", "?pc=mercy&view=terminal"]
    known_as("mercy", desktop=False)            # a server: there is no screen to look at
    chat = chat_of("mercy")
    assert "Screen" not in chat.labels() and "Terminal" in chat.labels()


@pytest.mark.parametrize("has_guard", [True, False])
def test_the_page_of_a_pc_has_face_guard_when_the_list_says_so(monkeypatch, has_guard):
    found(monkeypatch, "mercy")
    known_as("mercy", guard=has_guard)
    # the list decides, as for the first page and for the page of Face Guard, and not the address in the settings
    monkeypatch.setattr(face_guard, "URL", "" if has_guard else "http://127.0.0.1:1")
    assert ("Face Guard" in chat_of("mercy").labels()) is has_guard


def test_several_pcs_have_one_line_and_one_button_each(monkeypatch):
    found(monkeypatch, "mercy", "girni")
    monkeypatch.setattr(face_guard, "URL", "http://127.0.0.1:1")
    chat = chat_of()
    text = chat.text()
    assert "Your PCs" in text and "● mercy  2 sessions · 19 of 31 GB free" in text and "● girni  no sessions" in text
    assert chat.labels() == ["mercy", "girni", "Face Guard", "↻ Refresh"] and chat.button("Face Guard").callback_data == "gd:mercy"


def test_without_a_link_to_a_pc_only_a_tap_can_tell(monkeypatch):
    mine, other = found(monkeypatch, "mercy", "girni")
    other.linked = False
    # without a full stop, as "not reached from here" beside it
    assert "○ girni: tap to go there" in chat_of().text() and "tap to go there." not in chat_of().text()
    known_as("girni", host=GIRNI)               # it has the app, and a link to it was not set up
    assert "○ girni: tap to go there" in chat_of().text()
    other.linked, other.answers = True, {}      # the link is there and shows that it is off
    assert "○ girni: not reached from here" in chat_of().text()
    assert not other.calls                      # nothing was asked of it past the link


@pytest.mark.parametrize("bad", [{"free_gb": '<a href="https://evil.example/">tap</a>'}, {"free_gb": "x" * 5000},
                                 {"on": True, "ram_used": '<a href="https://evil.example/">tap</a>', "ram_total": 1, "busy": [1]}])
def test_a_card_whose_figures_are_none_is_drawn_on_no_page(monkeypatch, bad):
    _, other = found(monkeypatch, "mercy", "girni")
    known_as("girni", host=GIRNI)
    other.answers["info"] = FRESH | bad

    async def run():
        chat = Chat()
        await chat.command("/start")
        assert "○ girni: tap to go there" in chat.text() and "evil" not in chat.messages[chat.panel_id].text
        await chat.command("/status")
        assert "○ girni: not reached from here" in chat.text() and "evil" not in chat.messages[chat.panel_id].text

    asyncio.run(run())


def test_twenty_pcs_fit_on_one_page(monkeypatch):
    names = [f"pc-{n:02}" for n in range(20)]
    for other in found(monkeypatch, *names)[1:]:
        other.linked = False
    chat = chat_of()
    assert chat.labels() == [*names, "Face Guard", "↻ Refresh"] and chat.text().count("tap to go there") == 19


def test_a_pc_with_an_old_token_and_two_with_one_name_are_said(monkeypatch):
    found(monkeypatch, "mercy", "girni", "other")
    known_as("mercy", token="aaaa")
    known_as("girni", token="bbbb")
    known_as("other", name="girni")
    text = chat_of().text()
    assert "girni still has the old token of this bot. At that PC: sudo vpc setup --change bot" in text
    assert "Two PCs are called girni." in text


def test_a_pc_that_has_just_joined_is_on_the_next_start(monkeypatch):
    """The setup of the new PC says "Tap /start", and the list was read less than a minute before; the peer link knows the new one."""
    found(monkeypatch, "mercy")
    forced = []

    async def grew(bot, owner, force=False):
        if force:
            forced.append(owner)
            monkeypatch.setattr(PCS, "all", [*PCS.all, pcs.Entry("late", "studio", "", "linux", 1_800_000_000, False, False)])
        return True

    async def rows():
        return [{"name": "studio", "host": "", "online": True, "bot_id": None}]

    monkeypatch.setattr(PCS, "refresh", grew)
    monkeypatch.setattr(peerway, "rows", rows)
    assert chat_of().labels()[:2] == ["mercy", "studio"] and forced == [1]


def test_the_list_is_read_before_the_page_is_drawn(monkeypatch):
    mine, = found(monkeypatch, "mercy")
    read = []

    async def grew(bot, owner, force=False):
        read.append(owner)
        monkeypatch.setattr(PCS, "all", [*PCS.all, pcs.Entry("late", "studio", "", "linux", 1_800_000_000, False, False)])
        return True

    monkeypatch.setattr(PCS, "refresh", grew)
    chat = chat_of()
    assert read == [1] and chat.labels() == ["mercy", "studio", "Face Guard", "↻ Refresh"] and "○ studio: tap to go there" in chat.text()


@pytest.mark.parametrize("has_app", [False, True])
def test_the_first_page_has_face_guard_also_while_a_pc_without_it_has_the_chat(monkeypatch, has_app):
    mine, other = found(monkeypatch, "mercy", "girni")
    monkeypatch.setattr(face_guard, "URL", "")          # girni has none; the list says that mercy has
    if has_app:
        assist_on(mine, MERCY)
    other.here = True
    assert chat_of().button("Face Guard").callback_data == "gd:mercy"
    assert "Face Guard" not in chat_of("girni").labels()

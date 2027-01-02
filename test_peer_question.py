"""A question about files that another PC sends over the peer link (contracts 27.4): what is refused. Every copy goes through
`peerway.on_message`; mercy is this PC, girni the other one. What is made of a copy that is kept is in test_peer_kept.py."""
import asyncio
import json
import logging
from collections import defaultdict
from types import SimpleNamespace

import pytest

import bot
import chatfiles
import files_ui
import peerway
from fakechat import Chat
from fakefiles import app_of, idle, pcs  # noqa: F401
from pcs import PCS


def file(ident: str, message: int = 1, **more) -> dict:
    return {"file_id": ident, "name": f"{ident}.txt", "size": 10, "kind": "document", "at": 0, "message": message} | more


def question(ident: str = "0badc0de", by: str = "girni", **more) -> dict:
    return {"id": ident, "by": by, "state": "new", "files": [file("theirs")]} | more


def mine(state: str = "asked", **more) -> dict:
    return question("aaaa1111", "mercy", state=state, files=[file("his")], **more)


async def hears(q, sender: str = "girni", chat=1) -> SimpleNamespace:
    """What this bot does with a `question` of `sender`; tells whether it woke the listener."""
    app = SimpleNamespace(bot=None, bot_data={}, chat_data=defaultdict(dict))
    wake = asyncio.Event()
    message = {"from": sender, "op": "question", "args": {"chat": chat, "question": json.loads(json.dumps(q))}}
    assert await peerway.on_message(app, PCS, wake)(message) is True     # taken either way: it is not tried again
    return SimpleNamespace(woke=wake.is_set(), heard=app.bot_data.get("heard", []))


def stored() -> dict:
    """The store as it lies on the disk, also what `questions` would not show."""
    return json.loads(chatfiles.QUESTIONS.read_text()) if chatfiles.QUESTIONS.exists() else {}


async def starts() -> list[tuple[int, str]]:
    """A start of the bot: every message that it sends, with its chat."""
    chat, sent = Chat(), []
    real_send = chat.send_message

    async def send_message(chat_id, text, reply_markup=None, **kw):
        sent.append((chat_id, text))
        return await real_send(chat_id, text, reply_markup=reply_markup, **kw)

    chat.send_message = send_message
    app = app_of(chat)
    app.chat_data = defaultdict(dict, app.chat_data)
    await files_ui.wake(app, bot.guarded)
    await idle()
    return sent


@pytest.fixture
def real(pcs):
    """What mercy's bot keeps of a peer goes into its store, as agent.OPS does it."""
    pcs[0].answers["keep_files"] = chatfiles.keep_files
    return pcs


def run(test) -> None:
    asyncio.run(asyncio.wait_for(test, 30))


@pytest.mark.parametrize("chat", [999, -1, "1", True, None, [1]])
def test_a_question_for_a_chat_that_is_not_his_is_not_kept(real, chat):
    async def inside():
        told = await hears(question(), chat=chat)
        assert stored() == {} and not told.woke and told.heard == []
        assert await starts() == []

    run(inside())


@pytest.mark.parametrize("sender, by", [("studio", "studio"), ("mercy", "mercy"), ("girni", "mercy"), ("girni", "studio"), (None, "girni")])
def test_only_a_pc_on_the_list_is_heard_and_only_about_its_own(real, sender, by):
    async def inside():
        await hears(question(by=by), sender=sender)
        assert stored() == {}

    run(inside())


BROKEN = {
    "no id": lambda q: q.pop("id"), "no by": lambda q: q.pop("by"), "no state": lambda q: q.pop("state"),
    "no files": lambda q: q.pop("files"), "unknown field": lambda q: q.update(pad="x"),
    "a state of files on their way out": lambda q: q.update(state="sent"), "unknown state": lambda q: q.update(state="other"),
    "the id of a note of sending": lambda q: q.update(id="out-girni"), "a short id": lambda q: q.update(id="q"),
    "files that are no list": lambda q: q.update(files="x"), "a file that is no object": lambda q: q.update(files=["x"]),
    "a file without its message": lambda q: q["files"][0].pop("message"), "a file with more": lambda q: q["files"][0].update(path="/x"),
    "a name too long": lambda q: q["files"][0].update(name="x" * 1025), "a size in words": lambda q: q["files"][0].update(size="10"),
    "an unknown kind": lambda q: q["files"][0].update(kind="program"), "a half told save": lambda q: q["files"][0].update(saved={"name": "a"}),
    "a why that is no text": lambda q: q["files"][0].update(why=5), "a target of one": lambda q: q.update(target=["mercy"]),
    "a PC of a save that is no name": lambda q: q["files"][0].update(saved={"name": "a", "folder": "/f", "size": 1, "pc": 5}),
    "names that are none": lambda q: q.update(given=[1]), "news in words": lambda q: q.update(news="yes"),
}


@pytest.mark.parametrize("break_it", BROKEN.values(), ids=BROKEN)
def test_a_question_that_is_not_in_the_form_is_refused(real, break_it):
    async def inside():
        q = question()
        break_it(q)
        await hears(q)
        assert stored() == {}

    run(inside())


@pytest.mark.parametrize("q", [None, [], "x", 5])
def test_a_question_that_is_no_object_is_refused(real, q):
    async def inside():
        told = await hears(q)
        assert stored() == {} and not told.woke

    run(inside())


def test_a_refusal_is_one_line_without_contents_and_changes_nothing(real, caplog):
    async def inside():
        chatfiles.keep_files(1, mine())
        before = chatfiles.QUESTIONS.read_bytes()
        caplog.set_level(logging.DEBUG, logger="claude-rc-bot")
        told = await hears(question("aaaa1111", files=[file("secret_name")], pad="secret_pad"))
        assert chatfiles.QUESTIONS.read_bytes() == before and not told.woke and told.heard == []
        [line] = [record.getMessage() for record in caplog.records]
        assert "girni" in line and "secret" not in line and "\n" not in line

    run(inside())


def test_a_good_question_is_kept_and_wakes(real):
    async def inside():
        told = await hears(question())
        assert chatfiles.questions() == [(1, question(origin="girni"))] and told.woke and told.heard == [("girni", "question")]

    run(inside())

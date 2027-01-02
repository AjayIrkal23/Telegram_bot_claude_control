"""What he has left open: the button on the first page that leads back to a question, a question that takes no more files, and the wake-up of a
start that comes beside a tap in the same process."""
import asyncio
from types import SimpleNamespace

import pytest

import bot
import chatfiles
import files_kept
import files_ui
import peerway
from fakefiles import app_of, beside, chatting, held, idle, pcs  # noqa: F401
from pcs import PCS
from test_send_out_faults_ui import one_marked

FILE = {"file_id": "f1", "name": "left.txt", "size": 10, "kind": "document", "at": 0, "message": 1}
FAILED = FILE | {"why": "mercy could not take it."}
SAVED = {"name": "left.txt", "folder": "/f", "size": 10}


def left(**over) -> dict:
    """A question that this bot took over from girni and that has a file left; new files do not join it."""
    return {"id": "0badc0de", "by": "mercy", "state": "asked", "origin": "girni", "files": [FAILED]} | over


def wake_beside(chat):
    """The wake-up of a start, in the process that has heard a tap already."""
    return files_ui.wake(SimpleNamespace(bot=chat, chat_data={1: chat.ctx.chat_data}), bot.guarded)


@pytest.mark.parametrize("over, comes", [
    ({}, True), ({"old": True}, False), ({"by": "girni"}, False), ({"state": "partly"}, False), ({"state": "done"}, False),
    ({"files": [FILE]}, False), ({"files": [FAILED | {"saved": SAVED}]}, False)])
def test_the_button_comes_back_only_for_a_file_of_this_pc_that_did_not_arrive(pcs, over, comes):
    @chatting
    async def check(chat, mercy, girni):
        chatfiles.keep_files(1, left(**over))
        await chat.send("new.txt")          # its button takes the place on the first page
        await chat.tap("Save on mercy")
        await idle()
        await chat.command("/start")
        assert ("1 file: where to?" in chat.labels()) is comes
        if comes:
            await chat.tap("where to?")
            await chat.tap("Save on mercy")
            await idle()
            assert [name for _, name in mercy.saved] == ["new.txt", "left.txt"]

    check(pcs)


@pytest.mark.parametrize("names, words", [(["a.txt"], "It may be on girni already."),
                                          (["a.txt", "b.txt"], "They may be on girni already.")])
def test_an_old_question_says_that_the_files_may_be_on_the_other_pc(pcs, names, words):
    @chatting
    async def check(chat, mercy, girni):
        await chat.send(*names)
        assert "may be on" not in chat.text()
        await files_ui.wake(app_of(chat), bot.guarded)      # mercy was off: girni may have saved them and could not tell
        await idle()
        await chat.command("/start")
        await chat.tap("where to?")
        assert words in chat.text() and "Save on mercy" in chat.labels()

    check(pcs)


@chatting
async def test_a_question_that_sent_him_to_girni_says_that_the_file_may_be_there(chat, mercy, girni):
    girni.linked = False
    await chat.send("a.txt")
    assert "go to girni and send" in chat.text()
    files_kept.moved_back()                                 # mercy has the chat again
    await chat.command("/start")
    await chat.tap("where to?")
    assert "It may be on girni already." in chat.text() and "Save on mercy" in chat.labels()


@chatting
async def test_an_old_question_never_names_this_pc_itself(chat, mercy, girni):
    chatfiles.keep_files(1, left(old=True, given=["mercy"]))        # a copy that girni made for mercy
    await chat.command("/start")
    await chat.press("fq:mercy:0badc0de")
    assert "It may be on girni already." in chat.text()


@chatting
async def test_what_the_other_pc_has_dealt_with_is_not_offered_any_more(chat, mercy, girni):
    mercy.answers["keep_files"] = chatfiles.keep_files
    await chat.send("a.txt")
    [(_, q)] = chatfiles.questions()
    copy = q | {"by": "girni", "state": "done", "files": [f | {"saved": SAVED} for f in q["files"]]}
    app = SimpleNamespace(bot=chat, bot_data={}, chat_data={1: chat.ctx.chat_data})
    await peerway.on_message(app, PCS, asyncio.Event())({"from": "girni", "op": "question", "args": {"chat": 1, "question": copy}})
    await chat.command("/start")
    assert "where to?" not in str(chat.labels())


@chatting
async def test_a_wake_up_beside_a_save_that_runs_leaves_it_alone(chat, mercy, girni):
    gate = held(mercy, "receive")
    await chat.send("a.txt")
    await chat.tap("Save on mercy")
    await chat.until(lambda: "◐ 1 of 1" in chat.text())
    before = list(chat.history)
    await wake_beside(chat)
    await asyncio.sleep(0.05)                               # what the wake-up starts draws at once
    assert chat.history == before and chatfiles.questions()[0][1]["state"] == "busy"
    gate.set()
    await idle()
    assert "✓ 1 file is on mercy" in chat.text() and not beside(chat)


@chatting
async def test_a_wake_up_beside_files_that_go_out_says_nothing(chat, mercy, girni):
    await one_marked(chat, mercy)
    gate = held(mercy, "vpc", "send")
    await chat.press("fs:mercy")
    await wake_beside(chat)
    await asyncio.sleep(0.05)
    gate.set()
    await idle()
    assert "started again" not in str(chat.history) and chat.text() == "mercy › Files\n✓ 1 file sent."

"""Files on their way into a PC when something breaks: a restart, the other PC takes over, a full disk, a lost line."""
import asyncio
from types import SimpleNamespace

from telegram.error import BadRequest, NetworkError

import bot
import chatfiles
import files_ui
import panel
from fakefiles import GIRNI, app_of, beside, chatting, goes_to, held, idle, pcs, swap, waiting  # noqa: F401


@chatting
async def test_a_question_outlives_a_restart(chat, mercy, girni):
    await chat.send("a.txt", "b.txt")
    await files_ui.wake(app_of(chat), bot.guarded)
    await idle()
    assert len(chat.bot_messages()) == 1                                        # it was asked: it is not asked again
    await chat.tap("mercy · RLIPL")
    await idle()
    assert [name for _, name in mercy.saved] == ["a.txt", "b.txt"]


@chatting
async def test_a_restart_before_the_question(chat, mercy, girni):
    files_ui.GATHER = 60
    task = asyncio.ensure_future(chat.send("a.txt", "b.txt"))
    await chat.until(lambda: len(waiting()[0]["files"]) == 2 if waiting() else False)
    task.cancel()
    await files_ui.wake(app_of(chat), bot.guarded)
    await idle()
    assert chat.text().startswith("2 files")


@chatting
async def test_a_restart_in_the_middle(chat, mercy, girni):
    real, forever = girni.answers["receive"], asyncio.Event()

    async def stuck(file, target):
        if file["name"] != "a.txt":
            await forever.wait()
        return real(file, target)
    girni.answers["receive"] = stuck
    await chat.send("a.txt", "b.txt", "c.txt")
    goes_to(chat, [mercy, girni])
    await chat.tap("Save on girni")
    await chat.until(lambda: "◐ 2 of 3" in chat.text())
    for task in list(panel.TASKS):
        task.cancel()                                                           # the bot is stopped
    await idle()
    assert "◐" in chat.text() and waiting()[0]["state"] == "busy"
    girni.answers["receive"] = real
    await files_ui.wake(app_of(chat), bot.guarded)
    await idle()
    assert chat.text().startswith("2 files") and [name for _, name in girni.saved] == ["a.txt"]     # nothing is done again by itself
    await chat.tap("Save on girni")
    await idle()
    assert [name for _, name in girni.saved] == ["a.txt", "b.txt", "c.txt"]                         # and nothing is saved twice
    assert "✓ 2 files are on girni" in chat.text() and not waiting()


@chatting
async def test_a_restart_after_he_had_moved_on(chat, mercy, girni):
    forever = asyncio.Event()
    real, mercy.answers["receive"] = mercy.answers["receive"], lambda file, target: forever.wait()
    await chat.send("a.txt")
    await chat.tap("Save on mercy")
    await chat.until(lambda: "◐ 1 of 1" in chat.text())
    await chat.command("/start")
    for task in list(panel.TASKS):
        task.cancel()
    await idle()
    mercy.answers["receive"] = real
    await files_ui.wake(app_of(chat), bot.guarded)
    await idle()
    assert chat.text().startswith("a.txt") and mercy.saved == []                # asked again, under whatever he went to
    await chat.tap("Save on mercy")
    await idle()
    assert "✓ 1 file is on mercy" in chat.text() and mercy.saved == [("From Telegram", "a.txt")]


@chatting
async def test_the_other_pc_answers_the_tap(chat, mercy, girni):
    """mercy asks and goes off. girni takes over, and its bot hears the tap."""
    await chat.send("a.txt", "b.txt")
    await idle()                                                                # girni has its copy
    swap([mercy, girni])
    app_of(chat)
    there = dict(mercy.answers)
    mercy.answers.clear()                                                       # it is off
    await chat.tap("Save on girni")
    await idle()
    assert [name for _, name in girni.saved] == ["a.txt", "b.txt"] and "✓ 2 files are on girni" in chat.text()
    swap([mercy, girni])                                                        # mercy is back
    mercy.answers |= there
    await files_ui.wake(app_of(chat), bot.guarded)                              # its bot starts again, with a copy that girni could not tell
    await idle()
    await chat.send("c.txt")
    assert chat.text().startswith("c.txt · 1 KB")                               # without those that girni has dealt with


@chatting
async def test_what_mercy_has_done_and_asked_stays_its_own(chat, mercy, girni):
    await chat.send("a.txt")
    done = chat.button("Save on girni").callback_data
    await chat.tap("Save on mercy")
    await idle()
    await chat.send("b.txt")
    await idle()
    asked = chat.panel_id
    swap([mercy, girni])
    app_of(chat)
    await chat.send("c.txt")
    assert chat.text().startswith("c.txt")                                      # b.txt has its own question, which is still in the chat
    await chat.press(done, asked)
    await idle()
    assert "dealt with already" in chat.text(asked) and girni.saved == []


@chatting
async def test_a_question_that_this_pc_does_not_know_is_not_asked_back(chat, mercy, girni):
    goes_to(chat, [mercy, girni])
    await chat.send("a.txt")
    assert chat.opens("Another folder…").startswith(f"https://{GIRNI}/tg/?pc=girni")
    goes_to(chat, [mercy, girni])                                               # the tap names mercy
    chatfiles.QUESTIONS.unlink()                                                # its copy did not arrive
    await chat.tap("Save on mercy")
    await idle()
    assert "These files are not known here. Send them again." in chat.text() and mercy.saved == [] and not girni.did("kept_files")


@chatting
async def test_a_start_of_the_other_bot_leaves_alone_what_is_not_its_own(chat, mercy, girni):
    """girni has a copy of what mercy asks and brings, and mercy may be at it still: both would bring the files, or tell the end."""
    file = {"file_id": "i", "name": "a.txt", "size": 5, "kind": "document", "at": 0, "message": 1}
    swap([mercy, girni])
    for state in ("new", "busy", "partly", "sending", "sent"):
        chatfiles.keep_files(1, {"id": state, "by": "mercy", "state": state, "files": [file], "target": ["mercy", "in"], "news": True,
                                 "page": ["x", []]})
    await files_ui.wake(app_of(chat), bot.guarded)
    await idle()
    assert chat.history == [] and mercy.saved == girni.saved == []


@chatting
async def test_the_last_pc_answers_while_the_page_is_drawn(chat, mercy, girni):
    """Drawing takes a while over a phone line, and girni may answer in it."""
    gate, real = held(girni, "targets"), panel.Screen.show

    async def show(self, page, answer=True):
        drawn = await real(self, page, answer)
        if "asking girni" in page[0]:
            gate.set()
            await asyncio.sleep(0.05)
        return drawn
    panel.Screen.show = show
    try:
        await chat.send("a.txt")
    finally:
        panel.Screen.show = real
    assert "Save on girni" in chat.labels() and "asking" not in chat.text()


@chatting
async def test_a_full_disk_is_said(chat, mercy, girni):
    real = chatfiles.keep_files

    def full(chat_id, question):
        raise OSError(28, "No space left on device")
    chatfiles.keep_files = full
    try:
        await chat.send(*[f"n{i}.txt" for i in range(10)])
        assert "No space left" in chat.text() and "still in the chat" in chat.text() and len(chat.bot_messages()) == 1
        await chat.tap("Try again")
        assert "still in the chat" in chat.text()
    finally:
        chatfiles.keep_files = real


@chatting
async def test_the_end_is_told_when_telegram_is_back(chat, mercy, girni):
    await chat.send("a.txt")
    real = mercy.answers["receive"]

    def saved(file, target):
        chat.fail["edit_message_text"] = [NetworkError("the line is gone")]
        return real(file, target)
    mercy.answers["receive"] = saved
    await chat.tap("Save on mercy")
    await idle()
    assert "✓ 1 file is on mercy" in chat.text() and not chat.fail["edit_message_text"]


@chatting
async def test_the_question_comes_when_telegram_is_back(chat, mercy, girni):
    chat.fail["send_message"] = [NetworkError("the line is gone")] * 2
    try:
        await chat.send("a.txt", "b.txt")
    except NetworkError:                                                        # python-telegram-bot hands it to on_error
        pass
    await idle()
    assert chat.text().startswith("2 files") and len(chat.bot_messages()) == 1


@chatting
async def test_a_panel_that_is_gone_is_not_the_end(chat, mercy, girni):
    await chat.send("a.txt")
    chat.fail["edit_message_text"] = [BadRequest("Message to edit not found")]
    await chat.tap("Save on mercy")
    await idle()
    assert "✓ 1 file is on mercy" in chat.text()


@chatting
async def test_he_is_faster_than_the_question(chat, mercy, girni):
    """He taps while girni is still asked, and sends more: neither the first files nor the new one may get lost over it."""
    ask_girni, bring, found, real = asyncio.Event(), asyncio.Event(), girni.answers["targets"], mercy.answers["receive"]

    async def slow_targets():
        await ask_girni.wait()
        return found

    async def slow_receive(file, target):
        await bring.wait()
        return real(file, target)
    girni.answers["targets"], mercy.answers["receive"] = slow_targets, slow_receive
    first = asyncio.ensure_future(chat.send("a.txt"))
    await chat.until(lambda: "Save on mercy" in chat.labels())
    await chat.tap("Save on mercy")
    ask_girni.set()
    await first
    assert [q["state"] for q in waiting()] == ["busy"]
    await chat.send("b.txt")
    bring.set()
    await idle()
    assert chat.text().startswith("b.txt") and mercy.saved == [("From Telegram", "a.txt")]
    await chat.tap("Save on mercy")
    await idle()
    assert mercy.saved == [("From Telegram", "a.txt"), ("From Telegram", "b.txt")] and not waiting()


@chatting
async def test_a_broken_memory_does_not_keep_the_bot_from_starting(chat, mercy, girni):
    chatfiles.QUESTIONS.write_text('{"1": {"x": 5}, "y": {}}')

    async def commands(_):
        pass
    await bot.on_start(SimpleNamespace(bot=SimpleNamespace(set_my_commands=commands), chat_data={}))

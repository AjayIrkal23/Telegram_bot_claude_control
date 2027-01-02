"""Files into a PC when things happen at an awkward moment: two taps at once, a slow PC, a full disk, a start of the bot, a damaged memory."""
import asyncio
import json

import pytest
from telegram.error import NetworkError

import assist
import bot
import chatfiles
import files_ui
import files_work
import panel
from fakefiles import app_of, beside, chatting, goes_to, held, idle, no_room, pcs, slow_popups, stop_bot, waiting  # noqa: F401


@chatting
async def test_an_answered_question_leaves_no_button_on_the_first_page(chat, mercy, girni):
    """girni is slow, as when it is switched off: he taps before it has answered."""
    gate = held(girni, "targets")
    first = asyncio.ensure_future(chat.send("a.txt"))
    await chat.until(lambda: "Save on mercy" in chat.labels())
    await chat.tap("Save on mercy")
    await chat.until(lambda: "✓ 1 file is on mercy" in chat.text())
    gate.set()
    await first
    await idle()
    await chat.command("/start")
    assert "where to?" not in str(chat.labels())


@chatting
async def test_after_a_full_disk_files_are_taken_again(chat, mercy, girni):
    await chat.send("a.txt")
    with no_room():
        await chat.send("b.txt")
        assert "No space left" in chat.text() and "still in the chat" in chat.text()
    await chat.tap("Try again")                                                 # there is room now
    assert chat.text().startswith("2 files")
    with no_room():
        await chat.send("c.txt")
    await chat.send("d.txt")
    assert chat.text().startswith("4 files")
    await chat.tap("Save on mercy")
    await idle()
    assert [name for _, name in mercy.saved] == ["a.txt", "b.txt", "c.txt", "d.txt"]


@chatting
async def test_a_file_that_was_not_noted_is_not_lost_with_the_answered_question(chat, mercy, girni):
    await chat.send("a.txt")
    save = chat.button("Save on mercy").callback_data
    with no_room():
        await chat.send("b.txt")
    await chat.press(save)
    await idle()
    await chat.send("c.txt")
    assert chat.text().startswith("2 files") and mercy.saved == [("From Telegram", "a.txt")]


@chatting
async def test_a_disk_that_takes_nothing_at_all_is_said(chat, mercy, girni):
    with no_room("_kept", OSError(30, "Read-only file system")):
        await chat.send("a.txt", "b.txt")
        await idle()
        assert "Read-only file system" in chat.text()
    await chat.tap("Try again")
    assert chat.text().startswith("2 files")


@chatting
async def test_a_second_tap_just_before_the_end_shows_the_end(chat, mercy, girni):
    gate = held(mercy, "receive")
    await chat.send("a.txt")
    save = chat.button("Save on mercy").callback_data
    await chat.press(save)
    with slow_popups("on their way") as answered:
        second = asyncio.ensure_future(chat.press(save))
        await asyncio.sleep(0)
        gate.set()
        await chat.until(lambda: not files_work.RUNNING)
        answered.set()
        await second
        await idle()
    assert "✓ 1 file is on mercy" in chat.text() and "◐" not in chat.text()


@chatting
async def test_an_end_that_a_tap_has_told_is_not_told_again(chat, mercy, girni):
    """Telegram takes nothing at the end. A tap brings it, he taps OK, and then the bot tries the next time."""
    panel.AGAIN = (0, 0.3)
    await chat.send("a.txt")
    real = mercy.answers["receive"]

    def saved(file, target):
        chat.fail["edit_message_text"] = [NetworkError("the line is gone")]
        return real(file, target)
    mercy.answers["receive"] = saved
    await chat.tap("Save on mercy")
    await chat.until(lambda: chat.ctx.chat_data["panel"].owed)
    await chat.command("/start")
    await chat.until(chat.notes)
    await chat.press("k", chat.notes()[0])
    chat.history.clear()
    await idle()
    assert "✓ 1 file" not in str(chat.history)


@chatting
async def test_an_old_button_brings_only_the_rest_to_the_other_pc(chat, mercy, girni):
    await chat.send("a.txt", "b.txt")
    old = {label: chat.button(label).callback_data for label in ("Save on mercy", "Cancel")}
    girni.trouble = [None, RuntimeError("The disk of girni is nearly full.")]
    goes_to(chat, [mercy, girni])
    await chat.tap("Save on girni")
    await idle()
    goes_to(chat, [mercy, girni])
    await chat.press(old["Save on mercy"])
    await idle()
    assert mercy.saved == [("From Telegram", "b.txt")] and "✓ 1 file is on mercy" in chat.text()


@chatting
async def test_an_old_cancel_does_not_deny_what_was_saved(chat, mercy, girni):
    await chat.send("a.txt", "b.txt", "c.txt")
    old = chat.button("Cancel").callback_data
    mercy.trouble = [None, RuntimeError("no"), RuntimeError("no")]
    await chat.tap("Save on mercy")
    await idle()
    await chat.press(old)
    assert chat.text() == "○ 2 files not saved. They stay in the chat." and not waiting()


@chatting
async def test_a_question_that_nobody_knows_is_not_called_dealt_with(chat, mercy, girni):
    await chat.command("/start")
    await chat.press("ft:mercy:abcd1234:in")
    assert "These files are not known here." in chat.text() and "dealt with" not in chat.text() and mercy.saved == []


@chatting
async def test_the_other_pc_keeps_the_last_copy(chat, mercy, girni):
    real, waits = girni.answers["keep_files"], [0.2]

    async def slow(chat, question):
        kept = json.loads(json.dumps(question))
        await asyncio.sleep(waits.pop() if waits else 0)                        # the oldest one takes longest
        real(chat, kept)
    girni.answers["keep_files"] = slow
    await chat.send("a.txt")
    await chat.tap("Save on mercy")
    await idle()
    assert [q["state"] for q in girni.kept.values()] == ["done"]


@chatting
async def test_girni_is_bringing_them_while_mercy_hears_a_tap(chat, mercy, girni):
    await chat.send("a.txt")
    old = [chat.button(label).callback_data for label in ("Save on mercy", "Cancel", "Refresh")]
    [(_, q)] = chatfiles.questions()
    chatfiles.keep_files(1, q | {"by": "girni", "state": "busy", "target": ["girni", "in"]})     # girni has told that it brings them
    for data in old:
        await chat.press(data)
        await idle()
        assert "These files are being saved on girni." in chat.text() and mercy.saved == []
    assert waiting()[0]["state"] == "busy"                                      # and nothing has called them done or cancelled


@pytest.mark.parametrize("junk", ['{"1": {"x": 5}, "y": {}}', '{"1": 5}', '{"1": {"x": {"id": "x"}}}', '{"1": {"x": {"id": "x", "files": []}}}'])
def test_a_damaged_memory_does_not_swallow_his_files(pcs, junk):
    @chatting
    async def check(chat, mercy, girni):
        chatfiles.QUESTIONS.write_text(junk)
        await chat.send("a.txt")
        assert "Where to?" in chat.text()
        await stop_bot()
        [q] = [q for _, q in chatfiles.questions() if q["files"]]
        chatfiles.QUESTIONS.write_text(json.dumps({"1": {"x": 5, "y": {"id": "y"}, q["id"]: q | {"state": "new"}}}))
        chat.history.clear()
        await files_ui.wake(app_of(chat), bot.guarded)                          # and none of them stops what comes after a start
        await idle()
        assert "a.txt" in str(chat.history)
    check(pcs)


async def in_the_middle(chat, mercy, start) -> None:
    """`start` brings a.txt on its way; the bot is stopped there and started again. mercy can do it by then."""
    real = mercy.answers["receive"]
    held(mercy, "receive")
    await start()
    await chat.until(lambda: "◐ 1 of 1" in chat.text())
    await stop_bot()
    mercy.answers["receive"] = real
    await files_ui.wake(app_of(chat), bot.guarded)
    await idle()
    assert chat.text().startswith("a.txt") and mercy.saved == []                # nothing is done again by itself: asked again
    await chat.tap("Save on mercy")
    await idle()


@chatting
async def test_try_again_under_a_note_and_then_a_start_of_the_bot(chat, mercy, girni):
    gate = held(mercy, "receive")
    mercy.trouble = [RuntimeError("The line to Telegram broke.")]
    await chat.send("a.txt")
    await chat.tap("Save on mercy")
    await chat.command("/start")
    gate.set()
    await idle()
    await in_the_middle(chat, mercy, lambda: chat.tap("Try again", chat.notes()[0]))
    assert "✓ 1 file is on mercy" in chat.text() and not beside(chat)


@chatting
async def test_a_second_tap_on_a_new_panel_and_then_a_start_of_the_bot(chat, mercy, girni):
    await chat.send("a.txt")
    save = chat.button("Save on mercy").callback_data

    async def twice():
        await chat.press(save)
        await chat.command("/start")
        await chat.press(save)
    await in_the_middle(chat, mercy, twice)
    assert "✓ 1 file is on mercy" in chat.text() and "◐" not in chat.text()


@chatting
async def test_a_folder_that_hangs_does_not_hold_the_question(chat, mercy, girni):
    """An allowed folder on a network disk that is gone: the call of this PC has no limit of its own."""
    held(mercy, "targets")
    patience, assist.ASK = assist.ASK, 0.2
    try:
        await chat.send("a.txt")
    finally:
        assist.ASK = patience
    assert "asking" not in chat.text() and "Save on girni" in chat.labels() and "Save on mercy" not in chat.labels()

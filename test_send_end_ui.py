"""How files into a PC end when something is wrong: he has to hear it, and nothing may be called dealt with that is not."""
import asyncio

from telegram.error import NetworkError

import bot
import chatfiles
import files_ui
from fakefiles import app_of, beside, chatting, idle, pcs, swap  # noqa: F401


def silent(chat, pc, method: str, times: int) -> None:
    """Telegram takes no `method` for `times` tries, from the moment that `pc` has saved a file."""
    real = pc.answers["receive"]

    def saved(file, target):
        chat.fail[method] = [NetworkError("the line is gone")] * times
        return real(file, target)
    pc.answers["receive"] = saved


async def told_nothing_more(chat) -> None:
    before = len(chat.history)
    await files_ui.wake(app_of(chat), bot.guarded)
    await idle()
    assert len(chat.history) == before


@chatting
async def test_the_end_is_told_after_a_long_silence_of_telegram(chat, mercy, girni):
    await chat.send("a.txt")
    silent(chat, mercy, "edit_message_text", 5)                                 # longer than one `finish` tries
    await chat.tap("Save on mercy")
    await idle()
    assert "✓ 1 file is on mercy" in chat.text()
    await told_nothing_more(chat)


@chatting
async def test_an_end_that_he_has_not_got_is_told_after_the_next_start(chat, mercy, girni):
    await chat.send("a.txt", "b.txt")
    silent(chat, mercy, "edit_message_text", 100)
    await chat.tap("Save on mercy")
    await idle()                                                                # given up for now, as when the bot is stopped while it waits
    assert "✓" not in chat.text()
    chat.fail.clear()
    await files_ui.wake(app_of(chat), bot.guarded)
    await idle()
    assert "✓ 2 files are on mercy" in chat.text() and len(chat.bot_messages()) == 1
    assert len(mercy.did("receive")) == 2                                       # told, not brought again
    await told_nothing_more(chat)


@chatting
async def test_the_note_beside_the_panel_is_sent_until_telegram_takes_it(chat, mercy, girni):
    gate, real = asyncio.Event(), mercy.answers["receive"]

    async def slow(file, target):
        await gate.wait()
        return real(file, target)
    mercy.answers["receive"] = slow
    await chat.send("a.txt")
    await chat.tap("Save on mercy")
    await chat.until(lambda: "◐ 1 of 1" in chat.text())
    await chat.command("/start")
    chat.fail["send_message"] = [NetworkError("the line is gone")] * 4
    gate.set()
    await idle()
    assert beside(chat) == ["mercy › Files\n✓ 1 file is on mercy in Downloads/From Telegram."]
    await told_nothing_more(chat)


@chatting
async def test_a_name_that_was_taken_is_told(chat, mercy, girni):
    mercy.saved.append(("From Telegram", "notes.txt"))
    await chat.send("notes.txt", "b.txt")
    await chat.tap("Save on mercy")
    await idle()
    assert "The name was there already, so it is called notes (2).txt." in chat.text()


async def girni_listens(chat, mercy, girni) -> dict:
    """mercy goes off and girni's bot hears from now on. Gives what mercy could do, for `mercy_is_back`."""
    swap([mercy, girni])
    app_of(chat)
    there = dict(mercy.answers)
    mercy.answers.clear()
    return there


def mercy_is_back(chat, mercy, girni, there: dict) -> None:
    swap([mercy, girni])
    mercy.answers |= there
    app_of(chat)


@chatting
async def test_what_girni_could_not_save_can_still_go_somewhere_else(chat, mercy, girni):
    await chat.send("a.txt", "b.txt")
    await idle()
    there = await girni_listens(chat, mercy, girni)
    girni.trouble = [None, RuntimeError("The disk of girni is nearly full.")]
    await chat.tap("Save on girni")
    await idle()
    await chat.tap("Somewhere else")                                            # the chat is on girni, which knows its own question
    await idle()
    assert chat.text().startswith("b.txt ·") and "Save on girni" in chat.labels() and "Go to mercy" in chat.labels()
    mercy.answers |= there
    await chat.tap("Refresh")
    assert "Save on mercy" in chat.labels()


async def asked_by_girni(chat, mercy, girni) -> str:
    """girni's bot has asked and mercy's copy did not arrive. Gives what a button about mercy says of that question."""
    there = await girni_listens(chat, mercy, girni)
    await chat.send("a.txt")
    await idle()
    [(_, q)] = chatfiles.questions()
    mercy_is_back(chat, mercy, girni, there)
    chatfiles.QUESTIONS.unlink()
    return f"ft:mercy:{q['id']}:in"


@chatting
async def test_what_only_a_silent_pc_knows_is_not_called_dealt_with(chat, mercy, girni):
    save = await asked_by_girni(chat, mercy, girni)
    girni.answers.clear()                                                       # girni is off now
    await chat.press(save)
    await idle()
    assert "dealt with" not in chat.text() and "These files are not known here." in chat.text() and mercy.saved == girni.saved == []


@chatting
async def test_a_full_disk_does_not_make_a_question_of_girni_a_done_one(chat, mercy, girni):
    save = await asked_by_girni(chat, mercy, girni)
    real = chatfiles.keep_files

    def full(chat_id, question):
        raise OSError(28, "No space left on device")
    chatfiles.keep_files = full
    try:
        await chat.press(save)
        await idle()
        assert "These files are not known here." in chat.text() and "dealt with" not in chat.text() and mercy.saved == girni.saved == []
    finally:
        chatfiles.keep_files = real
    assert not chatfiles.questions()                                            # nothing was written down as done

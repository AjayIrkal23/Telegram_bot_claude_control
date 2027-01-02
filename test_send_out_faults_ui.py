"""Files out of a PC when things happen at an awkward moment: two taps at once, a start of the bot, a list that has changed. The pages are also
drawn from the agent's own code."""
import asyncio
import time

from telegram.error import NetworkError

import bot
import chatfiles
import files_out_ui
import files_ui
import panel
from fakechat import Chat
from fakefiles import MERCY, app_of, beside, chatting, held, home, idle, pcs, slow_popups, stop_bot, takes_files  # noqa: F401
from test_send_out_ui import Files, on_files_page
from vpc.agent import chatlook


async def one_marked(chat, mercy) -> Files:
    files = Files()
    takes_files(mercy, host=MERCY, chat_files=files)
    await on_files_page(chat)
    await chat.tap("deep ›")
    await chat.tap("n3.txt")
    return files


def notes() -> list[str]:
    return [q["state"] for _, q in chatfiles.questions() if q["id"].startswith("out-")]


@chatting
async def test_a_second_tap_just_before_the_end_shows_the_end(chat, mercy, girni):
    await one_marked(chat, mercy)
    gate = held(mercy, "vpc", "send")
    await chat.press("fs:mercy")
    with slow_popups("on their way") as answered:
        second = asyncio.ensure_future(chat.press("fs:mercy"))
        await asyncio.sleep(0)
        gate.set()
        await chat.until(lambda: not files_out_ui.SENDING)
        answered.set()
        await second
        await idle()
    assert chat.text() == "mercy › Files\n✓ 1 file sent."


@chatting
async def test_send_tapped_again_after_the_end_and_after_a_start_of_the_bot_shows_that_end(chat, mercy, girni):
    class Empty(Files):                                     # as the agent does: nothing marked is an error
        def __call__(self, do, id=None, page=0, chat=None):
            if do == "send" and not self.marked:
                self.asked.append((do, id, page, chat))
                raise RuntimeError(files_out_ui.NOTHING)
            return super().__call__(do, id, page, chat)
    files = Empty()
    takes_files(mercy, host=MERCY, chat_files=files)
    await on_files_page(chat)
    await chat.tap("deep ›")
    await chat.tap("n3.txt")
    await chat.press("fs:mercy")
    await idle()
    end = chat.text()
    assert "✓ 1 file sent." in end
    for restarts in (False, True):
        if restarts:
            await files_ui.wake(app_of(chat), bot.guarded)
            await idle()
        await chat.press("fs:mercy")
        await idle()
        assert chat.text() == end and files.marked == {}


@chatting
async def test_an_end_that_was_known_is_what_a_start_of_the_bot_tells(chat, mercy, girni):
    """Telegram is silent when the files have gone; the bot is started again before he has the end."""
    files = await one_marked(chat, mercy)
    files.result = {"failed": ["a.txt"], "why": "The line to Telegram broke."}
    gate = held(mercy, "vpc", "send")
    await chat.press("fs:mercy")
    chat.fail |= {"edit_message_text": [NetworkError("x")] * 50, "send_message": [NetworkError("x")] * 50}
    gate.set()
    await idle()
    chat.fail.clear()
    chat.history.clear()
    await files_ui.wake(app_of(chat), bot.guarded)
    await idle()
    assert "✕ Not sent: a.txt." in chat.text() and chat.button("Try again").api_kwargs == {"style": "primary"}
    assert chat.button("Try again").text == "↻ Try again"                       # as on every other page
    await chat.command("/start")                                                # what was owed is not told a second time by a tap
    await idle()
    assert sum("Files" in text for _, text in chat.history) == 1 and not beside(chat) and notes() == ["done"]


@chatting
async def test_send_again_under_a_note_and_then_a_start_of_the_bot(chat, mercy, girni):
    files = await one_marked(chat, mercy)
    files.result = {"sent": 0, "failed": ["n3.txt"], "why": "The line to Telegram broke."}
    gate = held(mercy, "vpc", "send")
    await chat.press("fs:mercy")
    await chat.command("/start")
    gate.set()
    await idle()
    gate.clear()
    await chat.tap("Try again", chat.notes()[0])
    assert "◐ Sending…" in chat.text()
    await stop_bot()
    await files_ui.wake(app_of(chat), bot.guarded)
    await idle()
    assert "The bot was started again" in chat.text() and not beside(chat)


@chatting
async def test_the_end_of_the_first_sending_does_not_end_the_second(chat, mercy, girni):
    """The first end is still owed when he sends again: a start of the bot has to know of the second one."""
    panel.AGAIN = (0, 0.3)
    await one_marked(chat, mercy)
    gate = held(mercy, "vpc", "send")
    await chat.press("fs:mercy")
    chat.fail |= {"edit_message_text": [NetworkError("x")], "send_message": [NetworkError("x")]}
    gate.set()
    await chat.until(lambda: chat.ctx.chat_data["panel"].owed)
    gate.clear()
    chat.fail.clear()
    await chat.press("fs:mercy")
    await asyncio.sleep(0.5)
    assert notes() == ["sending"]
    gate.set()
    await idle()
    assert notes() == ["done"]


@chatting
async def test_a_note_about_a_pc_that_is_gone_is_dropped(chat, mercy, girni):
    chatfiles.keep_files(1, {"id": "out-old", "by": "mercy", "state": "sending", "files": [], "target": ["old"], "panel": 5})
    await files_ui.wake(app_of(chat), bot.guarded)
    await idle()
    assert chat.history == [] and notes() == ["done"]


def test_the_pages_of_the_real_agent(pcs, home, monkeypatch):  # noqa: F811
    """What does not go leaves him in the folder where he is."""
    folder = home / "Downloads/<b>&"
    folder.mkdir(parents=True)
    for i in range(12):
        (folder / f"f{i:02}.txt").write_text("x" * i)
    monkeypatch.setattr(chatlook, "MOST", 1)
    look, until = chatlook.Look("w", {}), int(time.time()) + 600

    def chat_files(do, id=None, page=0):
        try:
            return {"until": until, **(look.mark(look.path(id)) if do == "mark" else look.view(id and look.path(id), page))}
        except Exception as e:
            raise RuntimeError(str(e)) from None                                # as it comes over the socket
    takes_files(pcs[0], host=MERCY, chat_files=chat_files)

    @chatting
    async def check(chat: Chat, *_):
        await on_files_page(chat)
        await chat.tap("Downloads ›")
        await chat.tap("<b>& ›")
        assert chat.labels()[:2] == ["f00.txt · 0 bytes", "f01.txt · 1 byte"]
        await chat.tap("›")
        await chat.tap("f09")
        assert chat.labels()[1] == "✓ f09.txt · 9 bytes" and "Send 1 file (9 bytes)" in chat.labels()
        assert await chat.tap("f10") == ["At most 1 files at once."] and chat.labels()[2] == "f10.txt · 10 bytes"
        await chat.tap("f09")
        (folder / "f11.txt").unlink()
        assert await chat.tap("f11") == ["That file is not there any more."]
        assert "› <b>&" in chat.text() and chat.labels()[:3] == ["f08.txt · 8 bytes", "f09.txt · 9 bytes", "f10.txt · 10 bytes"]
        look._paths.clear()                                                     # another yes: every button is from before
        look._words.clear()
        assert await chat.tap("f08") == ["That list is from before."] and chat.labels()[:2] == ["Home ›", "Downloads ›"]
    check(pcs)

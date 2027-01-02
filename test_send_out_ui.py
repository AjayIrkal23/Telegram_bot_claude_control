"""Files of a PC that go into the chat, driven by the labels of the buttons (ui-transfer.md 2 and 4)."""
import asyncio
import time

from telegram.error import NetworkError

import bot
import files_out_ui
import files_ui
import panel
from fakechat import Chat
from fakefiles import MB, MERCY, app_of, chatting, goes_to, idle, pcs, takes_files  # noqa: F401


class Files:
    """The answers of chat_files as contracts 22.5 have them, with two folders of its own."""

    def __init__(self):
        self.until, self.marked, self.asked, self.result = int(time.time()) + 600, {}, [], {}
        self.names = [f"n{i}.txt" for i in range(10)]
        self.places = ["deep"]

    def __call__(self, do, id=None, page=0, chat=None):
        self.asked.append((do, id, page, chat))
        if not self.until:
            return {"until": None}
        if do == "send":
            count, self.marked = len(self.marked), {}
            return {"until": self.until, "sent": count, "too_large": [], "failed": [], "why": ""} | self.result
        if do == "clear":
            self.marked = {}
        if do == "mark":
            if id not in [f"file-{name}" for name in self.names]:
                raise RuntimeError("That list is from before.")
            self.marked.pop(id) if id in self.marked else self.marked.update({id: 4 * MB})
            id, page = "folder", self.names.index(id[5:]) // 8
        rows = [(name, "dir", "folder" if name == "deep" else name) for name in self.places]
        if id is not None:
            rows = [(name, "file", f"file-{name}") for name in self.names]
        if id not in (None, "folder"):
            raise RuntimeError("That list is from before.")
        return {"until": self.until, "id": id, "label": "" if id is None else "deep <1>", "up": None, "page": page, "pages": -(-len(rows) // 8),
                "rows": [{"id": word, "name": name, "type": kind, "size": 4 * MB, "marked": word in self.marked}
                         for name, kind, word in rows[page * 8:page * 8 + 8]],
                "marked": {"n": len(self.marked), "bytes": sum(self.marked.values())}}


async def on_files_page(chat: Chat) -> None:
    await chat.command("/start")
    await chat.tap("mercy")
    await chat.tap("Files")


@chatting
async def test_the_way_to_files_is_on_the_page_of_a_pc_whose_app_runs(chat, mercy, girni):
    async def rows(pc: str) -> list[list[str]]:
        await chat.command("/start")
        await chat.tap(pc)
        return [[button.text for button in row] for row in chat.messages[chat.panel_id].markup.inline_keyboard]
    with_app = await rows("mercy")
    goes_to(chat, [mercy, girni])
    assert ["Face Guard", "Files"] in with_app and "Files" in sum(await rows("girni"), [])      # in one row with Face Guard
    goes_to(chat, [mercy, girni])
    for host, up in ((MERCY, False), (None, True)):                             # turned off, or not installed
        takes_files(mercy, host=host, up=up)
        without = await rows("mercy")
        assert ["Face Guard"] in without and "Files" not in sum(without, [])


@chatting
async def test_without_his_yes_the_way_leads_into_the_app(chat, mercy, girni):
    files = Files()
    files.until = None
    takes_files(mercy, host=MERCY, chat_files=files)
    await on_files_page(chat)
    assert "○ Not open." in chat.text() and "Whoever has your Telegram open cannot do it alone." in chat.text()
    assert chat.opens("Allow in the app") == f"https://{MERCY}/tg/?pc=mercy&view=chat-files" and chat.labels()[1:] == ["‹ mercy", "↻ Refresh"]
    for data in ("fo:mercy:folder:0", "fm:mercy:file-n1.txt", "fc:mercy:-:0", "fs:mercy"):
        await chat.press(data)
        await idle()
        assert "○ Not open." in chat.text()
    takes_files(girni)
    goes_to(chat, [mercy, girni])
    await chat.press("fl:girni")
    assert "Docketrun Assist is not running on girni." in chat.text()


@chatting
async def test_marking_and_sending(chat, mercy, girni):
    files = Files()
    takes_files(mercy, host=MERCY, chat_files=files)
    await on_files_page(chat)
    assert chat.text().startswith("mercy › Files\n● Open until ") and "Telegram keeps a copy" in chat.text()
    assert chat.labels() == ["deep ›", "‹ mercy", "↻ Refresh"]
    await chat.tap("deep ›")
    assert chat.text().startswith("mercy › Files › deep <1>\n") and chat.labels()[0] == "n0.txt · 4 MB" and "1 of 2" in chat.labels()
    await chat.tap("n3.txt")
    await chat.tap("›")
    await chat.tap("n9.txt")
    assert chat.labels()[:2] == ["n8.txt · 4 MB", "✓ n9.txt · 4 MB"] and "Send 2 files (8 MB)" in chat.labels()
    await chat.tap("Unmark all")
    assert "Send" not in str(chat.labels()) and chat.labels()[0] == "n8.txt · 4 MB"
    await chat.tap("n9.txt")
    real = mercy.answers["vpc"]

    def vpc(cmd, args=None):
        if args and args["do"] == "send":
            assert "◐ Sending…" in chat.text()
            chat.posted("n9.txt")
        return real(cmd, args)
    mercy.answers["vpc"] = vpc
    before = len(chat.bot_messages())
    await chat.tap("Send 1 file (4 MB)")
    await idle()
    assert files.asked[-1] == ("send", None, 0, 1)
    assert chat.text() == "mercy › Files\n✓ 1 file sent." and chat.labels() == ["Files", "‹ mercy"]
    assert chat.panel_id == max(chat.messages) and len(chat.bot_messages()) == before + 1          # the file, and the panel under it
    await chat.tap("Files")
    await chat.tap("deep ›")
    await chat.tap("Up")
    assert chat.labels()[0] == "deep ›"


@chatting
async def test_what_did_not_go_is_named(chat, mercy, girni):
    files = Files()
    takes_files(mercy, host=MERCY, chat_files=files)
    await on_files_page(chat)
    files.result = {"sent": 1, "too_large": ["film.mp4"], "failed": ["<a>.txt"], "why": "The line to Telegram broke."}
    await chat.press("fs:mercy")
    await idle()
    assert chat.text() == ("mercy › Files\n✓ 1 file sent.\n✕ Too large, the chat takes 50 MB a file: film.mp4.\n"
                           "✕ Not sent: <a>.txt. The line to Telegram broke.")
    assert chat.opens("Get it with the app") == f"https://{MERCY}/tg/?pc=mercy&view=files" and "↻ Try again" in chat.labels()
    files.result = {"sent": 0, "failed": ["a.txt"], "until": None, "why": "Stopped: it is not allowed any more."}
    await chat.press("fs:mercy")
    await idle()
    assert "Stopped: it is not allowed any more." in chat.text() and "↻ Try again" not in chat.labels()


@chatting
async def test_a_button_from_an_earlier_yes(chat, mercy, girni):
    takes_files(mercy, host=MERCY, chat_files=Files())
    await on_files_page(chat)
    for data in ("fo:mercy:zzz:0", "fm:mercy:zzz", "fc:mercy:zzz:0"):
        assert await chat.press(data) == ["That list is from before."]
        assert chat.labels()[0] == "deep ›"


def before_answering(pc, do: str, first) -> None:
    """`first()` runs, or is awaited, before the program of `pc` answers a `do` of chat_files."""
    real = pc.answers["vpc"]

    async def vpc(cmd, args=None):
        if args and args["do"] == do and (job := first()):
            await job
        return real(cmd, args)
    pc.answers["vpc"] = vpc


@chatting
async def test_the_places_have_pages_too(chat, mercy, girni):
    files = Files()
    files.places = [f"p{i}" for i in range(10)]
    takes_files(mercy, host=MERCY, chat_files=files)
    await on_files_page(chat)
    assert await chat.tap("›") == [""] and chat.labels()[:2] == ["p8 ›", "p9 ›"]


@chatting
async def test_a_second_tap_while_files_go_out_does_not_send_them_twice(chat, mercy, girni):
    files, gate = Files(), asyncio.Event()
    takes_files(mercy, host=MERCY, chat_files=files)
    await on_files_page(chat)
    await chat.tap("deep ›")
    await chat.tap("n3.txt")
    before_answering(mercy, "send", gate.wait)
    await chat.press("fs:mercy")
    assert await chat.press("fs:mercy") == ["They are on their way already."] and "◐ Sending…" in chat.text()
    gate.set()
    await idle()
    assert [asked[0] for asked in files.asked].count("send") == 1 and chat.text() == "mercy › Files\n✓ 1 file sent."


@chatting
async def test_a_start_of_the_bot_while_files_go_out_is_told(chat, mercy, girni):
    takes_files(mercy, host=MERCY, chat_files=Files())
    await on_files_page(chat)
    before_answering(mercy, "send", asyncio.Event().wait)
    await chat.press("fs:mercy")
    for task in panel.TASKS:                                                    # the bot stops here
        task.cancel()
    await idle()
    await files_ui.wake(app_of(chat), bot.guarded)
    await idle()
    assert "✕ The bot was started again while files were going out." in chat.text() and "Look again" in str(chat.labels())
    before = len(chat.history)
    await files_ui.wake(app_of(chat), bot.guarded)
    await idle()
    assert len(chat.history) == before                                          # said once


@chatting
async def test_a_program_that_hangs_does_not_hold_the_chat(chat, mercy, girni):
    takes_files(mercy, host=MERCY, chat_files=Files())
    await on_files_page(chat)
    before_answering(mercy, "open", asyncio.Event().wait)
    patience, files_out_ui.LOOK = files_out_ui.LOOK, 0.2
    try:
        await chat.tap("deep ›")
    finally:
        files_out_ui.LOOK = patience
    assert "✕ Does not answer." in chat.text()


@chatting
async def test_how_a_sending_ended_is_told_after_a_long_silence_of_telegram(chat, mercy, girni):
    files = Files()
    files.result = {"sent": 0, "failed": ["a.txt"], "why": "The line to Telegram broke."}
    takes_files(mercy, host=MERCY, chat_files=files)
    await on_files_page(chat)
    before_answering(mercy, "send", lambda: chat.fail.update(edit_message_text=[NetworkError("the line is gone")] * 5))
    await chat.press("fs:mercy")
    await idle()
    assert "✕ Not sent: a.txt." in chat.text()


@chatting
async def test_the_line_breaks_while_files_go_out(chat, mercy, girni):
    takes_files(mercy, host=MERCY, chat_files=Files())
    await on_files_page(chat)
    mercy.answers.pop("vpc")
    await chat.press("fs:mercy")
    await idle()
    assert "What was on its way may still arrive." in chat.text() and "↻ Look again" in chat.labels()

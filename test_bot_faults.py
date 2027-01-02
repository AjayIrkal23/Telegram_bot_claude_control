"""The bad cases of the panel and of a page: a silent Telegram, a junk state file, hostile names. Those of the listener are in
test_listener_faults.py."""
import asyncio
import json

from telegram.error import NetworkError, TimedOut

import panel
import project_views
import views
from fakechat import INFO, Chat
from projects import list_projects


def page(text="mercy\n✓ Saved.", again="fq:mercy:1234"):
    return text, [[views.button("Try again", again, "primary")], views.back("mercy", "m:mercy")]


def test_the_end_of_a_work_is_told_when_telegram_takes_something_again(two, monkeypatch):
    monkeypatch.setattr(panel, "AGAIN", (0, 0))

    async def run():
        chat = Chat()
        await chat.command("/start")
        state = panel.panel_for(chat.ctx, 1)
        screen = panel.Screen(chat, state, "fq:mercy:1234")
        chat.fail = {"edit_message_text": [TimedOut()] * 9, "send_message": [NetworkError("down")] * 9}
        await panel.finish(screen, page(), bad=True)
        assert chat.notes() == [] and json.loads(panel.STATE.read_text())["1"]["owed"]
        chat.restart()                                                   # the bot starts again: the news is still owed
        chat.fail = {}
        await chat.tap("mercy")
        await asyncio.gather(*panel.TASKS)
        note, = chat.notes()
        assert chat.text(note) == "mercy\n✓ Saved." and chat.labels(note) == ["Try again", "OK"]
        assert chat.buttons(note)[0].api_kwargs == {"style": "primary"} and json.loads(panel.STATE.read_text())["1"]["owed"] == []
        await chat.tap("‹ PCs")
        await asyncio.gather(*panel.TASKS)
        assert chat.notes() == [note]                                    # once

    asyncio.run(run())


def test_a_button_of_a_message_beside_the_panel_leaves_one_panel(two):
    async def run():
        chat = Chat()
        await chat.command("/start")
        first = chat.panel_id
        await panel.notify(chat, panel.panel_for(chat.ctx, 1), "✕ Did not arrive.", ([views.button("Open mercy", "m:mercy")],))
        note, = chat.notes()
        await chat.tap("Open mercy", note)
        assert note not in chat.messages and first not in chat.messages and "● mercy" in chat.text()
        assert len(chat.bot_messages()) == 1 and chat.notes() == []

    asyncio.run(run())


def test_a_junk_state_file_does_not_stop_the_bot(two):
    async def run():
        for junk in ("[]", '{"1": 5}', "{", '{"1": {"notices": null, "owed": 7, "told": []}}'):
            panel.STATE.write_text(junk)
            chat = Chat()
            await chat.command("/start")
            assert "Your PCs" in chat.text(), junk

    asyncio.run(run())


def test_a_name_with_half_a_character_does_not_break_a_page():
    """A chat title cut through the middle of an emoji, a folder whose name is no UTF-8: Telegram takes neither."""
    broken = "emoji \ud83d and \udcff"
    pages = [project_views.chats("mercy", broken, "k", [{"id": "1", "title": broken, "mtime": 0}]),
             project_views.projects("mercy", {"root": "/r", "names": ["no utf-8 \udcff"]}),     # a name read from the disk holds only these
             views.home([("mercy", RuntimeError(broken))]), views.broke("mercy", broken, "h"),
             views.pc_page("mercy", {**INFO, "account": broken, "github": broken}, False)]
    for text, rows in pages:
        text.encode()
        for button in (b for row in rows for b in row):
            button.text.encode()


def test_a_projects_folder_that_is_not_there_is_empty(tmp_path):
    assert list_projects(tmp_path / "gone") == []
    (tmp_path / "file").touch()
    assert list_projects(tmp_path / "file") == []


def test_a_link_that_may_not_be_followed_does_not_take_the_list_along(tmp_path):
    (tmp_path / "locked/inner").mkdir(parents=True)
    (tmp_path / "root/mine").mkdir(parents=True)
    (tmp_path / "root/link").symlink_to(tmp_path / "locked/inner")
    (tmp_path / "locked").chmod(0)
    try:
        assert list_projects(tmp_path / "root") == ["mine"] and list_projects(tmp_path / "locked") == []
    finally:
        (tmp_path / "locked").chmod(0o700)

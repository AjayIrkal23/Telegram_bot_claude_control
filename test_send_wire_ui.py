"""Files into a PC, all of it together: from the chat to the disk, over the wire of the real application, and within what Telegram takes."""
import asyncio
import json
import os

import pytest

import agent
import bot
import chatfiles
import files_ui
import files_views
from fakechat import Chat
from fakefiles import MB, MERCY, idle, pcs, waiting  # noqa: F401
from fakepcs import entry
from pcs import PCS
from vpc.common.files import telegram
from vpc.tests.test_chatfiles_api import TOKEN, FakeApi


def test_from_the_chat_to_the_disk(monkeypatch, tmp_path):
    """The real actions of this PC, with a Bot API of the test's own."""
    monkeypatch.setattr("ui.ALLOWED", {1})
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(files_ui, "GATHER", 0.05)
    monkeypatch.setattr(chatfiles, "ROOM", 0)
    for name in ("QUESTIONS", "BOOK", "ALLOWED"):
        monkeypatch.setattr(chatfiles, name, tmp_path / name)
    api, me = FakeApi(), entry("mercy")
    monkeypatch.setattr(telegram, "API", api.url)
    monkeypatch.setattr(PCS, "all", [me])                       # one PC, and it has no app: there is nothing to ask
    monkeypatch.setattr(PCS, "me", me)
    folder = tmp_path / "Downloads/From Telegram"
    folder.mkdir(parents=True)
    (folder / "a.txt").write_text("mine")

    async def run():
        chat = Chat()
        for i in (101, 102):
            api.add(f"id-{i}", b"new" * i)
        await chat.send(("document", "../a.txt", 303), ("document", "b.txt", 306))
        await idle()
        assert "✓ 2 files are on mercy" in chat.text() and "a (2).txt" in chat.text()
        assert "Somewhere else" not in str(chat.labels())       # there is no other place
        await chat.send("gone.txt")
        await idle()
        assert "invalid file_id" in chat.text() and TOKEN not in json.dumps([m.text for m in chat.messages.values()])
        await chat.press("fl:mercy")
        assert "Docketrun Assist is not running" in chat.text()
    try:
        asyncio.run(run())
    finally:
        api.close()
    assert sorted(os.listdir(folder)) == ["a (2).txt", "a.txt", "b.txt"] and (folder / "a.txt").read_text() == "mine"


def test_every_button_fits_into_what_telegram_takes():
    long, word = "a-very-long-name-of-a-pc", "x" * 8
    q = {"id": word, "files": [{"name": "n" * 200, "size": 5, "kind": "document", "at": 0, "why": "w" * 300}] * 30, "target": [long, "0" * 10]}
    folders = [{"key": f"{i:010}", "label": "f" * 200} for i in range(30)]
    row = {"id": word, "name": "n" * 200, "type": "file", "size": 10**12, "marked": True}
    view = {"until": 1766500000, "id": word, "label": "l" * 200, "up": word, "page": 10**6, "pages": 10**7,
            "rows": [row, row | {"type": "dir"}] * 4, "marked": {"n": 50, "bytes": 10**12}}
    pages = [files_views.question(long, q, [(long, folders)] * 2, [long], lambda view: "https://x/", True),
             files_views.result(long, q, lambda view: "https://x/"), files_views.folder(long, view, True),
             files_views.folder(long, view | {"id": None, "up": None}, True),
             files_views.closed(long, "https://x/"), files_views.lost(long),
             files_views.sent(long, {"sent": 1, "too_large": ["n" * 200] * 50, "failed": ["n" * 200] * 50, "why": "w" * 300, "until": 1}, None)]
    for text, rows in pages:
        assert len(text) < 4000 and len(rows) < 20
        for button in (one for row in rows for one in row):
            data = button.callback_data
            assert (data is None) == bool(button.web_app) and len((data or "").encode()) <= 64 and button.text
            if data and data not in ("h", "z"):
                kind, *parts = data.split(":", 3)
                assert len(parts) == bot.ROUTES[kind][1] + 1 and all(parts), data


@pytest.mark.parametrize("count, shown", [(0, "0 bytes"), (999, "999 bytes"), (1000, "1 KB"), (9_960, "10 KB"), (1_250_000, "1.2 MB"),
                                          (21 * MB, "21 MB"), (1_200 * MB, "1.2 GB"), (1, "1 byte"), (999_999, "1 MB"), (999_600_000, "1 GB")])
def test_sizes(count, shown):
    assert files_views.size(count) == shown


def test_what_is_long_keeps_the_part_that_matters():
    row = {"id": "i", "name": "n" * 200, "type": "file", "size": 1_200 * MB, "marked": True}
    view = {"until": 1766500000, "id": "f", "label": "l", "up": None, "page": 0, "pages": 1, "rows": [row], "marked": {"n": 1, "bytes": 5}}
    assert files_views.folder("mercy", view, False)[1][0][0].text.endswith("… · 1.2 GB")
    file = {"name": "a", "size": 5, "saved": {"name": "a", "folder": "/home/him/" + "x" * 3000 + "/here", "size": 5}}
    text, _ = files_views.result("mercy", {"id": "q", "files": [file], "target": ["mercy", "in"]}, lambda view: None)
    assert len(text) < 400 and "x/here</code>" in text


def test_folders_that_do_not_fit_are_counted():
    q = {"id": "q", "files": [{"name": "a", "size": 5}]}
    folders = [{"key": str(i), "label": f"f{i}"} for i in range(5)]

    def said(count: int) -> str:
        return files_views.question("mercy", q, [("mercy", folders[:count]), ("girni", folders)], [], lambda view: None, False)[0]
    assert "mercy allows 5 folders. Here are 4, the last used first." in said(5)
    assert "mercy allows" not in said(4) and "girni allows 5" in said(4)


def test_the_bot_hears_files_over_the_wire(pcs):
    """The filters of the real application: a photo and a document reach on_files, a sticker and a place on the map do not."""
    from telegram import Update
    from telegram.ext import Application
    from test_wire import CHAT, HIM, FakeTelegram, keys

    async def run():
        net = FakeTelegram()
        app = bot.build(Application.builder().token("1:x").request(net).get_updates_request(FakeTelegram()))
        await app.initialize()

        def update(number: int, **what):
            message = {"message_id": number, "date": 1766460000, "chat": CHAT, "from": HIM, **what}
            return app.process_update(Update.de_json({"update_id": number, "message": message}, app.bot))
        size = {"file_unique_id": "u", "width": 1, "height": 1}
        document = {"file_id": "d", "file_unique_id": "u", "file_name": "a.pdf", "file_size": 2000}
        photo = [{**size, "file_id": "s"}, {**size, "file_id": "l", "file_size": 5000}]
        await asyncio.gather(update(1, photo=photo, media_group_id="g", caption="x"),
                             update(2, document=document, media_group_id="g"),
                             update(3, location={"latitude": 1, "longitude": 2}))
        question = net.calls("sendMessage")
        assert len(question) == 1 and question[0]["text"].startswith("<b>2 files</b> · 7 KB")
        assert keys(question[0])[4]["web_app"] == {"url": f"https://{MERCY}/tg/?pc=mercy&view=files"}
        assert [f["file_id"] for f in waiting()[0]["files"]] == ["l", "d"]
        q = waiting()[0]
        chatfiles.keep_files(1, q | {"state": "new"})                           # and the real application after a start
        await bot.on_start(app)
        await idle()
        assert len(net.calls("sendMessage")) == 2 and "2 files" in net.calls("sendMessage")[1]["text"]
        await app.shutdown()
    asyncio.run(run())


def test_the_actions_that_the_chat_asks_for():
    assert {"targets", "receive", "keep_files", "kept_files", "vpc"} <= set(agent.OPS)

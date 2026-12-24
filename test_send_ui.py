"""Files that he sends into the chat for a PC, driven by the labels of the buttons (ui-transfer.md 2 and 4)."""
import asyncio
import json
import os
import time
from types import SimpleNamespace

import pytest

import agent
import bot
import chatfiles
import files_ui
import files_views
from fakechat import Chat
from fakefiles import GIRNI, MB, MERCY, beside, chatting, idle, pcs, takes_files, waiting  # noqa: F401
from pcs import PCS, Offline, Pc
from vpc.common.files import telegram
from vpc.tests.test_chatfiles_api import TOKEN, FakeApi


@chatting
async def test_an_album_is_one_question(chat, mercy, girni):
    await chat.command("/start")
    chat.history.clear()
    await chat.send(*[("photo", None, 1_400_000) for _ in range(10)])
    assert [kind for kind, _ in chat.history] == ["send"] and len(girni.did("targets")) == 1        # rung and asked once, not ten times
    assert chat.text().startswith("10 files · 14 MB\nWhere to?\nThey go to the folder From Telegram.")
    assert chat.labels() == ["Save on mercy", "Save on girni", "mercy · Downloads", "mercy · RLIPL", "Another folder…",
                             "Cancel", "↻ Refresh"]
    assert [b.api_kwargs.get("style") for b in chat.buttons()][:3] == ["primary", "primary", None]
    assert chat.opens("Another folder…") == f"https://{MERCY}/tg/?pc=mercy&view=files" and "Allow the chat to save here" in chat.text()
    assert "Telegram keeps a copy" in chat.text()
    assert len(chat.bot_messages()) == 1 and len(chat.his_messages()) == 10     # the panel only, and his files stay
    assert chat.panel_id == max(chat.messages)                                  # under them
    await chat.tap("mercy · RLIPL")
    await idle()
    assert chat.text() == "mercy › Files\n✓ 10 files are on mercy in Downloads/RLIPL." and len(mercy.saved) == 10 and girni.saved == []
    assert chat.opens("Show in the app") == f"https://{MERCY}/tg/?pc=mercy&view=transfers" and chat.labels()[-1] == "‹ mercy"
    assert len(chat.bot_messages()) == 1 and not waiting()
    await chat.send("one.pdf")
    assert chat.text() == "one.pdf · 1 KB\nWhere to?\nIt goes to the folder From Telegram."                 # the rest was said once


@chatting
async def test_twenty_files_one_after_the_other_are_one_panel(chat, mercy, girni):
    for i in range(20):
        await chat.send(f"n{i}.txt")
        assert len([m for m in chat.bot_messages() if m.markup]) == 1
    assert chat.text().startswith("20 files · 20 KB\nWhere to?") and chat.panel_id == max(chat.messages)
    await chat.tap("Save on girni")
    await idle()
    assert [name for _, name in girni.saved] == [f"n{i}.txt" for i in range(20)] and len(chat.bot_messages()) == 1


@chatting
async def test_a_file_of_every_kind_and_names_of_strangers(chat, mercy, girni):
    await chat.send("../../.bashrc", ("video", None), ("voice", None), ("audio", "song.mp3"), ("video_note", None), ("animation", "cat.mp4"),
                    "<b>x</b>.txt", ("document", None, None))
    await chat.tap("Save on mercy")
    await idle()
    shown = time.strftime("%Y-%m-%d %H.%M", time.localtime(1766460000))
    assert [name for _, name in mercy.saved] == ["bashrc", f"Video {shown}", f"Voice {shown}", "song.mp3", f"Video {shown.replace('.', ' (2).')}",
                                                 "cat.mp4", "b>.txt", f"File {shown}"]
    await chat.send("<i>&.txt")
    assert chat.text().startswith("<i>&.txt · 1 KB") and "&lt;i&gt;&amp;.txt" in chat.messages[chat.panel_id].text


@chatting
async def test_what_is_too_large_is_named_and_leads_to_the_app(chat, mercy, girni):
    await chat.send("a.txt", ("video", "film.mp4", 1_200 * MB), "b.txt")
    assert "2 files · 2 KB" in chat.text() and "✕ film.mp4 is 1.2 GB; the chat takes 20 MB." in chat.text()
    assert chat.opens("Send it with the app") == f"https://{MERCY}/tg/?pc=mercy&view=share"
    await chat.tap("Save on mercy")
    await idle()
    assert chat.text() == ("mercy › Files\n✓ 2 files are on mercy in Downloads/From Telegram.\n✕ film.mp4 is 1.2 GB; the chat takes 20 MB.")
    assert chat.opens("Send it with the app") and [args["file"]["name"] for args in mercy.did("receive")] == ["a.txt", "b.txt"]

    await chat.send(("document", "x.iso", 21 * MB))                             # nothing else: there is nothing to decide
    assert chat.text() == "✕ x.iso is 21 MB; the chat takes 20 MB." and chat.labels() == ["Send it with the app", "‹ PCs"]
    assert not waiting() and len(mercy.did("receive")) == 2
    await chat.send("c.txt")
    assert chat.text().startswith("c.txt")                                      # the large one does not come back


@chatting
async def test_a_pc_that_is_off_is_not_offered(chat, mercy, girni):
    girni.answers.clear()
    await chat.send("a.txt")
    assert "girni" not in chat.text() + str(chat.labels()) and chat.opens("Another folder…")
    mercy.answers.pop("targets")
    await chat.tap("Refresh")
    assert "✕ No PC answers now." in chat.text() and chat.labels() == ["Cancel", "↻ Refresh"]
    takes_files(girni)
    await chat.tap("Refresh")
    assert chat.labels()[0] == "Save on girni" and "Another folder…" in chat.labels()


@chatting
async def test_a_slow_pc_does_not_hold_the_question_up(chat, mercy, girni):
    gate, found = asyncio.Event(), girni.answers["targets"]

    async def slow():
        await gate.wait()
        return found
    girni.answers["targets"] = slow
    task = asyncio.ensure_future(chat.send("a.txt"))
    await chat.until(lambda: "◐ asking girni…" in chat.text())
    assert "Save on mercy" in chat.labels() and "Save on girni" not in chat.labels()
    gate.set()
    await task
    assert "asking" not in chat.text() and "Save on girni" in chat.labels() and len(chat.bot_messages()) == 1


@chatting
async def test_without_the_app_only_from_telegram_is_there(chat, mercy, girni):
    takes_files(mercy)
    girni.answers.clear()
    await chat.send("a.txt", ("video", "film.mp4", 30 * MB))
    assert chat.labels() == ["Save on mercy", "Cancel", "↻ Refresh"] and "in the app" not in chat.text()
    await chat.tap("Save on mercy")
    await idle()
    assert mercy.saved == [("From Telegram", "a.txt")] and chat.labels() == ["‹ mercy"]


@chatting
async def test_the_app_of_girni_when_the_one_of_mercy_does_not_load(chat, mercy, girni):
    takes_files(mercy, host=MERCY, up=False)
    await chat.send("a.txt", ("video", "film.mp4", 30 * MB))
    assert chat.opens("Send it with the app") == f"https://{GIRNI}/tg/?pc=girni&view=share"


@chatting
async def test_cancel_and_buttons_from_before(chat, mercy, girni):
    await chat.send("a.txt", "b.txt")
    old = chat.button("Save on mercy").callback_data
    await chat.tap("Cancel")
    assert "Not saved" in chat.text() and not waiting()
    await chat.press(old)
    await idle()
    assert "dealt with already" in chat.text() and mercy.saved == []
    await chat.send("c.txt")                                                    # the cancelled ones do not come back
    await chat.press(old)
    await idle()
    assert mercy.saved == [] and "dealt with already" in chat.text() and len(waiting()) == 1        # an old button never moves new files
    await chat.command("/start")
    await chat.tap("1 file: where to?")
    await chat.tap("Save on mercy")
    await idle()
    assert mercy.saved == [("From Telegram", "c.txt")]


@chatting
async def test_a_forged_folder_is_refused(chat, mercy, girni):
    await chat.send("a.txt")
    good = chat.button("mercy · RLIPL").callback_data
    for key in ("0123456789", "../../etc", "", "in "):
        await chat.press(good.rsplit(":", 1)[0] + ":" + key)
        await idle()
        assert "takes no files" in chat.text() and mercy.saved == []
    assert waiting()[0]["state"] == "partly"                                    # and nothing is lost by it
    await chat.tap("Somewhere else")
    await chat.tap("Save on girni")
    await idle()
    assert girni.saved == [("From Telegram", "a.txt")]


def test_a_stranger_gets_nothing(pcs):
    async def run():
        chat = Chat(user=666)
        await chat.send("a.txt", "b.txt")
        await idle()
        assert not chatfiles.questions() and not pcs[0].calls and not pcs[1].calls
        assert {m.text for m in chat.bot_messages()} == {"Not allowed."}
        chat.messages[200] = SimpleNamespace(text="x", markup=None, mine=False, old=False, fixed=False)
        for data in ("fl:mercy", "fs:mercy", "ft:mercy:abc:in", "fm:mercy:abc"):
            assert await chat.press(data, 200) == ["Not allowed."]
        assert not pcs[0].calls
    asyncio.run(run())


@chatting
async def test_he_goes_elsewhere_before_he_answers(chat, mercy, girni):
    await chat.send("a.txt", "b.txt")
    await chat.command("/start")
    assert chat.labels()[0] == "2 files: where to?"
    chat.restart()
    await chat.command("/start")
    assert chat.labels()[0] == "2 files: where to?"
    await chat.send("c.txt")                                                    # joins them
    assert chat.text().startswith("3 files")
    await chat.tap("Save on girni")
    await idle()
    await chat.command("/start")
    assert chat.labels()[0] == "mercy" and len(girni.saved) == 3


@chatting
async def test_he_moves_on_while_files_are_on_their_way(chat, mercy, girni):
    gate, real = asyncio.Event(), mercy.answers["receive"]

    async def slow(file, target):
        await gate.wait()
        return real(file, target)
    mercy.answers["receive"] = slow
    await chat.send("a.txt", "b.txt")
    await chat.tap("Save on mercy")
    await chat.until(lambda: "◐ 1 of 2 … a.txt" in chat.text())
    await chat.press(f"ft:mercy:{waiting()[0]['id']}:in")                       # a second tap does not bring them twice
    assert "◐ 1 of 2" in chat.text() and chat.toasts[-1] == "They are on their way already."
    await chat.send("new.txt")                                                  # these are a question of their own
    assert chat.text().startswith("new.txt")
    gate.set()
    await idle()
    assert mercy.saved == [("From Telegram", "a.txt"), ("From Telegram", "b.txt")]
    assert chat.text().startswith("new.txt") and beside(chat) == ["mercy › Files\n✓ 2 files are on mercy in Downloads/From Telegram."]


@chatting
async def test_girni_goes_off_in_the_middle(chat, mercy, girni):
    await chat.send("a.txt", "b.txt", "c.txt")
    girni.trouble = [None, Offline("girni")]
    await chat.tap("Save on girni")
    await idle()
    assert chat.text() == ("girni › Files\n✓ 1 file is on girni in Downloads/From Telegram.\n✕ b.txt, c.txt: girni does not answer.")
    assert len(girni.did("receive")) == 2                                       # the third was not tried against a PC that is off
    girni.trouble = [RuntimeError("The disk of girni is nearly full.")]
    await chat.tap("Try again")
    await idle()
    assert "✕ b.txt: The disk of girni is nearly full." in chat.text() and [name for _, name in girni.saved] == ["a.txt", "c.txt"]
    await chat.tap("Somewhere else")
    assert chat.text().startswith("b.txt")
    await chat.tap("mercy · Downloads")
    await idle()
    assert mercy.saved == [("Downloads", "b.txt")] and not waiting()


@chatting
async def test_a_name_that_was_taken_is_told(chat, mercy, girni):
    mercy.saved.append(("From Telegram", "notes.txt"))
    await chat.send("notes.txt", "b.txt")
    await chat.tap("Save on mercy")
    await idle()
    assert "The name was there already, so it is called notes (2).txt." in chat.text()


# all of it together, and what Telegram allows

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
    api, before = FakeApi(), PCS[:]
    monkeypatch.setattr(telegram, "API", api.url)
    PCS[:] = [Pc(0, "mercy", True)]
    folder = tmp_path / "Downloads/From Telegram"
    folder.mkdir(parents=True)
    (folder / "a.txt").write_text("mine")

    async def run():
        chat = Chat()
        for i in (101, 102):
            api.add(f"id-{i}", b"new" * i)
        await chat.send(("document", "../a.txt", 303), ("document", "b.txt", 306))
        await chat.tap("Save on mercy")
        await idle()
        assert "✓ 2 files are on mercy" in chat.text() and "a (2).txt" in chat.text()
        await chat.send("gone.txt")
        await chat.tap("Save on mercy")
        await idle()
        assert "invalid file_id" in chat.text() and TOKEN not in json.dumps([m.text for m in chat.messages.values()])
        await chat.press("fl:mercy")
        assert "Docketrun Assist is not running" in chat.text()
    try:
        asyncio.run(run())
    finally:
        PCS[:] = before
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
             files_views.closed(long, "https://x/"), files_views.lost(long),
             files_views.sent(long, {"sent": 1, "too_large": ["n" * 200] * 50, "failed": ["n" * 200] * 50, "why": "w" * 300, "until": 1}, None)]
    for text, rows in pages:
        assert len(text) < 4000 and len(rows) < 20
        for button in (one for row in rows for one in row):
            data = button.callback_data
            assert (data is None) == bool(button.web_app) and len((data or "").encode()) <= 64 and button.text
            if data and data not in ("h", "z"):
                kind, *parts = data.split(":", 3)
                assert len(parts) == bot.ROUTES[kind][1] + 1, data


@pytest.mark.parametrize("count, shown", [(0, "0 bytes"), (999, "999 bytes"), (1000, "1 KB"), (9_960, "10 KB"), (1_250_000, "1.2 MB"),
                                          (21 * MB, "21 MB"), (1_200 * MB, "1.2 GB")])
def test_sizes(count, shown):
    assert files_views.size(count) == shown


def test_the_bot_hears_files_over_the_wire(pcs):
    """The filters of the real application: a photo and a document reach on_files, a sticker and a place on the map do not."""
    from telegram import Update
    from telegram.ext import Application
    from test_wire import CHAT, HIM, FakeTelegram, keys

    async def run():
        net = FakeTelegram()
        app = bot.build(Application.builder().token("1:x").request(net).get_updates_request(FakeTelegram()))
        await app.initialize()
        await app.post_init(app)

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
        await app.post_init(app)
        await idle()
        assert len(net.calls("sendMessage")) == 2 and "2 files" in net.calls("sendMessage")[1]["text"]
        await app.shutdown()
    asyncio.run(run())


def test_the_actions_that_the_chat_asks_for():
    assert {"targets", "receive", "keep_files", "kept_files", "vpc"} <= set(agent.OPS)

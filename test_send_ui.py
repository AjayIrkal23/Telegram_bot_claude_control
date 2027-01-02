"""Files that he sends into the chat for a PC, driven by the labels of the buttons (ui-transfer.md 2 and 4)."""
import asyncio
import time

from fakefiles import GIRNI, MB, MERCY, beside, chatting, goes_to, idle, pcs, takes_files, waiting  # noqa: F401
from pcs import Offline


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
    goes_to(chat, [mercy, girni])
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
    assert chat.opens("Send it with the app") == f"https://{MERCY}/tg/?pc=mercy&view=files"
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
    assert "Save on girni" not in chat.labels() and "girni ·" not in str(chat.labels()) and chat.opens("Another folder…")
    assert "To save it on girni: go to girni and send the file again." in chat.text()     # the way to reach it, and nothing in its name
    mercy.answers.pop("targets")
    await chat.tap("Refresh")
    assert "✕ No PC answers now." in chat.text() and chat.labels() == ["Go to girni", "Cancel", "↻ Refresh"]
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
    assert chat.labels() == ["Save on mercy", "Go to girni", "Cancel", "↻ Refresh"] and "in the app" not in chat.text()
    await chat.tap("Save on mercy")
    await idle()
    assert mercy.saved == [("From Telegram", "a.txt")] and chat.labels() == ["‹ mercy"]


@chatting
async def test_the_app_of_girni_when_the_one_of_mercy_does_not_load(chat, mercy, girni):
    takes_files(mercy, host=MERCY, up=False)
    await chat.send("a.txt", ("video", "film.mp4", 30 * MB))
    assert chat.opens("Send it with the app") == f"https://{GIRNI}/tg/?pc=girni&view=files"


@chatting
async def test_the_many_folders_of_one_pc_do_not_push_out_those_of_the_other(chat, mercy, girni):
    takes_files(mercy, *[f"m{i}" for i in range(9)])
    takes_files(girni, "nas")
    await chat.send("a.txt")
    labels = chat.labels()
    assert [label for label in labels if "·" in label] == ["mercy · m0", "mercy · m1", "mercy · m2", "mercy · m3", "girni · nas"]
    takes_files(girni)                                                          # alone, mercy has all the room
    await chat.tap("Refresh")
    assert len([label for label in chat.labels() if "·" in label]) == 8


@chatting
async def test_cancel_and_buttons_from_before(chat, mercy, girni):
    await chat.send("a.txt", "b.txt")
    old = chat.button("Save on mercy").callback_data
    await chat.tap("Cancel")
    assert "Not saved. The files stay in the chat." in chat.text() and not waiting()
    await chat.press(old)
    await idle()
    assert "dealt with already" in chat.text() and mercy.saved == []
    await chat.send("one.txt")
    await chat.tap("Cancel")
    assert "Not saved. The file stays in the chat." in chat.text()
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
async def test_an_old_cancel_does_not_call_saved_files_not_saved(chat, mercy, girni):
    await chat.send("a.txt")
    old = chat.button("Cancel").callback_data
    await chat.tap("Save on mercy")
    await idle()
    await chat.press(old)
    assert "dealt with already" in chat.text() and "Not saved" not in chat.text()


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
    goes_to(chat, [mercy, girni])
    await chat.tap("Save on girni")
    await idle()
    assert girni.saved == [("From Telegram", "a.txt")]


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
    await chat.tap("Save on mercy")
    await idle()
    await chat.command("/start")
    assert chat.labels()[0] == "mercy" and len(mercy.saved) == 3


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
    for old in ("ft:mercy:{}:in", "fx:mercy:{}"):                               # a second tap does not bring them twice, and "Cancel" comes too late
        chat.toasts.clear()
        await chat.press(old.format(waiting()[0]["id"]))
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
    goes_to(chat, [mercy, girni])
    await chat.tap("Save on girni")
    await idle()
    assert chat.text() == ("girni › Files\n✓ 1 file is on girni in Downloads/From Telegram.\n✕ b.txt, c.txt: girni does not answer.")
    assert len(girni.did("receive")) == 2 and "↻ Try again" in chat.labels()    # the third was not tried against a PC that is off
    girni.trouble = [RuntimeError("The disk of girni is nearly full.")]
    await chat.tap("Try again")
    await idle()
    assert "✕ b.txt: The disk of girni is nearly full." in chat.text() and [name for _, name in girni.saved] == ["a.txt", "c.txt"]
    await chat.tap("Somewhere else")
    assert chat.text().startswith("b.txt")
    goes_to(chat, [mercy, girni])
    await chat.tap("mercy · Downloads")
    await idle()
    assert mercy.saved == [("Downloads", "b.txt")] and not waiting()

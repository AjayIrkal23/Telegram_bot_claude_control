"""Files for a PC that the bot is not on (contracts 22.4), what a work counts for (26.3), and who gets nothing."""
import asyncio
from types import SimpleNamespace

import chatfiles
import menu
import tasks
from fakechat import Chat
from fakefiles import MB, MERCY, chatting, goes_to, idle, pcs, takes_files  # noqa: F401
from test_send_out_ui import Files, on_files_page
from test_vpc_hooks import Menu, app_of


@chatting
async def test_a_pc_without_a_link_is_named_and_gets_nothing_until_it_has_one(chat, mercy, girni):
    girni.linked = False
    await chat.send("a.txt")
    assert "Save on girni" not in chat.labels() and "Go to girni" in chat.labels()
    assert "To save it on girni: go to girni and send the file again." in chat.text()     # one file
    assert girni.calls == [] and girni.kept == {}                                   # nothing in its name
    girni.linked = True
    await chat.tap("Refresh")
    assert "Save on girni" in chat.labels() and "Go to girni" not in chat.labels()
    assert list(girni.kept) == [q["id"] for _, q in chatfiles.questions()]          # it has the question before the page offers it


@chatting
async def test_a_file_that_he_was_sent_elsewhere_with_does_not_come_back_with_the_next_one(chat, mercy, girni):
    girni.linked = False
    await chat.send("a.txt")                        # "go to girni and send the file again": he does, and girni saves it
    await menu.on_listen(app_of(Menu()), True)      # later this PC has the chat again
    await chat.send("b.txt")
    assert "b.txt" in chat.text() and "2 files" not in chat.text()      # or a.txt would be saved here a second time


@chatting
async def test_two_files_for_a_pc_without_a_link_are_said_as_two(chat, mercy, girni):
    girni.linked = False
    await chat.send("a.txt", "b.txt")
    assert "To save them on girni: go to girni and send the files again." in chat.text()


@chatting
async def test_a_pc_that_did_not_get_the_question_is_not_offered(chat, mercy, girni):
    girni.answers["keep_files"] = lambda chat, question: False
    await chat.send("a.txt")
    assert "Save on girni" not in chat.labels() and "Go to girni" in chat.labels() and "go to girni" in chat.text()


@chatting
async def test_the_bringing_and_the_sending_count_for_the_tap_that_asked(chat, mercy, girni):
    files = Files()
    takes_files(mercy, host=MERCY, chat_files=files)
    held: list = []
    await chat.send("a.txt")
    token = tasks.COUNTING.set(held)
    try:
        await chat.tap("Save on mercy")
        assert len(held) == 1
        await idle()
        await on_files_page(chat)
        await chat.tap("deep ›")
        await chat.tap("n3.txt")
        await chat.tap("Send 1 file (4 MB)")
        assert len(held) == 2
    finally:
        tasks.COUNTING.reset(token)


@chatting
async def test_a_folder_with_a_file_that_is_too_large_says_so_before_it_is_marked(chat, mercy, girni):
    class Big(Files):
        def __call__(self, do, id=None, page=0, chat=None):
            view = super().__call__(do, id, page, chat)
            for row in view.get("rows", []):
                row["size"] = 60 * MB if row["name"] == "n1.txt" else row["size"]
            return view
    takes_files(mercy, host=MERCY, chat_files=Big())
    await on_files_page(chat)
    assert "50 MB" not in chat.text()                                              # the places
    await chat.tap("deep ›")
    assert "The chat takes at most 50 MB a file. Larger ones go with the app." in chat.text()


@chatting
async def test_unmark_all_tapped_twice_unmarks_once(chat, mercy, girni):
    files = Files()
    takes_files(mercy, host=MERCY, chat_files=files)
    await on_files_page(chat)
    await chat.tap("deep ›")
    await chat.tap("n3.txt")
    data = chat.button("Unmark all").callback_data
    await chat.press(data)
    await chat.press(data)
    assert files.marked == {} and "Send" not in str(chat.labels())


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

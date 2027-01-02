"""What is made of a copy from another PC that is kept, what a later one may change, and that nothing that lies in the store stops the start
of the bot or the noting of a file. mercy is this PC, girni the other one; what is refused is in test_peer_question.py."""
import json

import pytest

import bot
import chatfiles
import fakepcs
import files_kept
import files_ui
import peerway
from fakefiles import app_of, chatting, idle, pcs, swap  # noqa: F401
from pcs import PCS
from test_peer_question import file, hears, mine, question, real, run, starts  # noqa: F401


def test_a_copy_of_a_waiting_question_changes_only_how_far_it_is(real):
    other = [file("attackers", name="his.txt", saved={"name": "his.txt", "folder": "/f", "size": 10}), file("more", 2)]

    async def inside():
        chatfiles.keep_files(1, mine(given=["girni"]))
        await hears(question("aaaa1111", state="partly", files=other, target=["girni", "in"], given=["mercy"]))
        saved = file("his", saved={"name": "his.txt", "folder": "/f", "size": 10, "pc": "girni"})
        assert chatfiles.kept_files(1, "aaaa1111") == mine("partly", given=["girni"]) | {"by": "girni", "files": [saved]}
        # it says it holds the question now: that does not let it add to a question of this bot
        await hears(question("aaaa1111", state="asked", files=other))
        assert [f["file_id"] for f in chatfiles.kept_files(1, "aaaa1111")["files"]] == ["his"]

    run(inside())


def test_why_a_file_did_not_arrive_is_taken_and_goes_when_it_has(real):
    async def inside():
        chatfiles.keep_files(1, mine())
        await hears(question("aaaa1111", state="partly", files=[file("x", why="girni does not answer.")]))
        assert chatfiles.kept_files(1, "aaaa1111")["files"] == [file("his", why="girni does not answer.")]
        saved = {"name": "his.txt", "folder": "/f", "size": 10}
        await hears(question("aaaa1111", state="done", files=[file("x", saved=saved)]))
        assert chatfiles.kept_files(1, "aaaa1111")["files"] == [file("his", saved=saved | {"pc": "girni"})]

    run(inside())


def third(monkeypatch) -> None:
    """studio joined as well: on the bot's list with its address, and linked with this PC, or no question could come from it."""
    studio, linked = fakepcs.entry("studio"), peerway.rows

    async def rows():
        return [*await linked(), {"name": "studio", "host": studio.host, "online": True}]

    monkeypatch.setattr(PCS, "all", [*PCS.all, studio])
    monkeypatch.setattr(peerway, "rows", rows)


def test_files_that_join_reach_the_copy_and_only_from_the_pc_that_asked(real, monkeypatch):
    third(monkeypatch)
    grown = [file("theirs"), file("later", 2)]

    async def inside():
        await hears(question(state="asked"))
        for state in ("asked", "asked"):    # a third PC, also a second time: it does not become the one that asked
            await hears(question(by="studio", state=state, files=[file("theirs"), file("attackers", 3)]), sender="studio")
        assert chatfiles.kept_files(1, "0badc0de")["files"] == [file("theirs")]
        await hears(question(state="asked"))                # girni has it again: only then can a file join it there
        await hears(question(state="asked", files=grown))
        assert chatfiles.kept_files(1, "0badc0de")["files"] == grown

    run(inside())


def test_a_peers_copies_never_push_out_a_question_of_his(real):
    async def inside():
        chatfiles.keep_files(1, mine())
        for number in range(30):
            await hears(question(f"{number:08x}"))
        kept = [q["id"] for _, q in chatfiles.questions()]
        assert "aaaa1111" in kept and len(kept) == 21 and "0000001d" in kept

    run(inside())


BAD = {
    "sent without a target": question("bbbb2222", "mercy", state="sent"),
    "busy without a target": question("bbbb2222", "mercy", state="busy",
                                      files=[file("a", saved={"name": "a.txt", "folder": "/f", "size": 10})]),
    "news without a target": question("bbbb2222", "mercy", state="done", news=True),
    "files that are no list": question("bbbb2222", "mercy", files="x"),
    "a file that is no object": question("bbbb2222", "mercy", files=["x"]),
    "a state that is none": question("bbbb2222", "mercy", state=["new"], news=True),
    "an id that is none": question(["x"], "mercy"),
}


@pytest.mark.parametrize("bad", BAD.values(), ids=BAD)
def test_a_bad_entry_in_the_store_does_not_hold_up_his_other_questions(real, bad):
    async def inside():
        chatfiles.QUESTIONS.write_text(json.dumps({"1": {"bbbb2222": bad, "aaaa1111": mine("new")}}))
        [(chat, text)] = await starts()
        assert chat == 1 and "his.txt" in text

    run(inside())


def test_a_chat_that_is_no_number_does_not_hold_up_his_questions(real):
    async def inside():
        chatfiles.QUESTIONS.write_text(json.dumps({"x": {"y": mine("new")}, "1": {"aaaa1111": mine("new")}}))
        [(chat, text)] = await starts()
        assert chat == 1 and "his.txt" in text

    run(inside())


def test_a_start_says_nothing_about_a_sending_that_is_over(real, caplog):
    async def inside():
        chatfiles.keep_files(1, {"id": "out-girni", "by": "mercy", "state": "done", "files": [], "target": ["girni"], "panel": 5})
        assert await starts() == [] and "skipped" not in caplog.text

    run(inside())


def test_a_question_that_was_kept_for_another_chat_before_is_not_sent_there(real):
    async def inside():
        chatfiles.keep_files(999, question("bbbb2222", "mercy"))
        assert await starts() == []

    run(inside())


@pytest.mark.parametrize("name", ["files that are no list", "a file that is no object", "an id that is none"])
def test_a_bad_entry_does_not_keep_his_next_file_from_being_noted(pcs, name):
    @chatting
    async def check(chat, mercy, girni):
        chatfiles.QUESTIONS.write_text(json.dumps({"1": {"bbbb2222": BAD[name]}}))
        await chat.send("new.txt")
        assert chat.text().startswith("new.txt")

    check(pcs)


@chatting
async def test_the_question_moves_with_him_is_answered_there_and_nothing_is_saved_twice(chat, mercy, girni):
    """Both ways over the link, each PC with a store of its own."""
    wire = []

    def carry(chat, question):
        wire.append(json.loads(json.dumps(question)))

    girni.answers["keep_files"] = carry
    await chat.send("a.txt")
    await idle()
    await chat.send("b.txt")                # joins the question, and girni gets another copy of it
    await idle()
    swap([mercy, girni])                    # the tap names girni: its bot listens now
    app_of(chat)
    girni.answers["keep_files"], mercy.answers["keep_files"] = chatfiles.keep_files, carry
    copies = list(wire)
    wire.clear()
    for copy in copies:
        await hears(copy, sender="mercy")
    await chat.tap("Save on girni")
    await idle()
    assert [name for _, name in girni.saved] == ["a.txt", "b.txt"]
    swap([mercy, girni])                    # mercy has the chat again, and hears how it ended
    app = app_of(chat)
    mercy.answers["keep_files"] = chatfiles.keep_files
    for copy in list(wire):
        await hears(copy, sender="girni")
    [(_, q)] = chatfiles.questions()
    assert q["state"] == "done" and q["by"] == "girni" and all(f["saved"] for f in q["files"])
    await files_ui.wake(app, bot.guarded)
    await idle()
    await chat.send("c.txt")
    assert chat.text().startswith("c.txt · 1 KB") and mercy.saved == [] and len(girni.saved) == 2


SAVED = {"name": "his.txt", "folder": "/f", "size": 10}


def test_a_saved_from_a_peer_keeps_its_pc_and_never_goes_over_one_of_this_pc(real):
    async def inside():
        chatfiles.keep_files(1, mine("partly") | {"files": [file("his", saved=SAVED), file("two", 2, why="no room")]})
        other = SAVED | {"folder": "/girni"}
        await hears(question("aaaa1111", state="done", files=[file("x", saved=other), file("y", 2, saved=other)]))
        kept = chatfiles.kept_files(1, "aaaa1111")
        assert kept["files"] == [file("his", saved=SAVED), file("two", 2, saved=other | {"pc": "girni"})]
        assert files_kept.sound(kept)                                   # the other PC takes it in this form
        # what girni tells of a third PC, or later of the same file, keeps the PC that has it
        await hears(question("aaaa1111", state="done", files=[file("y", 2, saved=other | {"pc": "studio"})]))
        assert chatfiles.kept_files(1, "aaaa1111")["files"][1]["saved"]["pc"] == "studio"
        await hears(question(state="partly", files=[file("theirs", saved=SAVED)]))      # a first copy
        assert chatfiles.kept_files(1, "0badc0de")["files"][0]["saved"] == SAVED | {"pc": "girni"}

    run(inside())


def test_nothing_is_taken_while_this_pc_saves_the_files(real):
    async def inside():
        chatfiles.keep_files(1, mine("busy", target=["mercy", "in"]))
        before = chatfiles.QUESTIONS.read_bytes()
        told = await hears(question("aaaa1111", state="done", files=[file("x", saved=SAVED), file("more", 2)]))
        assert chatfiles.QUESTIONS.read_bytes() == before and not told.woke

    run(inside())


def test_files_join_only_while_the_question_is_at_the_pc_that_it_came_from(real):
    async def inside():
        chatfiles.keep_files(1, question(by="mercy", state="partly", origin="girni"))       # mercy has taken it over
        await hears(question(state="asked", files=[file("theirs"), file("later", 2)]))
        assert [f["file_id"] for f in chatfiles.kept_files(1, "0badc0de")["files"]] == ["theirs"]

    run(inside())


def test_each_pc_pushes_out_its_own_copies_only(real, monkeypatch):
    third(monkeypatch)

    async def inside():
        chatfiles.keep_files(1, mine())
        await hears(question("eeee1111"))
        for number in range(30):
            await hears(question(f"{number:08x}", by="studio"), sender="studio")
        kept = [q["id"] for _, q in chatfiles.questions()]
        assert "aaaa1111" in kept and "eeee1111" in kept and "0000001d" in kept and len(kept) == 22

    run(inside())


@chatting
async def test_new_files_do_not_join_a_copy_that_this_pc_has_taken_over(chat, mercy, girni):
    """The PC that asked would not add them to its own: one of the two buttons would save without them."""
    chatfiles.keep_files(1, question("bbbb2222", "mercy", state="asked", origin="girni"))
    await chat.send("new.txt")
    assert chat.text().startswith("new.txt")

"""A PC that calls itself like another one (contracts 26.7, 27.4): what comes over its link counts only for the PC that the bot's list has at
its address. mercy is this PC, with the real peerway and the real check and mailbox of its agent; the other PC says what suits it."""
import asyncio
import json
from types import SimpleNamespace

import pytest

import agent
import chatfiles
import fakepcs
import lockall
import peerway
import vpc_menu
import vpc_tap
import vpc_ui
import vpc_views
from fakefiles import GIRNI, MERCY, chatting, idle, pcs  # noqa: F401
from fakeside import known_as
from pcs import PCS
from vpc.agent.peerbox import Box
from vpc.agent.peerops import Answers

REAL = {name: getattr(peerway, name) for name in
        ("_ask", "rows", "home", "card", "page", "targets", "question", "lock_all", "tell", "bye", "state", "claims", "forget")}
BAD, BOT = "pc-bad.docketrun.in", 7


# what the other PC answers: it would take every file and every lock
TAKES = {"targets": [{"key": "in", "label": "From Telegram"}], "question": True, "yours": True, "page": {"host": BAD, "up": True},
         "lock_all": {"locked": ["girni"], "missed": []}, "card": {"bot": {"id": BOT}}}


@pytest.fixture
def linked(pcs, monkeypatch, tmp_path):  # noqa: F811
    """linked(name, host): a PC at that address is joined with mercy and calls itself so. The bot's list has girni at its own address."""
    known_as("mercy", host=MERCY)
    known_as("girni", host=GIRNI)
    pcs[0].answers["keep_files"] = chatfiles.keep_files                 # the store on mercy's disk, as agent.OPS writes it

    def make(name: str = "girni", host: str = BAD):
        got, clock = [], SimpleNamespace(now=lambda: 1_800_000_000.0, mono=lambda: 0.0)
        box = Box(SimpleNamespace(clock=clock, pc="mercy"), str(tmp_path / f"box-{name}.json"))
        links = SimpleNamespace(app=None, bot={"id": BOT}, cards={host: TAKES["card"]}, box=box, name=lambda _: name,
                                listed=lambda: [SimpleNamespace(host=host, bot_id=BOT)])

        async def vpc(cmd, args=None):
            """ctl of the agent, which finds the PC of a `peer` by its name."""
            if cmd == "peers":
                return {"rows": [{"name": name, "host": host, "online": True, "page": "mine", "bot_id": BOT}], "home": None}
            if cmd != "peer" or args["pc"] != name:
                raise RuntimeError("There is no such PC.")
            got.append((args["op"], args["args"]))
            return TAKES.get(args["op"])
        monkeypatch.setattr(agent, "vpc", vpc)
        for what, real in REAL.items():
            monkeypatch.setattr(peerway, what, real)

        async def says(op: str, args: dict):
            """What it sends goes through the check of the agent to the bot. Returns (taken, what the bot has heard, the panel)."""
            sent = asyncio.create_task(Answers(links).answer(host, op, json.loads(json.dumps(args))))
            item = await box.wait(1)
            assert await sent is True
            bot = SimpleNamespace(bot=None, bot_data={}, chat_data={1: {}})
            taken = await peerway.on_message(bot, PCS, asyncio.Event())(item)
            return taken, bot.bot_data.get("heard", []), getattr(bot.chat_data[1].get("panel"), "message", None)
        return SimpleNamespace(got=got, says=says)
    return make


def copy(ident: str = "0badc0de", by: str = "girni", **more) -> dict:
    return {"id": ident, "by": by, "state": "new", "files": [{"file_id": "f", "name": "f.txt", "size": 1, "kind": "document", "at": 0, "message": 1}]} | more


@pytest.mark.parametrize("address", [GIRNI, ""], ids=["girni has the app", "girni has the bot alone"])
def test_a_pc_with_the_name_of_another_gets_nothing_and_its_word_changes_nothing(linked, pcs, address):  # noqa: F811
    known_as("girni", host=address)
    bad = linked()

    @chatting
    async def steps(chat, mercy, girni):
        await chat.send("salary.pdf")
        await idle()
        assert bad.got == [] and "Save on girni" not in chat.labels()       # neither the folders are asked nor the name of a file sent
        [(_, mine)] = chatfiles.questions()
        for state in ("busy", "done"):
            assert await bad.says("question", {"chat": 1, "question": mine | {"by": "girni", "state": state}}) == (True, [], None)
        assert await bad.says("question", {"chat": 1, "question": copy()}) == (True, [], None)
        assert [q for _, q in chatfiles.questions()] == [mine]
        assert await bad.says("yours", {"update": 5, "panel": 99}) == (True, [], None) and await bad.says("bye", {}) == (True, [], None)
        girni_now = PCS.named("girni")
        assert [await ask(girni_now) for ask in (peerway.card, peerway.page, peerway.targets, peerway.lock_all)] == [None] * 4
        assert await peerway.tell(girni_now, 5, 9) is None and bad.got == []
    steps(pcs)


@pytest.mark.parametrize("name", ["laptop", "mercy"])
def test_a_pc_that_this_bot_does_not_have_is_not_heard(linked, name):
    async def run():
        bad = linked(name)
        assert await bad.says("question", {"chat": 1, "question": copy(by=name)}) == (True, [], None)
        assert await bad.says("yours", {"update": 5, "panel": 99}) == (True, [], None) and chatfiles.questions() == []
    asyncio.run(run())


def test_the_pc_at_its_own_address_is_heard_and_asked(linked):
    async def run():
        girni = linked(host=GIRNI)
        assert await girni.says("question", {"chat": 1, "question": copy()}) == (True, [("girni", "question")], None)
        assert await girni.says("yours", {"update": 5, "panel": 99}) == (True, [("girni", "yours")], 99)
        assert [q["by"] for _, q in chatfiles.questions()] == ["girni"]
        assert (await peerway.targets(PCS.named("girni")))[0]["key"] == "in" and await peerway.question(PCS.named("girni"), 1, copy())
        assert [op for op, _ in girni.got] == ["targets", "question"]
    asyncio.run(run())


@pytest.mark.parametrize("before", [{"name": "attic"}, {"host": "pc-before.docketrun.in"}], ids=["a new name", "set up again under its name"])
def test_a_list_that_is_older_than_the_change_is_read_again_first(linked, monkeypatch, before):
    now = PCS.named("girni")
    known_as("girni", **before)
    answers = [False, True]                                             # Telegram does not answer the first time

    async def refresh(bot, owner, force=False):
        if answers[0]:
            PCS.all = [now if e.id == now.id else e for e in PCS.all]
        return answers.pop(0)
    monkeypatch.setattr(PCS, "refresh", refresh)

    async def run():
        girni = linked(host=GIRNI)
        assert await girni.says("question", {"chat": 1, "question": copy()}) == (False, [], None)           # kept, not lost
        assert await girni.says("question", {"chat": 1, "question": copy("0badc0d2")}) == (True, [("girni", "question")], None)
    asyncio.run(run())


def test_a_question_waits_while_the_app_does_not_say_who_is_joined(linked, monkeypatch):
    async def run():
        girni = linked(host=GIRNI)
        vpc = agent.vpc

        async def silent(cmd, args=None):
            if cmd == "peers":
                raise RuntimeError("Docketrun Assist on mercy did not answer in time.")
            return await vpc(cmd, args)
        monkeypatch.setattr(agent, "vpc", silent)
        assert await girni.says("question", {"chat": 1, "question": copy()}) == (False, [], None)
    asyncio.run(run())


def test_both_requests_to_a_slow_agent_together_take_no_longer_than_one(linked, monkeypatch):
    monkeypatch.setattr(peerway, "WAIT", 0.3)

    async def run():
        girni = linked(host=GIRNI)
        vpc = agent.vpc

        async def slow(cmd, args=None):
            await asyncio.sleep(0.2)
            return await vpc(cmd, args)
        monkeypatch.setattr(agent, "vpc", slow)
        assert await peerway.card(PCS.named("girni")) is None and girni.got == []
    asyncio.run(run())


STUDIO = "pc-studio.docketrun.in"
LIST = {"name": "girni", "host": GIRNI, "online": True, "page": "mine", "bot_id": BOT}


@pytest.mark.parametrize("row, answer, locked, unsure, missed", [
    ({}, {"locked": ["girni"], "missed": []}, ["girni"], [], ["studio"]),
    ({}, {"locked": ["girni", "studio", "mercy"], "missed": []}, ["girni"], [], ["studio"]),
    ({}, {"locked": ["studio"], "missed": ["girni"]}, [], ["girni"], ["studio"]),
    ({}, {"locked": ["workbench"], "missed": []}, ["girni"], [], ["studio"]),
    ({}, {"locked": ["girni", "attic"], "missed": ["shed"]}, ["girni"], ["attic", "shed"], ["studio"]),
    ({}, {"locked": [{"a": 1}, 5, None, "<b>", "x" * 99], "missed": "studio"}, [], ["girni"], ["studio"]),
    ({"page": "theirs"}, {"locked": ["girni", "studio"], "missed": []}, ["girni", "studio"], [], []),
    ({"page": "theirs"}, {"locked": ["girni", "mercy"], "missed": ["studio", "shed"]}, ["girni"], ["shed"], ["studio"]),
    ({"page": "theirs"}, {"locked": ["studio"], "missed": ["girni"]}, ["studio"], ["girni"], []),
    ({"page": "theirs"}, {"locked": [], "missed": ["studio"]}, [], ["girni"], ["studio"]),
    ({"host": BAD, "bot_id": 999}, {"locked": ["girni", "studio"], "missed": []}, [], [], ["girni", "studio"]),
    ({}, None, [], [], ["girni", "studio"]),
], ids=["honest", "it speaks for others", "for another one alone", "it has a new name", "it has more of its own", "junk", "the listing PC", "the listing PC of me",
        "the listing PC itself is open", "the listing PC does not speak of itself", "it has taken the name", "no answer"])
def test_lock_everything_believes_each_pc_about_itself_alone(linked, monkeypatch, row, answer, locked, unsure, missed):
    """studio is on the bot's list and not reached; only the PC whose page lists all may say that it is locked. girni answers: when it does not
    say that it is locked itself, it is not confirmed, and never "not reached"."""
    async def rows():
        return [LIST | row]

    async def lock_all(entry):
        return answer

    async def not_taken(cmd, **args):
        raise RuntimeError("Docketrun Assist is not running on mercy.")

    monkeypatch.setattr(peerway, "rows", rows)
    monkeypatch.setattr(peerway, "lock_all", lock_all)
    monkeypatch.setattr(vpc_menu, "installed", lambda: True)
    monkeypatch.setattr(lockall, "call", not_taken)
    monkeypatch.setattr(PCS, "all", [*PCS.all, fakepcs.entry("studio", host=STUDIO)])

    async def run():
        done, not_sure, away, other_bot, why = await lockall.lock_all(SimpleNamespace(id=BOT))
        assert (sorted(done), sorted(not_sure), sorted(away), other_bot) == (locked, unsure, missed, []) and why
    asyncio.run(run())


@pytest.mark.parametrize("hosts", [(BAD, GIRNI), (GIRNI, BAD)])
def test_a_name_that_two_joined_pcs_have_counts_for_neither(linked, monkeypatch, hosts):
    """vpc-root takes no second one; the app would ask the first of them, whichever that is."""
    async def run():
        girni = linked(host=GIRNI)
        vpc = agent.vpc

        async def two_rows(cmd, args=None):
            return {"rows": [LIST | {"host": host} for host in hosts], "home": None} if cmd == "peers" else await vpc(cmd, args)
        monkeypatch.setattr(agent, "vpc", two_rows)
        assert await peerway.card(PCS.named("girni")) is None and await peerway.lock_all(PCS.named("girni")) is None and girni.got == []
        assert await girni.says("yours", {"update": 5, "panel": 99}) == (True, [], None)
    asyncio.run(run())


def test_the_page_and_the_popup_say_who_did_not_confirm_and_who_was_not_reached(pcs, monkeypatch):  # noqa: F811
    monkeypatch.setattr(PCS, "all", [*PCS.all, fakepcs.entry("studio", host=STUDIO), fakepcs.entry("lab", host="pc-lab.docketrun.in")])

    async def found(bot):
        return ["mercy"], ["studio"], ["girni", "lab"], [], []
    monkeypatch.setattr(vpc_tap, "lock_all", found)
    monkeypatch.setattr(vpc_ui, "lock_all", found)

    @chatting
    async def steps(chat, mercy, girni):
        await chat.command("/lock")
        assert "✓ Locked: mercy. Not confirmed: studio. Not reached from here: girni, lab." in chat.text()
        assert [chat.button(f"Lock {name}").callback_data for name in ("studio", "girni", "lab")] == ["vpc:lock:studio", "vpc:lock:girni", "vpc:lock:lab"]
        assert await chat.press("vpc:lock:studio") == ["Locked: mercy. Not confirmed: studio. Not reached from here: girni, lab."]
    steps(pcs)


def test_when_nothing_was_locked_the_two_groups_stand_below():
    text, _ = vpc_views.locked("girni", [], ["lab"], ["mercy"], [], ["off"], "m")
    assert text.split("\n")[1:] == ["✕ Nothing was locked.", "Not confirmed: lab.", "Not reached from here: mercy.", "✕ off"]
    assert vpc_views.locked("girni", [], ["lab"], [], [], [], "m")[0].split("\n")[1:] == ["✕ Nothing was locked.", "Not confirmed: lab."]

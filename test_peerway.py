"""The way to the other PCs through the agent (contracts 26.7): None without an agent, with an older one and with one that is slow."""
import asyncio
import json
from types import SimpleNamespace

import pytest

import agent
import board
import chatfiles
import peerway
import ui
from fakepcs import entry, listing, pcs, three
from pcs import PCS


class Agent:
    """The socket of the chat: what it answers for each request, and what was asked."""

    def __init__(self, folder, **answers):
        self.path, self.answers, self.asked = folder / "vpc" / "ctl.sock", answers, []

    async def __aenter__(self):
        self.path.parent.mkdir(exist_ok=True)
        self.server = await asyncio.start_unix_server(self.serve, str(self.path))
        return self

    async def __aexit__(self, *_):
        self.server.close()
        self.path.unlink(missing_ok=True)

    async def serve(self, reader, writer):
        ask = json.loads(await reader.readline())
        self.asked.append((ask["cmd"], ask["args"]))
        answer = self.answers.get(ask["cmd"], {"error": "Docketrun Assist does not know this request."})
        if callable(answer):
            answer = await answer(ask["args"])
        writer.write(json.dumps(answer).encode() + b"\n")
        writer.close()


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))     # never the agent that runs on this PC
    return tmp_path


MERCY = three().named("mercy")
LINK = {"name": "mercy", "host": MERCY.host, "online": True}


def test_without_an_agent_everything_answers_nothing():
    async def run():
        assert await peerway.rows() == [] == await peerway.claims() and await peerway.home() is None and not await peerway.linked()
        for ask in (peerway.card, peerway.page, peerway.targets, peerway.lock_all, peerway.bye):
            assert await ask(MERCY) is None
        assert await peerway.tell(MERCY, 1, None) is None and await peerway.question(MERCY, 1, {}) is None
        assert await peerway.state({"state": "ok"}) is None and await peerway.forget("mercy") is None

    asyncio.run(run())


def test_an_older_or_a_slow_agent_counts_as_none(folder, monkeypatch):
    monkeypatch.setattr(peerway, "WAIT", 0.2)

    async def slow(args):
        await asyncio.sleep(1)
        return {"ok": {"rows": []}}

    async def run():
        async with Agent(folder) as agent:
            assert await peerway.card(MERCY) is None and await peerway.home() is None
            agent.answers["peers"] = slow
            started = asyncio.get_running_loop().time()
            assert await peerway.rows() == [] and asyncio.get_running_loop().time() - started < 0.8

    asyncio.run(run())


def test_each_request_goes_to_the_agent_in_its_form(folder, monkeypatch):
    monkeypatch.setattr(PCS, "all", three().all)
    rows = [LINK, {"name": "studio", "online": False}]

    async def peer(args):
        return {"ok": {"card": {"name": args["pc"], "l": 77}, "page": {"host": "h", "up": True}, "targets": [{"key": "in", "label": "L"}],
                       "lock_all": {"locked": [args["pc"]], "missed": []}}.get(args["op"], True)}

    async def run():
        async with Agent(folder, peers={"ok": {"rows": rows, "home": "pc.example.test"}}, peer=peer,
                         bot_state={"ok": True}, forget={"ok": True}) as agent:
            assert await peerway.rows() == rows and await peerway.home() == "pc.example.test" and await peerway.linked()
            assert (await peerway.card(MERCY))["name"] == "mercy" and await peerway.claims() == [77]
            assert await peerway.page(MERCY) == {"host": "h", "up": True} and (await peerway.targets(MERCY))[0]["key"] == "in"
            assert await peerway.lock_all(MERCY) == {"locked": ["mercy"], "missed": []}
            agent.asked.clear()
            assert await peerway.tell(MERCY, 9, 5) and await peerway.question(MERCY, 1, {"id": "q"})
            assert await peerway.bye(MERCY) is None is await peerway.state({"state": "ok"}) and await peerway.forget("mercy")
            assert [ask for ask in agent.asked if ask[0] != "peers"] == [
                ("peer", {"pc": "mercy", "op": "yours", "args": {"update": 9, "panel": 5}}),
                ("peer", {"pc": "mercy", "op": "question", "args": {"chat": 1, "question": {"id": "q"}}}),
                ("peer", {"pc": "mercy", "op": "bye", "args": {}}), ("bot_state", {"state": "ok", "hosts": {e.name: e.host for e in PCS.all}}),
                ("forget", {"name": "mercy"})]

    asyncio.run(run())


def test_only_folders_in_their_form_come_from_another_pc(folder):
    good = [{"key": "in", "label": "From Telegram"}, {"key": "0123456789", "label": "Downloads"}]
    junk = [1, "x", None, [], {}, {"key": "in"}, {"label": "x"}, {"key": "k" * 80, "label": "x"}, {"key": "012345678", "label": "x"},
            {"key": "012345678g", "label": "x"}, {"key": ["in"], "label": "x"}, {"key": "in", "label": 5}, {"key": "in", "label": "x" * 256}]
    many = [{"key": f"{n:010x}", "label": "L"} for n in range(60)]
    answers = [{"ok": [*junk, good[0] | {"path": "/x"}, good[1]]}, {"ok": many}]

    async def run():
        async with Agent(folder, peer=lambda args: asyncio.sleep(0, answers.pop(0))):
            assert await peerway.targets(MERCY) == good
            assert await peerway.targets(MERCY) == many[:40]

    asyncio.run(run())


def test_the_figures_of_a_card_are_checked_and_its_time_is_read_all_the_same(folder):
    card = {"sessions": 0, "free_gb": 1, "total_gb": 2, "busy": 3, "logged_in": True}
    assert peerway.figures(card | {"name": "mercy", "on": True, "l": 5}) == card        # nothing else reaches a page
    assert peerway.figures(card | {"github": ""}) == card | {"github": ""}              # "Not logged in to GitHub", as before
    assert peerway.figures(card | {"sessions": None}) == card | {"sessions": None}      # "Sessions could not be read"
    for bad in ({"free_gb": '<a href="x">y</a>'}, {"total_gb": 10**400}, {"busy": -1}, {"busy": 1.5}, {"sessions": "2"},
                {"sessions": True}, {"logged_in": "yes"}):
        assert peerway.figures(card | bad) is None, bad
    assert peerway.figures(None) is None and peerway.figures({}) is None and peerway.figures({"free_gb": 1}) is None

    async def peer(args):
        return {"ok": {"free_gb": "x", "l": 77}}

    async def run():
        async with Agent(folder, peers={"ok": {"rows": [{"name": "mercy", "online": True}]}}, peer=peer):
            assert await peerway.claims() == [77]

    asyncio.run(run())


def test_a_forget_for_a_pc_that_this_bot_has_not_read_yet_is_not_dropped(monkeypatch):
    asked, rows = [], [None]                        # None: Telegram does not answer

    async def forget(bot, owner, ident):
        asked.append(ident)
        return True

    async def raw(bot, owner):
        return rows[0]

    monkeypatch.setattr(board, "forget", forget)
    monkeypatch.setattr(board, "raw", raw)

    async def run():
        found = pcs(entry("girni", shared=True, since=1_700_000_001))           # no list was read yet
        on = peerway.on_message(SimpleNamespace(bot=None, bot_data={}), found, asyncio.Event())
        message = {"from": "girni", "op": "forget", "args": {"name": "studio"}}
        assert await on(message) is False and asked == []                       # the agent keeps it
        rows[0] = listing(three())
        assert await on(message) is True and asked == [three().named("studio").id]

    asyncio.run(run())


def test_after_a_reload_with_another_owner_the_panel_that_a_peer_names_is_his(folder, monkeypatch):
    app = SimpleNamespace(bot=None, bot_data={}, chat_data={1: {}, 2: {}})

    async def run():
        monkeypatch.setattr(ui, "ALLOWED", {1})
        on = peerway.on_message(app, three(), asyncio.Event())
        monkeypatch.setattr(ui, "ALLOWED", {2})                                 # what SIGHUP does
        async with Agent(folder, peers={"ok": {"rows": [LINK]}}):
            assert await on({"from": "mercy", "op": "yours", "args": {"panel": 42}}) is True
        assert app.chat_data[2]["panel"].message == 42 and app.chat_data[1] == {}

    asyncio.run(run())


def test_what_another_pc_says_is_done_and_forget_is_tried_again_until_telegram_has_it(folder, monkeypatch):
    monkeypatch.setattr(peerway, "WAIT", 0.05)
    monkeypatch.setattr(ui, "ALLOWED", {1})
    monkeypatch.setattr(chatfiles, "QUESTIONS", folder / "files.json")      # never the store of the bot on this PC
    asked = {"id": "0badc0de", "by": "mercy", "state": "new", "files": []}
    said = [{"from": "mercy", "op": "yours", "args": {"update": 1, "panel": 42}}, {"from": "mercy", "op": "bye", "args": {}},
            {"from": "mercy", "op": "question", "args": {"chat": 1, "question": asked}},
            {"from": "girni", "op": "forget", "args": {"name": "studio"}}]
    forgotten, kept = [], []

    async def keep_files(chat, question):
        kept.append((chat, question))

    monkeypatch.setitem(agent.OPS, "keep_files", keep_files)

    async def forget(bot, owner, ident):
        forgotten.append((owner, ident))
        return len(forgotten) > 1               # Telegram has not taken it the first time

    async def raw(bot, owner):
        return []                               # the list, without a mark

    monkeypatch.setattr(board, "forget", forget)
    monkeypatch.setattr(board, "raw", raw)

    async def wait(args):
        return {"ok": said.pop(0) if said else None}

    async def run():
        import panel
        app = SimpleNamespace(bot=None, bot_data={}, chat_data={1: {}})
        wake, found = asyncio.Event(), three()
        async with Agent(folder, peer_wait=wait, peers={"ok": {"rows": [LINK]}}):
            watching = asyncio.create_task(peerway.watch(peerway.on_message(app, found, wake)))
            for _ in range(200):
                if len(forgotten) > 1:
                    break
                await asyncio.sleep(0.01)
            watching.cancel()
        assert forgotten == [(1, found.named("studio").id)] * 2
        assert wake.is_set() and app.bot_data["heard"][:3] == [("mercy", "yours"), ("mercy", "bye"), ("mercy", "question")]
        assert kept == [(1, asked | {"origin": "mercy"})]
        assert app.chat_data[1]["panel"].message == 42 and json.loads(panel.STATE.read_text())["1"]["message"] == 42

    asyncio.run(run())


def test_the_next_message_is_read_while_one_keeps_failing_and_an_agent_that_is_back_is_said(folder, monkeypatch):
    monkeypatch.setattr(peerway, "WAIT", 0.05)
    said, heard, back = [{"op": "forget"}, {"op": "yours"}], [], []

    async def wait(args):
        return {"ok": said.pop(0) if said else None}

    async def on(message):
        heard.append(message["op"])
        return message["op"] != "forget"                    # Telegram never takes this one

    async def run():
        watching = asyncio.create_task(peerway.watch(on, back=lambda: back.append(1)))
        await asyncio.sleep(0.15)                           # no agent yet
        assert back == [] and heard == []
        async with Agent(folder, peer_wait=wait):
            for _ in range(200):
                if "yours" in heard and heard.count("forget") > 1:
                    break
                await asyncio.sleep(0.01)
        watching.cancel()
        assert heard[:2] == ["forget", "yours"] and heard.count("forget") > 1 and back == [1]

    asyncio.run(run())

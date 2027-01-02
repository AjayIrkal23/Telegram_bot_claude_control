"""What one PC may ask another (contracts 27.4), `peer_wait` (26.7), the topic `pcs` and ctl (27.6); all stand-ins."""
import asyncio
import json
import tempfile
from pathlib import Path

import pytest
from test_agent_core_world import ORIGIN, World, eventually
from test_peer_link_lab import A, B, App

from vpc.agent import peerops
from vpc.agent import peers as module
from vpc.agent.areas import pcs as area
from vpc.common.pcs import Peer
from vpc.common.protocol import VpcError

C = "pc-c.example.org"
BOT = {"state": "ok", "id": 7, "username": "helper_bot", "names": ["alfa", "bravo"], "old": [], "listening": True}


@pytest.fixture(autouse=True)
def nothing_of_this_pc(monkeypatch):
    async def sessions(ctx):
        return 2
    monkeypatch.setattr(peerops.slow, "_claude", sessions)
    monkeypatch.setattr(peerops.account, "current", lambda: "somebody@example.org")
    monkeypatch.setattr(peerops.chatfiles, "targets", lambda: [
        {"key": "in", "label": "From Telegram", "path": "/x"}, {"key": "a1", "label": "work", "path": "/y"}])


def ask(body, shared: bool = False, page: str = "mine"):
    """body(links, app) on a PC with two peers: bravo (the one that asks) and charlie."""
    folder = tempfile.mkdtemp(prefix="vpcq")
    listed = [Peer(B, "bravo", "linux", shared, page, "R", 7), Peer(C, "charlie", "linux", False, "mine", "R")]

    async def run():
        app = App(folder, "alfa", A)
        app.peers = module.PeerLinks(app, listed=lambda: listed, others=lambda: ())
        app.peers.bot_state(dict(BOT))
        await body(app.peers, app)
    asyncio.run(asyncio.wait_for(run(), 30))


async def refused(work, code: str):
    with pytest.raises(VpcError) as error:
        await work
    assert error.value.code == code, error.value.msg


def test_the_card_and_the_page():
    async def body(links, app):
        card = await links.ops.answer(B, "card", {})
        assert set(card) == {"name", "host", "shared", "system", "letter", "shape", "bot", "others", "sessions",
                             "free_gb", "total_gb", "busy", "build", "logged_in", "chat"}
        assert (card["name"], card["letter"], card["shape"], card["sessions"]) == ("alfa", "A", "circle", 2)
        assert card["bot"] == {"id": 7, "username": "helper_bot", "state": "ok"} and card["chat"] is True
        assert card["others"] == [{"name": "charlie", "host": C, "system": "linux", "shared": False}]
        assert card["logged_in"] is True and "somebody" not in json.dumps(card)
        app.config["wake_mac"] = "aa:bb:cc:dd:ee:ff"
        links.bot_state({**BOT, "l": 1798000000})
        card = await links.ops.answer(B, "card", {})
        assert card["wake"] == "aa:bb:cc:dd:ee:ff" and card["l"] == 1798000000
        assert await links.ops.answer(B, "page", {}) == {"host": A, "up": True}
        app.off = True
        assert (await links.ops.answer(B, "page", {}))["up"] is False
        await refused(links.ops.answer(B, "shell", {}), "unknown")
    ask(body)


def test_a_shared_pc_learns_no_folder_of_his():
    async def shared(links, app):
        assert await links.ops.answer(B, "targets", {}) == [{"key": "in", "label": "From Telegram"}]
        assert await links.ops.answer("pc-unknown.example.org", "targets", {}) == [
            {"key": "in", "label": "From Telegram"}]

    async def alone(links, app):
        assert [row["key"] for row in await links.ops.answer(B, "targets", {})] == ["in", "a1"]
    ask(shared, shared=True)
    ask(alone)


def test_a_shared_pc_locks_three_times_an_hour_and_the_phones_hear_each():
    async def body(links, app):
        app.relock.open["desktop"] = True               # even while something is unlocked
        for _ in range(3):
            assert await links.ops.answer(B, "lock_all", {"relayed": True}) == {"locked": ["alfa"], "missed": []}
        await refused(links.ops.answer(B, "lock_all", {}), "busy")
        assert len(app.root.of("admin")) == 3 and app.root.of("admin")[0] == {"cmd": "lock_all"}
        assert [n["text"] for n in app.root.of("notice")] == ["bravo locked your PCs."] * 3
        app.later(3601)
        assert await links.ops.answer(B, "lock_all", {"relayed": True})
    ask(body, shared=True)


def test_a_pc_of_his_alone_is_never_refused_while_something_is_unlocked():
    async def body(links, app):
        for _ in range(6):
            await links.ops.answer(B, "lock_all", {"relayed": True})
        await refused(links.ops.answer(B, "lock_all", {}), "busy")
        app.relock.open["desktop"] = True
        assert await links.ops.answer(B, "lock_all", {"relayed": True})
        assert not app.root.of("notice")
    ask(body)


def test_the_listing_pc_passes_a_lock_on_once(monkeypatch):
    passed = []

    async def other(self, host, op, args, timeout=5):
        passed.append((host, op, args))
        return {"locked": ["charlie"], "missed": []}
    monkeypatch.setattr(module.PeerLinks, "ask", other)

    async def listing(links, app):
        assert await links.ops.answer(B, "lock_all", {}) == {"locked": ["alfa", "charlie"], "missed": []}
        assert passed == [(C, "lock_all", {"relayed": True})]
        await links.ops.answer(B, "lock_all", {"relayed": True})
        assert len(passed) == 1

    async def not_listing(links, app):
        app.root.answers["admin"] = VpcError("failed", "x")
        assert await links.ops.answer(B, "lock_all", {}) == {"locked": [], "missed": ["alfa"]}
        assert len(passed) == 1
    ask(listing)
    ask(not_listing, page="theirs")


def test_gone_only_takes_away():
    async def body(links, app):
        assert await links.ops.answer(B, "gone", {"keep": True}) is True
        assert await links.ops.answer(B, "gone", {}) is True
        assert app.root.of("peer_gone") == [{"host": B, "keep": True}, {"host": B, "keep": False}]
    ask(body)


def test_yours_and_bye_wait_for_the_bot(monkeypatch):
    monkeypatch.setattr("vpc.agent.peerbox.TAKEN_WITHIN", 0.2)

    async def body(links, app):
        await refused(links.ops.answer(B, "bye", {}), "busy")          # no bot listens
        assert await links.wait(0) is None                             # and it is not handed out late
        waiting = asyncio.ensure_future(links.wait(5))
        await asyncio.sleep(0.01)
        assert await links.ops.answer(B, "yours", {"update": 3, "panel": 9}) is True
        assert await waiting == {"from": "bravo", "op": "yours", "args": {"update": 3, "panel": 9}}
        assert await links.ops.answer(B, "yours", {"update": 3, "panel": 9}) is True       # the same again
        assert await links.wait(0) is None
        await refused(links.ops.answer(B, "yours", {"update": "3"}), "bad_args")
    ask(body)


def test_only_the_newest_wait_gets_what_comes():
    async def body(links, app):
        gone = asyncio.ensure_future(links.wait(5))             # the bot that asked has been started anew
        await asyncio.sleep(0.01)
        new = asyncio.ensure_future(links.wait(5))
        assert await gone is None
        links.forgot("old-laptop")
        assert await new == {"from": "alfa", "op": "forget", "args": {"name": "old-laptop", "at": links.box.forgotten["old-laptop"][0]}}
    ask(body)


def test_a_forgotten_name_is_handed_out_until_the_list_of_the_bot_lacks_it():
    async def body(links, app):
        links.forgot("old-laptop")
        first = await links.wait(0)
        assert first["args"] == {"name": "old-laptop", "at": links.box.forgotten["old-laptop"][0]}
        assert await links.wait(0) is None
        app.later(61)
        assert await links.wait(0) == first                     # the bot has not done it yet, and it is the same ask
        again = module.PeerLinks(app, listed=links.listed, others=links.others)
        assert list(again.box.forgotten) == ["old-laptop"]      # it is on the disk
        again.bot_state({**BOT, "names": ["alfa", "old-laptop"]})
        assert list(again.box.forgotten) == ["old-laptop"]
        again.bot_state(dict(BOT))
        assert not again.box.forgotten
        again.forgot("bravo")                                   # it has joined again meanwhile
        again.bot_state(dict(BOT))
        assert not again.box.forgotten
    ask(body)


def test_a_question_only_from_the_same_bot_and_twenty_at_most():
    async def body(links, app):
        q = [{"chat": 4711, "question": {"id": f"{n:08x}", "files": []}} for n in range(21)]
        await refused(links.ops.answer(B, "question", q[0]), "refused")     # nothing is known of it yet
        links.cards[B] = {"bot": {"id": 8}}
        await refused(links.ops.answer(B, "question", q[0]), "refused")
        links.cards[B] = {"bot": {"id": 7}}
        for number in range(20):        # the bot takes each at once; the last one is left lying
            assert await links.ops.answer(B, "question", q[number]) is True
            assert number == 19 or await links.wait(0) == {"from": "bravo", "op": "question", "args": q[number]}
        await refused(links.ops.answer(B, "question", q[20]), "busy")
        app.later(86401)
        assert await links.wait(0) is None                                  # a day is enough
    ask(body)


def test_the_topic_and_what_the_bot_asks_over_ctl(tmp_path):
    lists = tmp_path / "pcs.json"
    peer = {"host": "pc-box.example.org", "name": "box", "system": "linux", "shared": True, "page": "mine",
            "root_pub": "BPUB", "bot_id": 7}
    lists.write_text(json.dumps({"origins": [ORIGIN], "peers": [peer], "others": []}))

    async def ctl(w, cmd: str, args: dict | None = None):
        reader, writer = await asyncio.open_unix_connection(f"{w.dir}/ctl.sock")
        writer.write(json.dumps({"cmd": cmd, "args": args or {}}).encode() + b"\n")
        answer = json.loads(await reader.readline())
        writer.close()
        return answer

    async def run():
        async with World(areas={"pcs": area}, pcs=str(lists), release_dir=str(tmp_path)) as w:
            w.root.answers["peer_state"] = {"invite": {"until": 5}, "joining": None, "peers": {
                peer["host"]: {"since": 1.5, "heard": 100, "claims_alone": "asked", "build": "2026-12-24.1",
                               "others": [{"name": "lab", "host": "h", "system": "linux", "shared": True}]}}}
            data = await w.app.topics.read_once("pcs")
            assert data["me"] == {"name": "mercy", "host": "pc.docketrun.in", "shared": False, "system": "linux",
                                  "build": "test.1"}
            assert data["listing"] == "pc.docketrun.in" and data["invite"] == {"until": 5}
            assert data["peers"] == [{
                "name": "box", "host": peer["host"], "root_pub": "BPUB", "shared": True, "system": "linux",
                "since": 1.5, "online": False, "away": False, "heard": 100, "page": "mine", "claims_alone": True,
                "outdated": None, "build": "2026-12-24.1", "bot": None, "old_token": False, "others": ["lab"]}]
            assert data["bot"] == {"id": None, "username": None, "state": "none", "names": [], "old": []}
            assert data["installer"] is None
            (tmp_path / "docketrun-assist_1.deb").write_bytes(b"abc")
            found = (await w.app.topics.read_once("pcs"))["installer"]
            assert found["size"] == 3 and found["sha256"].startswith("ba7816bf")

            told = {**BOT, "state": "token", "old": ["box"], "extra": 1}
            assert await ctl(w, "bot_state", told) == {"ok": True}
            assert await ctl(w, "bot_state", told) == {"ok": True}
            await eventually(lambda: w.root.of("notice"))
            assert len(w.root.of("notice")) == 1 and w.root.of("notice")[0]["kind"] == "bot"
            data = await w.app.topics.read_once("pcs")
            assert data["bot"]["state"] == "token" and data["peers"][0]["old_token"] is True
            assert await ctl(w, "peers") == {"ok": {"rows": [{
                "name": "box", "host": peer["host"], "online": False, "shared": True, "page": "mine", "bot_id": 7}],
                "home": None}}
            assert "error" in await ctl(w, "peer", {"pc": "nobody", "op": "card"})
            assert "error" in await ctl(w, "peer", {"pc": "box", "op": "gone"})
            assert "does not answer" in (await ctl(w, "peer", {"pc": "box", "op": "page"}))["error"]
            assert "error" in await ctl(w, "bot_state", {"state": "fine"})
            w.app.peers.forgot("old-laptop")
            assert (await ctl(w, "peer_wait"))["ok"]["args"] == {"name": "old-laptop", "at": w.app.peers.box.forgotten["old-laptop"][0]}
            assert not w.app.peers.dialers               # box's host sorts before this one: it calls, we wait
        assert w.app.peers.session.closed
    asyncio.run(asyncio.wait_for(run(), 60))
    assert Path(lists).exists()

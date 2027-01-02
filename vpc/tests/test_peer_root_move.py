"""A PC that has another address now (contracts 27.5): it calls its other PCs with a card that carries `old`, both root
keys prove the move, and only the host of the entry changes."""
import json

from vpc.common.protocol import b64u
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.test_peer_root_lab import files, invite, join, peered

NEW = "pc-new.docketrun.in"


async def move(it, host: str = NEW) -> None:
    it.settings["host"] = host
    (it.folder / "root.json").write_text(json.dumps(it.settings))
    await it.admin("reload")


@scenario
async def test_the_other_pc_hears_of_the_new_address(lab):
    async with lab() as one, lab(shared=True) as two_:
        home, new = peered(one), peered(two_)
        join(home, new)
        old, before = new.host, home.core.peers.all[new.host]
        new.events.clear()
        await move(new)
        assert {"event": "join", "host": home.host} in new.events
        message = (await new.op("peer_join_begin", host=home.host))["message"]
        said = (await home.op("peer_join", message=message, addr=""))["message"]
        assert said["t"] == "moved_ok"
        assert list(home.core.peers.all) == [NEW] and old != NEW
        moved = home.core.peers.all[NEW]
        for key in ("name", "root_pub", "shared", "page", "since"):
            assert moved[key] == before[key], key
        assert [row["host"] for row in files(home, "pcs.json")["peers"]] == [NEW]
        assert home.audit("pc_join")[-1]["detail"] == {"name": before["name"], "host": NEW}

        assert (await home.op("peer_join", message=message, addr=""))["message"] == said    # the answer was lost
        assert new.core.invites.to_call() == [home.host]
        assert await new.op("peer_join_end", message=said, host=home.host) == \
               {"peer": {"name": "mercy", "host": home.host}}
        assert new.core.invites.to_call() == []
        await refused(new.op("peer_join_begin", host=home.host), "not_found")


@scenario
async def test_a_refused_move_says_nothing_about_a_joining(lab):
    """A new address comes with a new line or invitation: both can be under way, and a PC that does not know the move
    must not leave its words on the joining of another."""
    async with lab() as one, lab(shared=True) as two_, lab(shared=True) as three:
        home, new, other = peered(one), peered(two_), peered(three)
        other.core.config.pc, other.core.config.host = "lab", "pc-lab.docketrun.in"
        join(other, new)
        await move(new)
        new.core.invites.start(invite(home), False)
        answer = {"t": "join_no", "code": "not_found", "msg": "This PC does not know that move."}
        assert await new.op("peer_join_end", message=answer, host=other.core.config.host) == {"peer": None}
        assert "error" not in new.core.invites.pending()["joining"]
        assert other.core.config.host in new.core.invites.to_call()


@scenario
async def test_it_is_told_after_a_restart_until_the_other_pc_has_heard(lab):
    async with lab() as one, lab(shared=True) as two_:
        home, new = peered(one), peered(two_)
        join(home, new)
        await move(new)
        await new.again()
        peered(new)
        assert new.core.invites.to_call() == [home.host]


@scenario
async def test_a_move_that_is_not_proven_changes_nothing(lab):
    async with lab() as one, lab(shared=True) as two_:
        home, new = peered(one), peered(two_)
        join(home, new)
        await move(new)
        message = (await new.op("peer_join_begin", host=home.host))["message"]
        card = json.loads(message["card"])
        before = dict(home.core.peers.all)
        for changed in (
                {**message, "mac": b64u(bytes(32))},
                {**message, "card": json.dumps({**card, "host": "pc-evil.docketrun.in"})},
                {**message, "card": json.dumps({**card, "old": {**card["old"], "mac": b64u(bytes(32))}})},
                {**message, "card": json.dumps({**card, "root_pub": b64u(home.core.key.public)})},
                {**message, "card": "[]"}):
            said = (await home.op("peer_join", message=changed, addr=""))["message"]
            assert said["t"] == "join_no" and said["code"] == "not_found", changed
            assert home.core.peers.all == before
        forged = {"t": "moved_ok", "mac": b64u(bytes(32))}
        await refused(new.op("peer_join_end", message=forged, host=home.host), "bad_args")
        assert new.core.invites.to_call() == [home.host]


async def heard(home, message: dict) -> str:
    return (await home.op("peer_join", message=message, addr=""))["message"]["t"]


async def told(home, new, message: dict) -> None:
    """The move reaches the other PC and its answer comes back."""
    said = (await home.op("peer_join", message=message, addr=""))["message"]
    await new.op("peer_join_end", message=said, host=home.host)


@scenario
async def test_an_old_move_said_again_after_the_pc_came_back_changes_nothing(lab):
    async with lab() as one, lab(shared=True) as two_:
        home, new = peered(one), peered(two_)
        join(home, new)
        old = new.host
        await move(new)
        first = (await new.op("peer_join_begin", host=home.host))["message"]
        await told(home, new, first)
        assert list(home.core.peers.all) == [NEW]
        for it in (home, new):
            it.pass_time(5)
        await move(new, old)                                    # it is back where it was
        await told(home, new, (await new.op("peer_join_begin", host=home.host))["message"])
        assert list(home.core.peers.all) == [old]
        assert await heard(home, first) == "join_no" and list(home.core.peers.all) == [old]


@scenario
async def test_a_move_that_was_said_long_ago_is_not_taken(lab):
    async with lab() as one, lab(shared=True) as two_:
        home, new = peered(one), peered(two_)
        join(home, new)
        old = new.host
        await move(new)
        kept = (await new.op("peer_join_begin", host=home.host))["message"]      # never arrived
        home.pass_time(700)
        assert await heard(home, kept) == "join_no" and list(home.core.peers.all) == [old]
        new.pass_time(700)
        fresh = (await new.op("peer_join_begin", host=home.host))["message"]
        assert await heard(home, fresh) == "moved_ok" and list(home.core.peers.all) == [NEW]

"""The name of another PC in the agent (contracts 27.4): a card that takes the name of a PC of the bot's list goes to vpc-root
under the name of before, and of Lock everything each PC speaks for itself alone."""
import asyncio
import tempfile
from types import SimpleNamespace

import pytest
from test_peer_link_lab import A, B, App, eventually, nothing_of_this_pc, run  # noqa: F401

from vpc.agent import peers as module
from vpc.agent.areas import pcs as area
from vpc.common.pcs import Peer
from vpc.common.protocol import VpcError

C, STUDIO = "pc-c.example.org", "pc-studio.example.org"
SAYS = {"state": "ok", "id": 7, "names": ["alfa", "bravo", "studio", "attic"],
        "hosts": {"alfa": A, "bravo": B, "studio": STUDIO, "attic": ""}}        # attic has the bot alone


def at_alfa(body, bot: bool = True) -> None:
    """body(links, app, card) on alfa, joined with bravo and charlie. card(name): bravo calls itself so; the name that
    vpc-root is told."""
    async def run():
        app = App(tempfile.mkdtemp(prefix="vpcn"), "alfa", A)
        app.config |= {"bot": {"env": "x"}} if bot else {}
        listed = [Peer(B, "bravo", "linux", True, "mine", "R", 7), Peer(C, "charlie", "linux", True, "mine", "R", 7)]
        links = app.peers = module.PeerLinks(app, listed=lambda: listed, others=lambda: ())

        async def card(name: str) -> str:
            async def says(op, args, timeout=5):
                return {"name": name, "host": B, "shared": True, "wake": "aa:bb:cc:dd:ee:ff"}
            links.links[B] = SimpleNamespace(request=says, closed=False)
            assert (await links.card(B))["name"] == name                # what the bot and the page read is what it said
            given = app.root.of("peer_card")[-1]
            assert (given["host"], given["card"]["wake"]) == (B, "aa:bb:cc:dd:ee:ff")
            return given["card"]["name"]
        await body(links, app, card)
    asyncio.run(asyncio.wait_for(run(), 30))


@pytest.mark.parametrize("name", ["studio", "attic"], ids=["of a PC that is not joined here", "of a PC without the app"])
def test_a_name_that_the_bots_list_gives_to_another_address_does_not_reach_vpc_root(name):
    async def body(links, app, card):
        assert await area.bot_state(SimpleNamespace(app=app), SAYS) is True
        assert await card(name) == "bravo"
    at_alfa(body)


def test_a_new_name_is_handed_on_when_it_is_free_or_its_own_on_that_list():
    async def body(links, app, card):
        await area.bot_state(SimpleNamespace(app=app), SAYS)
        assert await card("bravo") == "bravo" and await card("workbench") == "workbench"
        await area.bot_state(SimpleNamespace(app=app), SAYS | {"hosts": SAYS["hosts"] | {"shed": B}})    # its bot was faster
        assert await card("shed") == "shed"
        assert await card("x" * 500) == "x" * 500                       # vpc-root judges the form
    at_alfa(body)


def test_after_a_start_of_the_agent_a_new_name_waits_for_the_list_and_an_old_one_does_not():
    async def body(links, app, card):
        assert await card("bravo") == "bravo"
        assert await card("workbench") == "bravo" == await card("studio")
        await area.bot_state(SimpleNamespace(app=app), SAYS)            # both started together: now its bot is there too
        assert await card("workbench") == "workbench" and await card("studio") == "bravo"
    at_alfa(body)


def test_without_a_bot_there_is_no_list_to_wait_for():
    async def body(links, app, card):
        assert await card("workbench") == "workbench"
    at_alfa(body, bot=False)


def test_a_name_writes_no_line_of_its_own_into_the_journal(caplog):
    """vpc-root has not judged its form yet, so it can hold anything."""
    async def body(links, app, card):
        assert await card("x\nsshd[1]: Accepted password") == "bravo"   # the bot has not told its list
        await area.bot_state(SimpleNamespace(app=app), SAYS | {"hosts": {"y\nz": STUDIO}})
        assert await card("y\nz") == "bravo"
    at_alfa(body)
    said = [record.getMessage() for record in caplog.records if "calls itself" in record.getMessage()]
    assert len(said) == 2 and not any("\n" in line for line in said)


@run
async def test_a_pc_that_refuses_a_lock_has_answered_and_one_that_is_away_has_not(pair, _):
    """The chat names the two apart (26.6): not confirmed, not reached from here."""
    await pair.linked()

    async def ask(op, args=None):
        return await area.peer(SimpleNamespace(app=pair.a), {"pc": "bravo", "op": op, "args": args})
    for _ in range(6):
        assert await ask("lock_all") == {"locked": ["bravo"], "missed": []}
    assert await ask("lock_all") == {"locked": [], "missed": ["bravo"]}         # often enough for one hour
    with pytest.raises(VpcError, match="said no"):
        await ask("question", {"chat": "x"})
    await pair.b.peers.stop()
    await eventually(lambda: B not in pair.a.peers.links)
    with pytest.raises(VpcError, match="does not answer"):
        await ask("lock_all")


@pytest.mark.parametrize("hosts", [None, [["studio", STUDIO]], {"studio": 5, 6: STUDIO}, {"studio": "x" * 300}])
def test_a_list_that_is_none_breaks_nothing(hosts):
    async def body(links, app, card):
        assert await area.bot_state(SimpleNamespace(app=app), SAYS | {"hosts": hosts}) is True
        assert await card("workbench") in ("workbench", "bravo")
    at_alfa(body)


@pytest.mark.parametrize("answer, locked, missed", [
    ({"locked": ["bravo"], "missed": []}, ["alfa", "bravo"], ["charlie"]),
    ({"locked": ["charlie", "studio", "alfa"], "missed": ["bravo"]}, ["alfa"], ["bravo", "charlie"]),
    ({"locked": ["charlie"], "missed": []}, ["alfa", "bravo"], ["charlie"]),        # a name that is not its own: it means itself
    ({"locked": [], "missed": ["bravo"]}, ["alfa"], ["bravo", "charlie"]), ({}, ["alfa"], ["bravo", "charlie"]),
    ({"locked": 5, "missed": None}, ["alfa"], ["bravo", "charlie"]), ("yes", ["alfa"], ["bravo", "charlie"]),
], ids=["honest", "says more", "another name", "could not", "empty", "a number", "no answer"])
def test_a_pc_that_is_passed_a_lock_speaks_for_itself_alone(monkeypatch, answer, locked, missed):
    asker = "pc-d.example.org"

    async def body(links, app, card):
        async def ask(host, op, args, timeout=5):
            if host == C:
                raise VpcError("timeout", "no answer")
            return answer
        monkeypatch.setattr(links, "ask", ask)
        said = await links.ops.answer(asker, "lock_all", {})
        assert (sorted(said["locked"]), sorted(said["missed"])) == (locked, missed)
    at_alfa(body)

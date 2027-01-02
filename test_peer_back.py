"""The other PC, or the agent of this one, was away and is there again: "Refresh" under his files then offers the other PC, and the agent hears
at once which bot runs here."""
import asyncio

import peerway
from fakefiles import pcs  # noqa: F401
from test_peer_day import day  # noqa: F401
from test_peerway import Agent, folder  # noqa: F401


def test_refresh_offers_the_other_pc_as_soon_as_the_link_stands(day):  # noqa: F811
    async def steps(day, chat):
        day.power("girni", False)
        await day.send("a.txt")
        await day.tap("Refresh")
        assert "go to girni and send" in chat.text() and "Save on girni" not in chat.labels()
        day.power("girni", True)
        day.cards["mercy"] = {"name": "mercy", "bot": None}     # mercy's agent has just started: it did not know its bot yet when it said this
        await day.tap("Refresh")
        assert "Save on girni" in chat.labels() and "go to girni" not in chat.text()
        await day.save("girni")
        await day.settled()

    day(steps)


def test_an_agent_that_is_back_is_said_before_the_long_wait_for_a_message_ends(folder, monkeypatch):  # noqa: F811
    """`peer_wait` answers after 50 s when nothing has come, and an agent that does not know its bot refuses the files of the other PCs."""
    monkeypatch.setattr(peerway, "WAIT", 0.05)
    back = []

    async def wait(args):
        await asyncio.sleep(30)

    async def run():
        watching = asyncio.create_task(peerway.watch(None, back=lambda: back.append(1)))
        await asyncio.sleep(0.15)                               # no agent yet
        assert back == []
        async with Agent(folder, peers={"ok": {"rows": [], "home": None}}, peer_wait=wait):
            await asyncio.sleep(0.3)
            watching.cancel()
        assert back == [1]

    asyncio.run(run())

"""What goes with listening (the menu button), and how a PC says that it has Docketrun Assist: the listener, agent.app_page, the card."""
import asyncio
import json
from types import SimpleNamespace

import agent
import assist
import listener
from fakeassist import GIRNI, MERCY, assist_on
from fakepcs import entry, pcs
from marks import boottime
from pcs import PCS


def installed():
    agent.AGENT_JSON.write_text(json.dumps({"host": MERCY}))


def listening(on_listen):
    """A listener that has the chat, without Telegram: only what runs beside the listening is used."""
    found = listener.Listener(SimpleNamespace(bot_data={}), pcs(entry("mercy")), book=None, wake=asyncio.Event(), on_listen=on_listen,
                              left=lambda app: None, absent=None)
    found.initialised = found.listening = True
    found.dated_at = boottime()
    return found


def test_the_listener_tells_again_while_it_listens(monkeypatch):
    """The other PC of the list can be away for days: the "/" menu and the menu button are kept right, not only at the start."""
    async def run():
        told = []

        async def on_listen(app, started):
            told.append(started)

        monkeypatch.setattr(listener, "TICK", 0.01)
        found = listening(on_listen)
        found.run_on_listen(True)
        await found.telling
        beside = asyncio.create_task(found.chores())
        await asyncio.sleep(0.05)
        assert told == [True]                       # not at every tick
        found.told_at -= 10
        await asyncio.sleep(0.05)
        assert told == [True, False]
        found.listening = False                     # a PC that stands by leaves the menu alone
        found.told_at -= 10
        await asyncio.sleep(0.05)
        beside.cancel()
        assert told == [True, False]

    asyncio.run(run())


def test_a_start_that_comes_while_the_hook_still_runs_is_told_at_once():
    """It is what makes the "/" menu and the menu button be set again: lost, both stay as the other PC has set them."""
    async def run():
        told, gate, running, most = [], asyncio.Event(), [0], [0]

        async def on_listen(app, started):
            told.append(started)
            running[0] += 1
            most[0] = max(most[0], running[0])
            try:
                await gate.wait()
            finally:
                running[0] -= 1

        found = listening(on_listen)
        found.run_on_listen(True)
        await asyncio.sleep(0)
        for _ in range(3):                          # a beat while Telegram is slow: not twice at once
            found.run_on_listen(False)
            await asyncio.sleep(0)
        assert told == [True]
        found.run_on_listen(True)                   # it has the chat anew
        await asyncio.sleep(0.01)
        gate.set()
        await found.telling
        assert told == [True, True] and most == [1]

    asyncio.run(run())


def test_the_agent_says_whether_assist_is_here(tmp_path, monkeypatch):
    async def run():
        monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
        assert await agent.app_page() is None and (await agent.OPS["app_page"]()) is None
        installed()
        assert await agent.app_page() == {"host": MERCY, "up": False}          # installed, the agent does not answer
        (tmp_path / "vpc").mkdir()
        answers = [{"ok": {"host": MERCY, "up": True}}, [1], {"ok": "no"}]

        async def serve(reader, writer):
            await reader.readline()
            writer.write(json.dumps(answers.pop(0)).encode() + b"\n")
            writer.close()

        server = await asyncio.start_unix_server(serve, str(tmp_path / "vpc/ctl.sock"))
        assert await agent.app_page() == {"host": MERCY, "up": True}
        assert await agent.app_page() == {"host": MERCY, "up": False}          # an answer that is none
        assert await agent.app_page() == {"host": MERCY, "up": False}
        server.close()
        agent.AGENT_JSON.write_text("{")                                       # a damaged file is still an installed Assist
        assert await agent.app_page() == {"host": "", "up": False}

    asyncio.run(run())


def test_the_card_of_a_pc_says_whether_it_has_assist(monkeypatch):
    async def octo(timeout=5.0):
        return "octo"

    monkeypatch.setattr(agent.gh, "user", octo)
    assert asyncio.run(agent.info())["vpc"] is None
    installed()
    assert asyncio.run(agent.info())["vpc"]["host"] == MERCY


def test_the_app_page_of_another_pc_comes_over_the_peer_link(two):
    mercy, girni = two
    assist_on(girni, GIRNI)
    other = PCS.named("girni")
    assert asyncio.run(assist.page_of(other)) == {"host": GIRNI, "up": True}
    girni.answers = {}                              # off: nothing is heard of it, and nothing is made up
    assert asyncio.run(assist.page_of(other)) is None and not mercy.calls

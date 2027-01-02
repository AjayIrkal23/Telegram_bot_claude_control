"""A pairing question and the connection of the phone that has to answer it: he goes to the Bluetooth settings of the
phone, Telegram loses its connection there, and he comes back. The real agent, with the stand-in of BlueZ."""
import asyncio

import pytest
from test_agent_core_world import World, eventually
from vpc.agent.areas import devices
from vpc.agent.devices import bluetooth, bus, camera, pairing, sound
from vpc.tests.data.net_dev.dbusfake import BlueZ, private_bus

HEADSET = "BB:00:00:00:00:02"


@pytest.fixture
def adapter(tmp_path, monkeypatch):
    async def silent():
        return False
    (tmp_path / "hci0").mkdir()
    monkeypatch.setattr(bluetooth, "SYS", str(tmp_path))
    monkeypatch.setattr(bluetooth, "AGENT", pairing.Agent(bluetooth._who))
    monkeypatch.setattr(bluetooth, "WINDOW", bluetooth.Window())
    monkeypatch.setattr(sound, "has_output", silent)
    monkeypatch.setattr(camera, "devices", lambda: [])


def run(work):
    """work(world, bluez) with the devices area in the real agent."""
    with private_bus() as address:
        async def go():
            bus.SYSTEM = address
            async with BlueZ(address) as bluez, World(areas={"devices": devices}) as world:
                await asyncio.wait_for(work(world, bluez), 20)
        try:
            asyncio.run(go())
        finally:
            bus.SYSTEM = None


def is_question(message) -> bool:
    return message["t"] == "ask" and message["ask"]["kind"] != "done"


async def begin(browser) -> dict:
    """Pair is pressed -> the question that comes."""
    await browser.send(t="req", id=900, act="bt.pair", args={"address": HEADSET})
    return (await browser.until(is_question))["ask"]


def test_the_question_comes_again_on_the_new_connection_of_the_same_phone(adapter):
    async def work(world, bluez):
        phone, laptop = await world.browser(unlocked=True), await world.browser("laptop", unlocked=True)
        question = await begin(phone)
        await phone.close()
        back = await world.browser(unlocked=True)
        assert (await back.until(is_question))["ask"] == question
        assert (await back.req("bt.answer", ask=question["id"], ok=True))["ok"]
        await eventually(lambda: bluez.objects[bluez.headset]["org.bluez.Device1"]["Trusted"].value)      # it is paired
        await laptop.nothing(lambda m: m["t"] == "ask")             # who did not begin it is not asked
    run(work)


def test_a_question_waits_until_a_browser_that_shows_nothing_while_locked_is_unlocked(adapter):
    async def work(world, bluez):
        laptop = await world.browser("laptop", unlocked=True)
        question = await begin(laptop)
        await laptop.close()
        del world.root.unlocked["laptop"]
        back = await world.browser("laptop")
        await back.nothing(is_question, 1.5)                        # a name and a number, on a locked page
        assert (await back.ask("unlock", seal="s"))["ok"]
        await back.send(t="sub", id=901, topic="terms", args={})    # any question that needs the unlock tells the agent
        assert (await back.until(is_question))["ask"] == question
    run(work)


def test_a_lock_in_the_middle_closes_the_sheet_so_it_comes_again_after_the_unlock(adapter):
    async def work(world, bluez):
        laptop = await world.browser("laptop", unlocked=True)
        question = await begin(laptop)
        await laptop.session.lock("idle")
        await laptop.kind("locked")                                 # the page puts every sheet away
        await asyncio.sleep(1.2)
        laptop.session.set_unlocked(world.app.clock.now() + 900)
        assert (await laptop.until(is_question))["ask"] == question
    run(work)

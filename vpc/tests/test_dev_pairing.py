"""Bluetooth when things go wrong: two at once, a BlueZ that restarted, a window that ends in the middle of a pairing,
a pairing that never ends. Against the stand-in of BlueZ on a bus of the test's own."""
import asyncio

import pytest
from dbus_fast import Message
from vpc.agent.context import VpcError
from vpc.agent.devices import bluetooth, bus, pairing
from vpc.tests.data.net_dev.dbusfake import BlueZ, private_bus
from vpc.tests.data.net_dev.fakes import FakeCtx

HEADSET = "BB:00:00:00:00:02"
AGENT_PATH = "/org/docketrun/assist/agent"


class Showing(BlueZ):
    """A pairing that only shows a number and then goes on for ever, until it is cancelled."""

    def __init__(self, address: str, mouse_connected: bool = True):
        super().__init__(address, mouse_connected)
        self.waiting: list = []

    def call(self, message: Message):
        if message.member == "Pair":
            self.waiting.append(message)
            asyncio.ensure_future(self.bus.call(Message(
                destination=message.sender, path=AGENT_PATH, interface="org.bluez.Agent1", member="DisplayPasskey",
                signature="ouq", body=[message.path, 42, 0])))
            return True
        if message.member == "CancelPairing":
            for one in self.waiting:
                asyncio.ensure_future(self.bus.send(
                    Message.new_error(one, "org.bluez.Error.AuthenticationCanceled", "no")))
            self.waiting.clear()
        return super().call(message)


@pytest.fixture
def adapter(tmp_path, monkeypatch):
    (tmp_path / "hci0").mkdir()
    monkeypatch.setattr(bluetooth, "SYS", str(tmp_path))
    monkeypatch.setattr(bluetooth, "AGENT", pairing.Agent(bluetooth._who))
    monkeypatch.setattr(bluetooth, "WINDOW", bluetooth.Window())


def run(work, fake=BlueZ, mouse=True):
    with private_bus() as address:
        async def go():
            bus.SYSTEM = address
            async with fake(address, mouse) as bluez:
                try:
                    ctx = FakeCtx(runs=[(["rfkill", "unblock", "bluetooth"], "")])
                    ctx.session = None
                    return await asyncio.wait_for(work(bluez, ctx), 8)
                finally:
                    await bluetooth.close()
                    bus.close()
        try:
            return asyncio.run(go())
        finally:
            bus.SYSTEM = None


async def until(fits, seconds=3):
    for _ in range(int(seconds / 0.02)):
        if fits():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("it did not come")


def members(bluez) -> list[str]:
    return [c[1] for c in bluez.calls]


def test_a_second_pairing_is_refused_and_leaves_the_first_alone(adapter):
    async def work(bluez, ctx):
        first = asyncio.ensure_future(bluetooth.pair(ctx, {"address": HEADSET}))
        await until(lambda: ctx.sent)
        with pytest.raises(VpcError) as second:
            await asyncio.wait_for(bluetooth.pair(FakeCtx(), {"address": HEADSET}), 2)
        assert second.value.code == "busy"
        assert [m["ask"]["kind"] for m in ctx.sent] == ["confirm"]          # the first sheet still stands
        await bluetooth.answer(ctx, {"ask": ctx.sent[0]["ask"]["id"], "ok": True})
        await first
        assert members(bluez).count("Pair") == 1
    run(work)


def test_cancel_on_a_shown_number_stops_the_pairing(adapter):
    async def work(bluez, ctx):
        pairing_ = asyncio.ensure_future(bluetooth.pair(ctx, {"address": HEADSET}))
        await until(lambda: ctx.sent)
        assert ctx.sent[0]["ask"]["kind"] == "show"
        await bluetooth.answer(ctx, {"ask": ctx.sent[0]["ask"]["id"], "ok": False})
        with pytest.raises(VpcError, match="cancelled"):
            await pairing_
        assert "CancelPairing" in members(bluez)
        assert [m["ask"]["kind"] for m in ctx.sent] == ["show", "done"] and not bluetooth.AGENT.asks
    run(work, Showing)


def test_a_pairing_that_takes_too_long_is_cancelled_at_bluez(adapter, monkeypatch):
    monkeypatch.setattr(bluetooth, "PAIR", 0.3, raising=False)

    async def work(bluez, ctx):
        with pytest.raises(VpcError) as late:
            await asyncio.wait_for(bluetooth.pair(ctx, {"address": HEADSET}), 3)
        assert late.value.code == "timeout" and "CancelPairing" in members(bluez)
        assert [m["ask"]["kind"] for m in ctx.sent] == ["show", "done"]
    run(work, Showing)


def test_paired_but_not_connected_is_said_as_it_is(adapter):
    async def work(bluez, ctx):
        bluez.fail["Connect"] = "org.bluez.Error.Failed"
        ctx.app.clock.gate.set()
        pairing_ = asyncio.ensure_future(bluetooth.pair(ctx, {"address": HEADSET}))
        await until(lambda: ctx.sent)
        await bluetooth.answer(ctx, {"ask": ctx.sent[0]["ask"]["id"], "ok": True})
        with pytest.raises(VpcError, match="^It is paired"):
            await pairing_
        assert members(bluez).count("Connect") == 2                         # and no third time
    run(work)


class NotYet(BlueZ):
    """The first Connect right behind Pair fails, as on 22.04 while the sound profile is not there yet."""

    def call(self, message: Message):
        if message.member == "Connect" and members(self).count("Connect") == 1:
            return Message.new_error(message, "org.bluez.Error.Failed", "br-connection-unknown")
        return super().call(message)


def test_a_connect_that_fails_right_behind_the_pairing_is_tried_once_more_a_moment_later(adapter):
    async def work(bluez, ctx):
        pairing_ = asyncio.ensure_future(bluetooth.pair(ctx, {"address": HEADSET}))
        await until(lambda: ctx.sent)
        await bluetooth.answer(ctx, {"ask": ctx.sent[0]["ask"]["id"], "ok": True})
        await until(lambda: ctx.app.clock.slept == [3])
        assert members(bluez).count("Connect") == 1
        ctx.app.clock.gate.set()
        await pairing_
        assert members(bluez).count("Connect") == 2
    run(work, NotYet)


def test_the_agent_is_registered_again_after_a_restart_of_bluez_or_a_failure(adapter):
    async def work(bluez, ctx):
        bluez.fail["RegisterAgent"] = "org.bluez.Error.Failed"
        with pytest.raises(VpcError):
            await bluetooth.discoverable(ctx, {"on": True})
        del bluez.fail["RegisterAgent"]
        await bluetooth.discoverable(ctx, {"on": True})                     # the second try works
        bluez.fail["RegisterAgent"] = "org.bluez.Error.AlreadyExists"
        await bluetooth.discoverable(ctx, {"on": True})                     # BlueZ knows it: fine
        assert members(bluez).count("RegisterAgent") == 3
        bluez.fail["UnregisterAgent"] = "org.bluez.Error.DoesNotExist"
        await bluetooth.discoverable(ctx, {"on": False})                    # a BlueZ that forgot it
        assert bluetooth.AGENT.on is None
    run(work)


def test_the_end_of_the_three_minutes_leaves_an_open_question_alone(adapter):
    async def work(bluez, ctx):
        await bluetooth.discoverable(ctx, {"on": True})
        asking = asyncio.ensure_future(bluez.ask_agent("RequestConfirmation", "ou", [bluez.headset, 7]))
        await until(lambda: ctx.sent and ctx.app.clock.slept)
        ctx.app.clock.gate.set()                                            # the three minutes are over
        ctx.app.clock.gate.clear()
        await asyncio.sleep(0.2)
        assert "UnregisterAgent" not in members(bluez)
        await bluetooth.answer(ctx, {"ask": ctx.sent[0]["ask"]["id"], "ok": True})
        assert (await asking).body == []
        ctx.app.clock.gate.set()
        await until(lambda: "UnregisterAgent" in members(bluez))
    run(work)


def test_visible_is_refused_while_bluetooth_is_off_and_nothing_stays_registered(adapter):
    async def work(bluez, ctx):
        await bluetooth.power(ctx, {"on": False})
        with pytest.raises(VpcError, match="Bluetooth is off"):
            await bluetooth.discoverable(ctx, {"on": True})
        assert "RegisterAgent" not in members(bluez)
    run(work, mouse=False)


def test_a_failed_switch_to_visible_leaves_no_agent_behind(adapter):
    async def work(bluez, ctx):
        bluez.fail["Set"] = "org.bluez.Error.NotReady"
        with pytest.raises(VpcError, match="Bluetooth is off"):
            await bluetooth.discoverable(ctx, {"on": True})
        assert bluetooth.AGENT.on is None
        with pytest.raises(VpcError, match="Bluetooth is off"):
            await bluetooth.trust(ctx, {"address": HEADSET, "on": True})    # plain words, not those of D-Bus
    run(work)


def test_a_switch_to_visible_that_fails_at_its_last_step_leaves_no_agent_behind(adapter):
    class Last(BlueZ):
        def _handle(self, message):
            if message.member == "Set" and message.body[1] == "Discoverable" and message.body[2].value:
                self.calls.append((message.path, "Refused", message.body, message.sender))
                return Message.new_error(message, "org.bluez.Error.Failed", "no")
            return super()._handle(message)

    async def work(bluez, ctx):
        with pytest.raises(VpcError):
            await bluetooth.discoverable(ctx, {"on": True})
        assert members(bluez)[-2:] == ["Refused", "UnregisterAgent"] and bluetooth.AGENT.on is None
    run(work, Last)


def test_two_answers_at_once_are_one_answer_and_a_word(adapter):
    async def work(bluez, ctx):
        first = asyncio.ensure_future(bluetooth.pair(ctx, {"address": HEADSET}))
        await until(lambda: ctx.sent)
        args = {"ask": ctx.sent[0]["ask"]["id"], "ok": True}
        said = await asyncio.gather(*(bluetooth.answer(ctx, args) for _ in range(2)), return_exceptions=True)
        assert said[0] is None and said[1].code == "not_found"
        await first
    run(work)


def test_search_twice_is_no_error_and_another_programs_search_is_named(adapter):
    async def work(bluez, ctx):
        bluez.fail["StartDiscovery"] = "org.bluez.Error.InProgress"
        await bluetooth.scan(ctx, {"on": True})
        await until(lambda: ctx.app.clock.slept == [60])                    # its minute starts again
        bluez.objects[bluez.hci]["org.bluez.Adapter1"]["Discovering"].value = True
        bluez.fail["StopDiscovery"] = "org.bluez.Error.Failed"
        with pytest.raises(VpcError, match="Another program") as refused:
            await bluetooth.scan(ctx, {"on": False})
        assert refused.value.code == "refused"
    run(work)

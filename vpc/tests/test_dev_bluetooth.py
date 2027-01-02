"""Bluetooth against a stand-in of BlueZ on a bus of the test's own."""
import asyncio

import pytest
from vpc.agent.context import VpcError
from vpc.agent.devices import bluetooth, bus, pairing
from vpc.tests.data.net_dev.dbusfake import BlueZ, private_bus
from vpc.tests.data.net_dev.fakes import FakeCtx

MOUSE, HEADSET = "AA:00:00:00:00:01", "BB:00:00:00:00:02"


@pytest.fixture
def adapter(tmp_path, monkeypatch):
    (tmp_path / "hci0").mkdir()
    monkeypatch.setattr(bluetooth, "SYS", str(tmp_path))
    monkeypatch.setattr(bluetooth, "AGENT", pairing.Agent(bluetooth._who))
    monkeypatch.setattr(bluetooth, "WINDOW", bluetooth.Window())


def run(work, mouse=True, fake=BlueZ):
    """work(bluez, ctx) on a private bus."""
    with private_bus() as address:
        async def go():
            bus.SYSTEM = address
            async with fake(address, mouse) as bluez:
                try:
                    ctx = FakeCtx(runs=[(["rfkill", "unblock", "bluetooth"], "")])
                    ctx.session = None
                    return await work(bluez, ctx)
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


def test_the_list_says_what_bluez_says_and_names_stay_text(adapter):
    async def work(bluez, ctx):
        return await bluetooth.read(ctx, {})
    data = run(work)
    assert data["present"] and data["powered"] and not data["scanning"]
    assert [d["name"] for d in data["devices"]] == ["<img src=x> Mouse", "Headset"]      # connected ones first
    assert data["devices"][1]["battery"] == 80 and not data["devices"][1]["paired"]
    assert data["devices"][0]["connected"] and data["devices"][0]["address"] == MOUSE


def test_a_pc_without_an_adapter_calls_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(bluetooth, "SYS", str(tmp_path / "none"))
    assert asyncio.run(bluetooth.read(FakeCtx(), {})) == bluetooth.NOTHING       # no bus was asked: none is there


def test_off_with_a_connected_mouse_goes_back_by_itself(adapter):
    async def work(bluez, ctx):
        answer = await bluetooth.power(ctx, {"on": False})
        assert bluez.adapter("Powered") is False
        assert ctx.guards[0]["kind"] == "rev-a" and ctx.guards[0]["seconds"] == 60
        await ctx.guards[0]["restore"](ctx, ctx.guards[0]["saved"])
        assert bluez.adapter("Powered") is True
        return answer
    assert run(work)["change"]["what"] == "Bluetooth off"


def test_off_without_a_keyboard_or_mouse_just_switches(adapter):
    async def work(bluez, ctx):
        assert await bluetooth.power(ctx, {"on": False}) is None
        assert bluez.adapter("Powered") is False and not ctx.guards
        await bluetooth.power(ctx, {"on": True})
        assert bluez.adapter("Powered") is True
        assert ctx.commands("rfkill") == [["rfkill", "unblock", "bluetooth"]]      # only before switching on
    run(work, mouse=False)


@pytest.mark.parametrize("yes", [True, False])
def test_a_pairing_question_reaches_the_browser_and_its_answer_goes_back(adapter, yes):
    async def work(bluez, ctx):
        pairing_ = asyncio.ensure_future(bluetooth.pair(ctx, {"address": HEADSET}))
        await until(lambda: ctx.sent)
        ask = ctx.sent[0]["ask"]
        assert ctx.sent[0]["t"] == "ask" and ask["kind"] == "confirm" and ask["value"] == "004711"
        assert ask["device"] == HEADSET and ask["name"] == "Headset"
        await bluetooth.answer(ctx, {"ask": ask["id"], "ok": yes})                      # bt.answer
        if yes:
            await pairing_
            assert bluez.objects[bluez.headset]["org.bluez.Device1"]["Trusted"].value is True
            assert [c[1] for c in bluez.calls if c[1] in ("Pair", "Connect")] == ["Pair", "Connect"]
        else:
            with pytest.raises(VpcError) as refused:
                await pairing_
            assert refused.value.msg == "The pairing was refused."
            assert not [c for c in bluez.calls if c[1] == "Connect"]
        with pytest.raises(VpcError):
            bluetooth.AGENT.answer(ask["id"], True, "")             # the question is over
    run(work)


def test_a_number_to_type_is_shown_once_and_withdrawn_when_bluez_gives_up(adapter):
    async def work(bluez, ctx):
        await bluetooth.discoverable(ctx, {"on": True})             # registers the agent
        await bluez.ask_agent("DisplayPasskey", "ouq", [bluez.headset, 123, 0])
        await bluez.ask_agent("DisplayPasskey", "ouq", [bluez.headset, 123, 3])     # one sheet, not one per key
        assert len(ctx.sent) == 1
        assert ctx.sent[0]["ask"] | {"id": ""} == {"id": "", "kind": "show", "device": HEADSET, "name": "Headset",
                                                   "value": "000123"}
        await bluez.ask_agent("Cancel")
        assert [m["ask"]["kind"] for m in ctx.sent] == ["show", "done"]
        assert ctx.sent[1]["ask"]["id"] == ctx.sent[0]["ask"]["id"] and not bluetooth.AGENT.asks
    run(work)


@pytest.mark.parametrize("member, signature, kind, given, answered", [
    ("RequestPinCode", "o", "pin", "0000", "0000"), ("RequestPasskey", "o", "passkey", "123456", 123456),
    ("RequestAuthorization", "o", "authorize", "", None)])
def test_what_he_types_is_what_bluez_gets(adapter, member, signature, kind, given, answered):
    async def work(bluez, ctx):
        await bluetooth.discoverable(ctx, {"on": True})
        asking = asyncio.ensure_future(bluez.ask_agent(member, signature, [bluez.headset]))
        await until(lambda: ctx.sent)
        ask = ctx.sent[0]["ask"]
        assert ask["kind"] == kind
        await bluetooth.answer(ctx, {"ask": ask["id"], "ok": True, "value": given})
        reply = await asking
        assert reply.body == ([] if answered is None else [answered])
    run(work)


def test_a_question_that_nobody_answers_is_refused_and_withdrawn(adapter, monkeypatch):
    monkeypatch.setattr(pairing, "WAIT", 0.2)

    async def work(bluez, ctx):
        with pytest.raises(VpcError):
            await bluetooth.pair(ctx, {"address": HEADSET})
        assert [m["ask"]["kind"] for m in ctx.sent] == ["confirm", "done"]
    run(work)


def test_visible_for_three_minutes_and_then_nothing_more(adapter):
    async def work(bluez, ctx):
        await bluetooth.discoverable(ctx, {"on": True})
        assert bluez.adapter("Discoverable") and bluez.adapter("Pairable")
        assert bluez.adapter("DiscoverableTimeout") == 180 == bluez.adapter("PairableTimeout")
        assert {c[1] for c in bluez.calls} >= {"RegisterAgent", "RequestDefaultAgent"}
        await until(lambda: ctx.app.clock.slept == [180])
        ctx.app.clock.gate.set()                                            # the three minutes are over
        await until(lambda: any(c[1] == "UnregisterAgent" for c in bluez.calls))
        await bluetooth.discoverable(ctx, {"on": False})
        assert bluez.adapter("Discoverable") is False
    run(work)


def test_the_search_stops_after_a_minute(adapter):
    async def work(bluez, ctx):
        await bluetooth.scan(ctx, {"on": True})
        assert bluez.adapter("Discovering") is True
        await until(lambda: ctx.app.clock.slept == [60])
        ctx.app.clock.gate.set()
        await until(lambda: bluez.adapter("Discovering") is False)
        await bluetooth.scan(ctx, {"on": False})                        # already stopped: no error
    run(work)


def test_each_device_action_finds_the_device_by_its_address(adapter):
    async def work(bluez, ctx):
        await bluetooth.connect(ctx, {"address": HEADSET})
        await bluetooth.disconnect(ctx, {"address": HEADSET})
        await bluetooth.trust(ctx, {"address": HEADSET, "on": True})
        await bluetooth.block(ctx, {"address": HEADSET, "on": True})
        await bluetooth.forget(ctx, {"address": HEADSET})
        done = [(c[0], c[1]) for c in bluez.calls if c[1] not in ("GetManagedObjects",)]
        assert (bluez.headset, "Connect") in done and (bluez.headset, "Disconnect") in done
        assert (bluez.hci, "RemoveDevice") in done
        assert bluez.objects[bluez.headset]["org.bluez.Device1"]["Blocked"].value is True
        with pytest.raises(VpcError) as unknown:
            await bluetooth.connect(ctx, {"address": "CC:00:00:00:00:03"})
        assert unknown.value.code == "not_found"
        bluez.fail["Connect"] = "org.bluez.Error.ConnectionAttemptFailed"
        with pytest.raises(VpcError) as silent:
            await bluetooth.connect(ctx, {"address": HEADSET})
        assert "did not answer" in silent.value.msg
    run(work)


def test_bluetooth_off_refuses_a_search(adapter):
    async def work(bluez, ctx):
        await bluetooth.power(ctx, {"on": False})
        with pytest.raises(VpcError, match="off"):
            await bluetooth.scan(ctx, {"on": True})
    run(work, mouse=False)

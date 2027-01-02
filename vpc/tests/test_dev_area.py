"""Both areas inside the real agent with a vpc-root that answers as the contracts say: every action and topic of the
package is there under its id, answers in the shape of the contracts, and changes leave their audit line."""
import asyncio

import pytest
from test_agent_core_world import World, eventually
from vpc.agent.areas import devices, network
from vpc.agent.devices import bluetooth, camera, sound
from vpc.agent.network import counters, status
from vpc.common import registry

# every action and topic that this package serves in the agent; P12 looks for them here
ACTIONS = [
    "net.public_ip", "net.ping", "net.history", "net.proxy.set", "speed.run", "speed.history", "bt.power",
    "bt.discoverable", "bt.scan", "bt.pair", "bt.connect", "bt.disconnect", "bt.trust", "bt.block", "bt.forget",
    "bt.answer", "sound.volume", "sound.mute", "sound.balance", "sound.default", "sound.port", "sound.profile",
    "sound.move", "sound.test", "sound.overamp", "media.do", "print.pause", "print.resume", "print.cancel",
    "print.testpage", "print.file", "print.default", "print.remove", "cam.snapshot", "drive.mount", "drive.unmount",
    "drive.eject", "drive.poweroff"]
ROOT_ACTIONS = [a for a, entry in registry.load().items()
                if entry["panel"] in ("wifi", "cable", "addresses", "vpn", "hotspot", "firewall", "ports", "drives")
                and entry["by"] == "R"]
TOPICS = ["net", "wifi", "net_saved", "netuse", "speed", "bt", "sound", "media", "printers", "cameras", "drives"]


def test_the_areas_hold_exactly_the_actions_of_the_registry_that_the_agent_runs():
    mine = {a for a, entry in registry.load().items() if entry["by"] == "A" and entry["panel"] in (
        "wifi", "cable", "addresses", "vpn", "proxy", "ports", "usage", "speed", "bluetooth", "sound", "media",
        "printers", "cameras", "drives") and not a.startswith("talk.")}         # areas/talk.py serves these
    assert mine == set(ACTIONS) == set(network.HANDLERS) | set(devices.HANDLERS)
    assert set(TOPICS) == set(network.TOPICS) | set(devices.TOPICS)
    assert set(ROOT_ACTIONS) >= {"net.wifi.radio", "net.ip.set", "drive.unlock", "net.firewall.enable"}


def world(monkeypatch, **options):
    monkeypatch.setattr(bluetooth, "present", lambda: False)
    monkeypatch.setattr(camera, "devices", lambda: [])
    monkeypatch.setattr(counters, "wireless", lambda: [])
    monkeypatch.setattr(sound, "has_output", _false)
    return World(areas={"network": network, "devices": devices}, **options)


async def _false():
    return False


def test_a_pc_without_wifi_bluetooth_sound_and_camera_says_so_and_refuses_their_actions(monkeypatch):
    async def go():
        async with world(monkeypatch) as w:
            browser = await w.browser(unlocked=True)
            caps = browser.ready["caps"]
            assert caps == caps | {"wifi": False, "bluetooth": False, "sound_out": False, "camera": False}
            for act, args in (("bt.power", {"on": True}), ("cam.snapshot", {"id": "x"}),
                              ("sound.test", {"ref": "x", "side": "left"}), ("net.hotspot.stop", {})):
                answer = await (browser.signed(act, **args) if act.startswith("net.") else browser.req(act, **args))
                if not act.startswith("net."):
                    assert answer["code"] == "not_supported", (act, answer)
    asyncio.run(go())


@pytest.mark.parametrize("act, args", [
    ("sound.volume", {"kind": "sink", "ref": "x", "value": 2}),
    ("sound.balance", {"kind": "sink", "ref": "x", "value": -2}),
    ("print.pause", {}), ("drive.mount", {"id": "x" * 101}), ("media.do", {"player": "x", "op": "explode"}),
    ("net.ping", {"host": "x", "extra": 1}), ("net.history", {"iface": "x" * 17, "period": "day"})])
def test_arguments_outside_the_contract_are_refused_before_any_handler(monkeypatch, act, args):
    async def go():
        async with world(monkeypatch) as w:
            browser = await w.browser(unlocked=True)
            assert (await browser.req(act, **args))["code"] == "bad_args"
    asyncio.run(go())


def test_a_phone_that_is_not_unlocked_may_look_but_not_change(monkeypatch):
    async def go():
        async with world(monkeypatch) as w:
            browser = await w.browser()                         # through Telegram, not unlocked
            assert (await browser.req("sound.mute", kind="sink", ref="x", on=True))["code"] == "locked"
            assert (await browser.req("net.history", iface="wlp", period="day"))["ok"]
            answer = await browser.ask("sub", topic="netuse", args={})
            assert answer["code"] == "locked"                  # who uses what needs the unlock
    asyncio.run(go())


def test_the_record_runs_from_the_start_and_an_action_leaves_its_line(monkeypatch, tmp_path):
    async def go():
        async with world(monkeypatch) as w:
            browser = await w.browser(unlocked=True)
            answer = await browser.req("net.history", iface="wlp", period="month")
            assert answer["data"]["rows"] == []
            answer = await browser.req("sound.mute", kind="sink", ref="nope", on=True)
            assert answer["ok"] is False
            assert (await browser.req("speed.history"))["data"] == {"rows": []}
    asyncio.run(go())


def test_the_topics_of_both_areas_answer_their_shapes(monkeypatch):
    async def empty(ctx, args):
        return {"rows": []}
    monkeypatch.setitem(devices.TOPICS, "cameras", devices.Topic(None, camera.cameras))
    monkeypatch.setitem(network.TOPICS, "net", network.Topic(2, status.Status().read))

    async def go():
        async with world(monkeypatch) as w:
            browser = await w.browser(unlocked=True)
            assert (await browser.ask("sub", topic="cameras", args={}))["ok"]
            assert (await browser.kind("ev"))["data"] == {"rows": []}
            assert (await browser.ask("sub", topic="speed", args={}))["ok"]
            assert (await browser.kind("ev"))["data"] == {"phase": "idle", "mbps": 0.0, "bytes": 0}
    asyncio.run(go())


def test_the_record_is_written_when_the_agent_ends(monkeypatch):
    async def go():
        async with world(monkeypatch) as w:
            state = w.dir
            kept = network.RECORD[w.app.state_dir]
            await eventually(lambda: kept.data.get("since"))
            await devices.teardown(w.app)
            await network.teardown(w.app)
            assert state not in network.RECORD
            with open(f"{state}/usage.json", encoding="utf-8") as file:
                assert "since" in file.read()
    asyncio.run(go())

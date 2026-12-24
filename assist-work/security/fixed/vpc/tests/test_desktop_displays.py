"""`display.apply`: checked against what Mutter lists, applied with method 1 only, gone back after 60 s without Keep,
and on Keep written into monitors.xml, where the other configurations stay."""
import asyncio
import json
import xml.etree.ElementTree as ET

import pytest
from data.desktop import states
from data.desktop.desktop import Desk, install
from test_agent_core_world import World, eventually

from vpc.agent.areas import desktop
from vpc.agent.context import VpcError
from vpc.agent.desktop import displays, layout, monitorsxml

MODE = "1920x1080@60.000"


def wanted(**over):
    rows = [{"connector": c, "mode": MODE, "x": x, "y": 0, "scale": 1.0, "transform": 0, "primary": c == "DP-4",
             "enabled": True} for c, x in (("HDMI-3", 0), ("DP-4", 1920), ("HDMI-2", 3840))]
    for connector, change in over.items():
        next(r for r in rows if r["connector"] == connector.replace("_", "-")).update(change)
    return json.dumps(rows)


def test_a_layout_is_taken_only_as_mutter_lists_it():
    data = states.mercy()
    good = layout.parse(data, wanted(HDMI_2={"scale": 1.25, "transform": 1}))
    assert [one["monitors"][0]["connector"] for one in good] == ["HDMI-3", "DP-4", "HDMI-2"]
    assert good[2]["scale"] == 1.25 and good[2]["transform"] == 1
    off = layout.parse(data, wanted(HDMI_2={"enabled": False}))
    assert len(off) == 2
    mirror = layout.parse(data, wanted(HDMI_2={"mirror_of": "DP-4"}))
    assert [m["connector"] for m in mirror[1]["monitors"]] == ["DP-4", "HDMI-2"]


@pytest.mark.parametrize("text", [
    "[", "{}", json.dumps([1]), wanted(DP_4={"mode": "1x1@1"}), wanted(DP_4={"scale": 1.1}),
    wanted(DP_4={"transform": 9}), wanted(DP_4={"x": -5}), wanted(DP_4={"x": 1.5}), wanted(DP_4={"primary": False}),
    wanted(HDMI_2={"primary": True}), wanted(DP_4={"extra": 1}), wanted(HDMI_2={"mirror_of": "nothing"}),
    wanted(HDMI_2={"mirror_of": "DP-4", "mode": "1280x720@60.000"}),
    wanted(DP_4={"enabled": False}, HDMI_2={"enabled": False}, HDMI_3={"enabled": False}),
    json.dumps(json.loads(wanted())[:2]), json.dumps(json.loads(wanted()) * 2)])
def test_a_wrong_layout_is_refused(text):
    with pytest.raises(VpcError) as error:
        layout.parse(states.mercy(), text)
    assert error.value.code == "bad_args"


def test_girni_has_scales_1_and_2_only():
    rows = [{"connector": "DP-3", "mode": MODE, "x": 0, "y": 0, "scale": 1.25, "transform": 0, "primary": True,
             "enabled": True}, {"connector": "VGA-4-1", "enabled": False}]
    with pytest.raises(VpcError, match="scale"):
        layout.parse(states.girni(), json.dumps(rows))


def test_the_topic_shows_a_monitor_that_is_connected_but_off():
    rows = displays.rows(states.girni())
    off = rows["monitors"][1]
    assert off["connector"] == "VGA-4-1" and off["enabled"] is False and off["mode"] == "1024x768@60.000"
    assert rows["layout_mode"] == 2 and rows["monitors"][0]["enabled"] is True


@pytest.fixture
def desk(tmp_path, monkeypatch):
    made = Desk(tmp_path)
    install(monkeypatch, made)
    return made


def calls(desk):
    return [argv[9:] for argv in desk.ran if "ApplyMonitorsConfig" in argv]


def within(desk, body):
    async def run():
        async with World(areas={"desktop": desktop}) as world:
            world.root.answers["read"] = lambda message: {"wanted": []}
            await body(world, await world.browser(unlocked=True))
    asyncio.run(run())


def places(desk):
    return sorted((one[0], one[3], [m[0] for m in one[5]]) for one in desk.mutter[2])


def state_is(name):
    return lambda m: m["t"] == "change" and m["change"]["state"] == name


def test_apply_verifies_then_uses_method_1_and_goes_back_by_itself(desk):
    before = places(desk)

    async def body(world, b):
        answer = await b.req("display.apply", layout=wanted(HDMI_2={"transform": 1}))
        assert answer["data"]["change"]["kind"] == "rev" and answer["data"]["change"]["seconds"] == 60
        world.later(1)
        await b.until(state_is("pending"))
        assert [c[1] for c in calls(desk)] == ["0", "1"]           # checked first, then temporary
        assert places(desk) != before
        world.later(61)
        await b.until(state_is("reverted"))
        assert places(desk) == before
        assert {c[1] for c in calls(desk)} <= {"0", "1"}            # never the persistent method
    within(desk, body)


def test_a_bad_layout_changes_nothing(desk):
    async def body(world, b):
        answer = await b.req("display.apply", layout=wanted(DP_4={"mode": "no"}))
        assert answer["code"] == "bad_args" and calls(desk) == []
    within(desk, body)


def test_keep_writes_monitors_xml_and_leaves_the_others(desk):
    config = desk.tmp / "config"
    other = ('<monitors version="2"><configuration><logicalmonitor><x>0</x><y>0</y><scale>1</scale><primary>yes'
             '</primary><monitor><monitorspec><connector>DP-9</connector><vendor>XXX</vendor><product>Other</product>'
             '<serial>1</serial></monitorspec><mode><width>800</width><height>600</height><rate>60.000</rate></mode>'
             '</monitor></logicalmonitor></configuration></monitors>')
    (config / "monitors.xml").write_text(other)

    async def body(world, b):
        change = (await b.req("display.apply", layout=wanted(HDMI_2={"transform": 1}, HDMI_3={"enabled": False},
                                                             DP_4={"x": 0})))["data"]["change"]
        world.later(1)
        await b.until(state_is("pending"))
        assert (await b.req("change.keep", id=change["id"]))["ok"]
        await eventually(lambda: "rotation" in (config / "monitors.xml").read_text())
    within(desk, body)
    root = ET.parse(config / "monitors.xml").getroot()
    configurations = root.findall("configuration")
    assert len(configurations) == 2 and "DP-9" in ET.tostring(configurations[0]).decode()
    kept = configurations[1]
    assert kept.find("layoutmode") is None and kept.findtext("disabled/monitorspec/connector") == "HDMI-3"
    turned = [one for one in kept.findall("logicalmonitor") if one.find("transform") is not None]
    assert turned[0].findtext("transform/rotation") == "left"
    assert turned[0].findtext("monitor/monitorspec/product") == "LG IPS FULLHD"
    assert turned[0].findtext("monitor/mode/rate") == "60.000"
    assert (config / "monitors.xml.vpc-old").read_text() == other


def test_keeping_again_replaces_the_configuration_of_the_same_monitors(tmp_path):
    data = states.mercy()
    for transform in (1, 3):
        monitorsxml.write(str(tmp_path), data, layout.parse(data, wanted(HDMI_2={"transform": transform})))
    root = ET.parse(tmp_path / "monitors.xml").getroot()
    assert [c.findtext("logicalmonitor[3]/transform/rotation") for c in root.findall("configuration")] == ["right"]


def test_a_monitors_xml_that_cannot_be_read_is_not_written_over(tmp_path):
    (tmp_path / "monitors.xml").write_text("<monitors")
    with pytest.raises(VpcError, match="cannot be read"):
        monitorsxml.write(str(tmp_path), states.mercy(), layout.parse(states.mercy(), wanted()))
    assert (tmp_path / "monitors.xml").read_text() == "<monitors"


def test_a_way_back_without_the_monitor_that_was_unplugged():
    data = states.mercy()
    saved = displays.current(data)
    data[1] = data[1][:2]                                   # HDMI-3 is gone
    fitted = layout.fitted(data, saved)
    assert [one["monitors"][0]["connector"] for one in fitted] == ["DP-4", "HDMI-2"]
    assert [one["primary"] for one in fitted] == [True, False]


@pytest.mark.parametrize("panel,change", [
    ("dock", lambda desk: desk.extensions.update({"ding@rastersoft.com": False})),
    ("power", lambda desk: desk.bus.update({"ActiveProfile": "performance"})),
    ("sharing", lambda desk: desk.units.update({"ssh.service": "disabled"}))])
def test_what_is_no_gsettings_key_is_seen_by_reading_the_rows_again(desk, monkeypatch, panel, change):
    from vpc.agent.desktop import apply

    async def go():
        ctx, seen = desk.ctx, apply.Seen(panel)
        env = await ctx.env()
        first = (await seen.look(ctx, env))["settings_rev"]
        change(desk)                                # at the PC, and dconf does not move
        assert (await seen.look(ctx, env))["settings_rev"] == first          # not read again yet
        monkeypatch.setattr(apply, "AGAIN", 0)
        assert (await seen.look(ctx, env))["settings_rev"] != first
    asyncio.run(go())


def test_the_topic_tells_when_a_setting_of_the_panel_changes(desk, tmp_path):
    async def body(world, b):
        assert (await b.ask("sub", topic="displays", args={"panel": "mouse"}))["ok"]
        first = (await b.kind("ev"))["data"]
        assert first["night"] is False and first["dnd"] is False and first["settings_rev"]
        await displays_write(world, "org.gnome.desktop.peripherals.mouse", "natural-scroll", True)
        second = (await b.kind("ev", 8))["data"]
        assert second["settings_rev"] != first["settings_rev"]
        await displays_write(world, "org.gnome.desktop.notifications", "show-banners", False)
        third = (await b.kind("ev", 8))["data"]
        assert third["dnd"] is True and third["settings_rev"] == second["settings_rev"]      # not of this panel

    async def displays_write(world, schema, key, value):
        from vpc.agent.desktop import gs
        await gs.batch(world.app.ctx, [{"op": "write", "schema": schema, "key": key, "value": value}])
    within(desk, body)

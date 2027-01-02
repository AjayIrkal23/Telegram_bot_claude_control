"""The real GNOME Shell of this PC (42 to 50), private: its own D-Bus, home and configuration, two virtual monitors and our
extension. The agent's own code talks to it: windows and clipboard through the extension, displays through Mutter, and a
kept layout is there again after a restart of the shell. Nothing of it reaches the real desktop."""
import asyncio
import json
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from data.desktop.session import PYTHON, Shell, agent, shell_version

from vpc.agent.context import VpcError
from vpc.agent.desktop import apply, clipboard, displays, windows

pytestmark = pytest.mark.skipif(not shell_version(), reason="not here: gnome-shell")
VPC = Path(__file__).resolve().parents[1]
BUILD = "gnome-42" if shell_version() < 45 else "gnome-46"
UUID = "virtual-pc@docketrun"
MONITORS = ["1280x720", "1024x768"]
OTHER = ('<monitors version="2"><configuration><logicalmonitor><x>0</x><y>0</y><scale>1</scale><primary>yes</primary>'
         '<monitor><monitorspec><connector>DP-9</connector><vendor>XXX</vendor><product>Other</product><serial>1'
         '</serial></monitorspec><mode><width>800</width><height>600</height><rate>60.000</rate></mode></monitor>'
         '</logicalmonitor></configuration></monitors>')


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    """Configuration and data of the private desktop, kept over a restart of the shell."""
    top = tmp_path_factory.mktemp("shell")
    config, data = top / "config", top / "data"
    (config / "glib-2.0" / "settings").mkdir(parents=True)
    (config / "glib-2.0" / "settings" / "keyfile").write_text(
        f"[org/gnome/shell]\nenabled-extensions=['{UUID}']\nwelcome-dialog-last-shown-version='999'\n"
        "[org/gnome/desktop/session]\nidle-delay=uint32 0\n")
    (config / "monitors.xml").write_text(OTHER)
    shutil.copytree(VPC / "extension" / BUILD, data / "gnome-shell" / "extensions" / UUID)
    return {"XDG_CONFIG_HOME": str(config), "XDG_DATA_HOME": str(data)}


@pytest.fixture(scope="module")
def desk(home):
    with Shell(monitors=MONITORS, env=home) as desk:
        for _ in range(300):
            if desk.on_bus("in.docketrun.Pc1"):
                break
            subprocess.run(["sleep", "0.1"])
        assert desk.on_bus("in.docketrun.Pc1"), "the extension never came"
        yield desk
    left = [pid for pid in desk.pids if Path(f"/proc/{pid}").exists()]
    assert not left, f"still running after the test: {left}"


@pytest.fixture
def ctx(desk, monkeypatch):
    return agent(desk.env, monkeypatch)


def test_the_extension_lists_shows_and_closes_windows(desk, ctx):
    opened = subprocess.Popen([PYTHON, str(Path(__file__).parent / "data" / "desktop" / "windows.py"), "one", "two"],
                              env=desk.env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)

    async def go():
        env = await ctx.env()
        assert await windows.backend(ctx, env) == "extension"
        for _ in range(100):
            found = {one["title"]: one for one in (await windows.topic(ctx, {}))["rows"]}
            if {"one", "two"} <= set(found):
                break
            await asyncio.sleep(0.1)
        assert {"id", "title", "app", "pid", "monitor", "focused", "minimized"} <= set(found["one"])
        assert found["one"]["pid"] == opened.pid and found["one"]["monitor"] in (0, 1)
        one, two = found["one"]["id"], found["two"]["id"]

        async def rows():
            await asyncio.sleep(0.5)
            return {r["id"]: r for r in (await windows.topic(ctx, {}))["rows"]}
        await windows.activate(ctx, {"id": one})
        assert (await rows())[one]["focused"] is True
        await windows.minimize(ctx, {"id": one})
        assert (await rows())[one]["minimized"] is True
        desk.overview(True)                                     # the extension leaves it, unlike a request on X11
        await windows.activate(ctx, {"id": one})
        assert (await rows())[one]["minimized"] is False and (await rows())[one]["focused"] is True
        await windows.close(ctx, {"id": two})
        assert two not in await rows()
        with pytest.raises(VpcError) as error:
            await windows.close(ctx, {"id": two})
        assert error.value.code == "not_found"
    try:
        assert opened.stdout.readline().strip() == "ready"
        asyncio.run(go())
        assert opened.stdout.readline().strip() == "closed two"
    finally:
        opened.kill()
        opened.wait()


@pytest.mark.parametrize("text", ["plain", "-x --looks like an option", "ಕನ್ನಡ 😀\nsecond line", "long " * 40_000])
def test_the_clipboard_goes_both_ways(desk, ctx, text):
    async def go():
        await clipboard.set_(ctx, {"text": text})
        assert await clipboard.get(ctx, {}) == {"text": text}
    asyncio.run(go())


def shown(ctx, env):
    async def go():
        return displays.rows(await displays.state(ctx, env))
    return asyncio.run(go())


def laid_out(rows):
    return {m["connector"]: (m["x"], m["y"], m["primary"], m["transform"], m["enabled"]) for m in rows["monitors"]}


def test_display_apply_then_keep_holds_after_a_restart_of_the_shell(desk, ctx, home, monkeypatch):
    before = laid_out(shown(ctx, desk.env))
    modes = {m["connector"]: m["mode"] for m in shown(ctx, desk.env)["monitors"]}
    wanted = [{"connector": "Meta-1", "mode": modes["Meta-1"], "x": 0, "y": 0, "scale": 1, "transform": 0,
               "primary": True, "enabled": True},
              {"connector": "Meta-0", "mode": modes["Meta-0"], "x": 1024, "y": 0, "scale": 1, "transform": 1,
               "primary": False, "enabled": True}]
    steps = {}

    async def guard(ctx_, kind, what, seconds, save, put, restore, keep=None):
        steps.update(saved=await save(), restore=restore, keep=keep)
        await put()
        return {"id": "c1"}
    monkeypatch.setattr("vpc.agent.context.Ctx.guard", guard)
    asyncio.run(apply.apply(ctx, {"layout": json.dumps(wanted)}))
    after = laid_out(shown(ctx, desk.env))
    assert after == {"Meta-1": (0, 0, True, 0, True), "Meta-0": (1024, 0, False, 1, True)}
    asyncio.run(steps["restore"](ctx, steps["saved"]))              # the way back
    assert laid_out(shown(ctx, desk.env)) == before
    asyncio.run(apply.apply(ctx, {"layout": json.dumps(wanted)}))
    asyncio.run(steps["keep"]())
    written = ET.parse(Path(home["XDG_CONFIG_HOME"]) / "monitors.xml").getroot()
    products = [sorted(one.text for one in c.iter("product")) for c in written.findall("configuration")]
    # the other configuration is still there (Mutter itself adds a copy with its <layoutmode>), and one is ours
    assert products.count(["MetaVirtualMonitor", "MetaVirtualMonitor"]) == 1 and ["Other"] in products
    with Shell(monitors=MONITORS, env=home) as again:
        ctx_again = agent(again.env, monkeypatch)
        assert laid_out(shown(ctx_again, again.env)) == after


def test_a_layout_that_mutter_refuses_is_said_before_anything_changes(desk, ctx):
    before = laid_out(shown(ctx, desk.env))
    modes = {m["connector"]: m["mode"] for m in shown(ctx, desk.env)["monitors"]}
    apart = [{"connector": name, "mode": modes[name], "x": x, "y": 0, "scale": 1, "transform": 0,
              "primary": name == "Meta-0", "enabled": True} for name, x in (("Meta-0", 0), ("Meta-1", 5000))]
    with pytest.raises(VpcError) as error:
        asyncio.run(apply.apply(ctx, {"layout": json.dumps(apart)}))
    assert error.value.code == "bad_args" and error.value.msg
    assert laid_out(shown(ctx, desk.env)) == before


def test_mutter_takes_the_way_back_without_a_monitor_that_was_unplugged(desk, ctx):
    """The left monitor of the saved layout is gone, so the other one would stand at 1280,0, which Mutter refuses."""
    saved = asyncio.run(displays.state(ctx, desk.env))
    before = displays.current(saved)
    left, right = sorted(before, key=lambda one: one["x"])
    unplugged = left | {"monitors": [{"connector": "DP-9", "mode": "1280x720@60.000"}]}
    try:
        asyncio.run(apply.restore(ctx, {"layout": [unplugged, right]}))
        now = laid_out(shown(ctx, desk.env))
        assert now[right["monitors"][0]["connector"]][:3] == (0, 0, True)
        assert now[left["monitors"][0]["connector"]][4] is False
    finally:
        asyncio.run(apply.restore(ctx, {"layout": before}))

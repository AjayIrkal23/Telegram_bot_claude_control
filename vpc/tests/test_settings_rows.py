"""The rows of contracts 10.5: every id is there with a backend or an action of the registry, and every row that can be
written is written once and read back, through the real gsettings helper into a private keyfile and against a fake PC.
`settings.list`, `.index`, `.set` and `.reset` answer in the shapes of contracts 10.3."""
import asyncio
import json

import pytest
from data.desktop.machine import Machine
from data.desktop.private import keyfile

from vpc.agent.areas import settings, settings_rows
from vpc.agent.context import VpcError
from vpc.agent.desktop import read, write
from vpc.common import registry

IDS = """
night.on night.auto night.from night.to night.warmth night.pause frac xwayland.scale brightness
power.mode dim blank suspend.ac button
hotcorner edges restore ws.dynamic ws.count ws.primary switch.ws switch.monitor
style accent accent.g wallpaper wallpaper.mode
icons dg.size dg.corner dg.home dock dock.autohide dock.panel dock.size dock.screens dock.side dock.mounts dock.mounted
dock.network dock.trash tiling tiling.popup tiling.groups pinned
left speed accel natural double touchpad
sources per_window xkb login_layout overview_key numlock repeat interval delay custom
a.menu a.reader a.contrast a.shapes a.motion a.text a.cursor a.soundkeys a.scrollbars a.loud a.bell a.bell_type a.osk
a.keys_enable a.blink a.blink_time a.sticky a.sticky_off a.sticky_beep a.slow a.slow_delay a.slow_press a.slow_accept
a.slow_reject a.bounce a.bounce_delay a.bounce_beep a.mousekeys a.locate a.hover_focus a.secondary a.secondary_time
a.dwell a.dwell_time a.dwell_threshold a.zoom a.zoom_factor a.lens.position a.lens.mode a.lens.mouse a.lens.focus
a.lens.edges a.cross.show a.cross.clip a.cross.thickness a.cross.length a.cross.color a.cross.opacity a.filter.invert
a.filter.brightness_red a.filter.brightness_green a.filter.brightness_blue a.filter.contrast_red
a.filter.contrast_green a.filter.contrast_blue a.filter.saturation
lock lock_delay lock_suspend location camera mic history history_days history.clear auto_trash auto_temp age
trash.empty temp.delete report insights connectivity screentime.history screentime.limit screentime.seconds
screentime.grayscale breaks.selected breaks.interval breaks.duration breaks.sound security
dnd lockscreen sounds forward
search.apps search.disabled search.order search.folders
default.browser default.mail default.calendar default.music default.video default.photos autorun autorun.start
autorun.ignore autorun.open
formats language clock24 weekday date seconds weekstart weeknumbers ntp time timezone autotz
autologin accounts accounts.add color.calibrate
name rdp vnc rygel rdp.view ssh
about.os about.gnome about.session about.kernel about.cpu about.memory about.gpu about.model about.firmware
""".split()
PANELS = ["displays", "power", "multitasking", "appearance", "dock", "mouse", "keyboard", "accessibility", "privacy",
          "notifications", "search", "apps", "region", "users", "accounts", "color", "sharing", "about"]


@pytest.fixture
def machine(tmp_path, monkeypatch):
    made = Machine(tmp_path)
    made.install(monkeypatch)
    pictures = tmp_path / "data" / "backgrounds"
    pictures.mkdir(parents=True)
    (pictures / "own_one.png").write_bytes(b"x")
    return made


def run(work):
    return asyncio.run(work)


async def listed(machine, panel):
    return await settings.listing(machine.ctx, {"panel": panel})


async def one(machine, panel, row_id):
    return next(r for r in await listed(machine, panel) if r["id"] == row_id)


def set_(machine, row_id, value):
    return settings.set_(machine.ctx, {"id": row_id, "value": json.dumps(value)})


def test_every_row_of_the_contract_is_there_once():
    assert sorted(r.id for r in settings_rows.ROWS) == sorted(IDS)
    assert settings_rows.HANDLERS == {}


def test_every_row_has_a_backend_or_an_action_of_the_registry():
    for row in settings_rows.ROWS:
        if row.act:
            assert row.act["id"] in registry.load(), row.id
            takes = set(registry.load()[row.act["id"]]["args"])
            assert set(row.act.get("args", {})) | {row.act["arg"]} <= takes, row.id
        elif row.kind != "info":
            assert row.keys or row.via in settings.READERS, row.id
            plain = ("g", "custom", "colour", "apps_list", "xkb", "autotz", "suspend")    # written as they are
            assert row.via in plain or row.via in write.WRITERS, row.id
    assert {r.panel for r in settings_rows.ROWS} == set(PANELS)


def test_lists_every_panel_in_the_shape_of_the_contract(machine):
    async def all_of_them():
        for panel in PANELS:
            rows = await listed(machine, panel)
            for row in rows:
                assert {"id", "label", "kind", "value"} <= set(row), row
                assert row["kind"] in ("toggle", "choice", "slider", "number", "text", "list", "action", "info")
                assert row.get("absent") is None or row["value"] is None
                if row["kind"] == "choice" and not row.get("absent"):
                    assert row["value"] in [o["v"] for o in row["options"]], row
                json.dumps(row)
    run(all_of_them())


def test_what_this_pc_lacks_is_grey_with_the_reason(machine):
    async def look():
        assert (await one(machine, "power", "suspend.ac"))["absent"] == "Suspend is switched off on mercy."
        assert "Wayland" in (await one(machine, "displays", "frac"))["absent"]
        assert (await one(machine, "displays", "brightness"))["value"].startswith("Needs ddcutil")
        assert [r for r in await listed(machine, "appearance") if r["id"] == "accent.g"] == []
    run(look())


def other_value(row):
    value, kind = row["value"], row["kind"]
    if kind == "toggle":
        return not value
    if kind == "choice":
        return next((o["v"] for o in row["options"] if o["v"] != value), value)
    if kind in ("slider", "number"):
        step = row.get("step", 1)
        up = value + step
        return up if up <= row.get("max", up) else value - step
    if kind == "list":
        if row["id"] == "custom":
            return [{"name": "Test", "command": "true", "binding": "<Super>F11"}]
        if row["id"].startswith("shortcuts."):
            return ["<Super>F12"]
        options = [o["v"] for o in row.get("options", [])]
        extra = next((o for o in options if o not in value), None)
        return value[1:] if extra is None and value else [*value, extra or "x-content/audio-cdda"]
    if kind == "text":
        return "#00ff00"
    return True


def writable(row):
    return not row.get("absent") and not row.get("act") and row["kind"] != "info"


def test_every_row_that_can_be_written_is_written_once_and_read_back(machine, monkeypatch):
    changed = []

    async def guard(ctx, kind, what, seconds, save, apply, restore, keep=None):
        saved = await save()
        await apply()
        changed.append((restore, saved))
        return {"id": "c1", "kind": kind}
    monkeypatch.setattr("vpc.agent.context.Ctx.guard", guard)

    async def sweep():
        written = []
        for panel in PANELS:
            for row in await listed(machine, panel):
                if not writable(row) or row["id"].startswith(("shortcuts.", "app.")):
                    continue
                wanted = other_value(row)
                try:
                    answer = await set_(machine, row["id"], wanted)
                except VpcError as error:
                    raise AssertionError(f"{row['id']} = {wanted!r}: {error}") from error
                assert ("change" in (answer or {})) == bool(row.get("rev")), row["id"]
                after = await one(machine, panel, row["id"])
                if row["kind"] != "action":
                    assert after["value"] == wanted, row["id"]
                written.append(row["id"])
        return written
    written = run(sweep())
    assert {"night.on", "a.motion", "ws.count", "sources", "custom", "wallpaper", "style", "accent", "dock.screens",
            "dock.autohide", "pinned", "formats", "trash.empty", "history.clear", "insights", "night.pause",
            "icons", "dnd", "search.folders", "clock24", "xwayland.scale"} <= set(written)
    assert len(written) > 120
    assert "text-scaling-factor" in keyfile(machine.tmp).read_text()


def test_a_way_back_of_a_rev_row_puts_the_old_value_back(machine, monkeypatch):
    saved = []

    async def guard(ctx, kind, what, seconds, save, apply, restore, keep=None):
        saved.append((restore, await save()))
        await apply()
        return {"id": "c1"}
    monkeypatch.setattr("vpc.agent.context.Ctx.guard", guard)

    async def go():
        before = (await one(machine, "accessibility", "a.text"))["value"]
        await set_(machine, "a.text", 1.5)
        restore, values = saved[0]
        await restore(machine.ctx, values)
        assert (await one(machine, "accessibility", "a.text"))["value"] == before
        got = await read.gs.batch(machine.ctx, [{"op": "read", "schema": "org.gnome.desktop.interface",
                                                 "key": "text-scaling-factor"}])
        assert got[0]["user"] is False          # it was the default, and it is the default again
    run(go())


def test_shortcuts_and_the_notifications_of_apps_are_rows_too(machine):
    async def go():
        await set_dynamic()
        rows = await listed(machine, "keyboard")
        ids = [r["id"] for r in rows]
        assert "shortcuts.wm.close" in ids and "shortcuts.shell.toggle-overview" in ids
        await set_(machine, "shortcuts.wm.close", ["<Super>q", ""])
        assert (await one(machine, "keyboard", "shortcuts.wm.close"))["value"] == ["<Super>q"]
        with pytest.raises(VpcError, match="no key"):
            await set_(machine, "shortcuts.wm.close", ["$(rm -rf /)"])
        notify = await listed(machine, "notifications")
        assert {"app.org-gnome-nautilus.enable", "app.org-gnome-nautilus.details"} <= {r["id"] for r in notify}
        await set_(machine, "app.org-gnome-nautilus.sound", False)
        assert (await one(machine, "notifications", "app.org-gnome-nautilus.sound"))["value"] is False

    async def set_dynamic():
        await read.gs.batch(machine.ctx, [
            {"op": "write", "schema": "org.gnome.desktop.notifications", "key": "application-children",
             "value": ["org-gnome-nautilus"]},
            {"op": "write", "schema": "org.gnome.desktop.notifications.application", "key": "application-id",
             "path": "/org/gnome/desktop/notifications/application/org-gnome-nautilus/",
             "value": "org.gnome.Nautilus.desktop"}])
    run(go())


def test_the_index_knows_every_row_by_the_words_he_would_use(machine):
    rows = run(settings.index(machine.ctx, {}))
    assert all(set(r) == {"id", "label", "panel", "words"} for r in rows)
    found = {r["id"]: r["words"] for r in rows}
    assert set(IDS) <= set(found)
    assert "shortcuts.wm.close" in found
    for word, row_id in (("blue light", "night.on"), ("dark mode", "style"), ("screen blank", "blank"),
                         ("sensitivity", "speed"), ("quiet", "dnd"), ("wallpaper", "wallpaper")):
        assert word in found[row_id].lower(), word


def test_reset_goes_back_to_the_default_and_refuses_what_has_none(machine):
    async def go():
        await set_(machine, "ws.count", 9)
        await settings.reset(machine.ctx, {"id": "ws.count"})
        assert (await one(machine, "multitasking", "ws.count"))["value"] == 4
        for row_id in ("power.mode", "trash.empty", "accounts"):
            with pytest.raises(VpcError) as error:
                await settings.reset(machine.ctx, {"id": row_id})
            assert error.value.code == "bad_args", row_id
    run(go())


@pytest.mark.parametrize("row_id,value,code", [
    ("no.such.row", True, "not_found"), ("a.motion", "yes", "bad_args"), ("a.motion", 1, "bad_args"),
    ("ws.count", 99, "bad_args"), ("ws.count", 0, "bad_args"), ("ws.count", 2.5, "bad_args"),
    ("speed", float("inf"), "bad_args"), ("speed", -2, "bad_args"),
    ("style", "neon", "bad_args"), ("pinned", ["evil.desktop"], "bad_args"), ("pinned", "x", "bad_args"),
    ("a.cross.color", "red; rm", "bad_args"), ("power.mode", "performance", "bad_args"),
    ("accounts", "x", "bad_args"), ("trash.empty", False, "bad_args"), ("suspend.ac", "nothing", "not_supported"),
    ("custom", [{"name": "a", "command": "b\nc", "binding": ""}], "bad_args"),
    ("custom", [{"name": "a", "command": "b", "binding": "x y"}], "bad_args"),
])
def test_settings_set_takes_only_a_row_of_the_list_and_a_value_of_its_kind(machine, row_id, value, code):
    with pytest.raises(VpcError) as error:
        run(set_(machine, row_id, value))
    assert error.value.code == code


def test_a_value_that_is_no_json_is_refused(machine):
    with pytest.raises(VpcError) as error:
        run(settings.set_(machine.ctx, {"id": "a.motion", "value": "{"}))
    assert error.value.code == "bad_args"


def test_a_value_that_the_pc_does_not_keep_is_said(machine, monkeypatch):
    async def refuses(ctx, ops, env=None):
        return [{"ok": True, "value": True, "type": "b", "user": False, "writable": True} for _ in ops]
    monkeypatch.setattr(write.gs, "batch", refuses)

    with pytest.raises(VpcError, match="did not keep"):
        run(set_(machine, "a.motion", False))


def test_every_call_reads_again_so_a_change_at_the_pc_shows(machine):
    async def go():
        assert (await one(machine, "mouse", "natural"))["value"] is False
        await read.gs.batch(machine.ctx, [{"op": "write", "schema": "org.gnome.desktop.peripherals.mouse",
                                           "key": "natural-scroll", "value": True}])
        assert (await one(machine, "mouse", "natural"))["value"] is True
    run(go())

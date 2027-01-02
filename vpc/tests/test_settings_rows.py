"""The rows of contracts 10.5: every id is there with a backend or an action of the registry, and every row that can be
written is written once and read back, through the real gsettings helper into a private keyfile and against a fake PC.
`.list` and `.index` answer in the shapes of contracts 10.3."""
import json

import pytest
from data.desktop.listing import gnome_has, listed, machine, one, run, set_  # noqa: F401  (machine is a fixture)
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


def test_lists_every_panel_in_the_shape_of_the_contract(machine):  # noqa: F811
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


def test_one_row_that_cannot_be_read_does_not_take_the_panel_with_it(machine, monkeypatch):  # noqa: F811
    async def broken(look, row, got):
        raise VpcError("timeout", "fwupdmgr took too long.")
    monkeypatch.setitem(settings.READERS, "security", broken)
    rows = {r["id"]: r for r in run(listed(machine, "privacy"))}
    assert rows["security"]["absent"] == "This cannot be read on mercy right now." and rows["security"]["value"] is None
    assert rows["lock"]["value"] in (True, False) and "absent" not in rows["lock"]


def test_a_list_row_offers_its_own_words_and_takes_no_other():
    row = next(r for r in settings_rows.ROWS if r.id == "breaks.selected")
    view = read.generic(row, [{"ok": True, "value": ["movement"], "type": "as"}])
    assert [o["v"] for o in view["options"]] == ["eyesight", "movement"]


def accent_row() -> str:
    """GNOME 47 on has an accent colour of its own; before that the theme's colour stands for it."""
    return "accent" if gnome_has("org.gnome.desktop.interface", "accent-color") else "accent.g"


def test_what_this_pc_lacks_is_grey_with_the_reason(machine):  # noqa: F811
    async def look():
        assert (await one(machine, "power", "suspend.ac"))["absent"] == "Suspend is switched off on mercy."
        assert "Wayland" in (await one(machine, "displays", "frac"))["absent"]
        assert (await one(machine, "displays", "brightness"))["value"].startswith("Needs ddcutil")
        ids = {r["id"] for r in await listed(machine, "appearance")}
        assert ids & {"accent", "accent.g"} == {accent_row()}
    run(look())


def test_the_date_and_time_cannot_be_typed_while_the_clock_sets_itself(machine):  # noqa: F811
    async def look():
        row = await one(machine, "region", "time")
        assert row["absent"] == "mercy sets its clock by itself." and row["value"] is None
        machine.answers.append((["timedatectl", "show", "-p", "NTP", "--value"], (0, "no\n", "")))
        row = await one(machine, "region", "time")
        assert "absent" not in row and row["value"]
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


def test_every_row_that_can_be_written_is_written_once_and_read_back(machine, monkeypatch):  # noqa: F811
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
    here = {accent_row()}
    if gnome_has("org.gnome.mutter.wayland", "xwayland-scaling-factor"):
        here.add("xwayland.scale")
    assert here | {"night.on", "a.motion", "ws.count", "sources", "custom", "wallpaper", "style", "dock.screens",
                   "dock.autohide", "pinned", "formats", "trash.empty", "history.clear", "insights", "night.pause",
                   "icons", "dnd", "search.folders", "clock24"} <= set(written)
    assert len(written) > 120
    assert "text-scaling-factor" in keyfile(machine.tmp).read_text()


def test_a_way_back_of_a_rev_row_puts_the_old_value_back(machine, monkeypatch):  # noqa: F811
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


def test_shortcuts_and_the_notifications_of_apps_are_rows_too(machine):  # noqa: F811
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


def test_the_index_knows_every_row_by_the_words_he_would_use(machine):  # noqa: F811
    rows = run(settings.index(machine.ctx, {}))
    assert all(set(r) == {"id", "label", "panel", "words"} for r in rows)
    found = {r["id"]: r["words"] for r in rows}
    assert set(IDS) <= set(found)
    assert "shortcuts.wm.close" in found
    for word, row_id in (("blue light", "night.on"), ("dark mode", "style"), ("screen blank", "blank"),
                         ("sensitivity", "speed"), ("quiet", "dnd"), ("wallpaper", "wallpaper")):
        assert word in found[row_id].lower(), word
